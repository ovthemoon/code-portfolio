import json
import random

import pytest

from deferred_tools import (
    DISPATCHER,
    HARD_CUT_CHARS,
    MAX_SCHEMA_ECHO,
    SessionToolset,
    build_catalog,
    dispatcher_schema,
    exposed_name,
    filter_deferred,
    load_entries,
    measure,
    required_args_hint,
    resolve_call,
    summarize,
)

PLUGIN = "notes"


def _long_tool(raw: str, n_props: int = 12) -> dict:
    """긴 설명과 큰 스키마를 가진 가짜 플러그인 도구."""
    props = {
        f"field_{i}": {"type": "string", "description": f"Detailed explanation of field {i}. " * 8}
        for i in range(n_props)
    }
    props["mode"] = {"type": "string", "enum": ["append", "replace"]}
    return {
        "name": raw,
        "description": f"## Overview\n\n{raw} does one thing. " + "More detail here. " * 40,
        "input_schema": {
            "type": "object",
            "properties": props,
            "required": ["field_0", "mode"],
        },
    }


RAW_TOOLS = [_long_tool(f"tool_{i:02d}") for i in range(20)]
CORE = [{"name": "read_file", "description": "Read a file.",
         "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}}}]


def _hub_candidates() -> list[dict]:
    """허브가 tools[] 후보로 내놓는 모양. 이름은 노출 이름이다."""
    return [{**t, "name": exposed_name(PLUGIN, t["name"])} for t in RAW_TOOLS]


def _session() -> SessionToolset:
    return SessionToolset(CORE, _hub_candidates(), load_entries({PLUGIN: RAW_TOOLS}))


# ---------------------------------------------------------------- 요약


@pytest.mark.parametrize("text, expected", [
    ("Search pages. Then do more.", "Search pages."),
    ("## Overview\n\nSearch pages. Then more.", "Search pages."),
    ("# A\n## B\nFind items! Rest.", "Find items!"),
    ("Search\n  across   pages. More.", "Search across pages."),
    ("Use e.g. filters to narrow. Rest.", "Use e.g. filters to narrow."),
    ("페이지를 찾는다。 나머지", "페이지를 찾는다。"),
    ("short one", "short one"),
    ("", ""),
    ("## Only heading", ""),
])
def test_summarize(text, expected):
    assert summarize(text) == expected


def test_summarize_hard_cut_without_sentence_end():
    text = "x" * 300
    assert summarize(text) == "x" * HARD_CUT_CHARS


def test_summarize_boundary_beyond_window_falls_back_to_hard_cut():
    text = "y" * 250 + ". tail"
    assert summarize(text) == "y" * HARD_CUT_CHARS


# ---------------------------------------------------------------- 필수 인자 힌트


def test_required_args_hint_shapes():
    schema = {
        "type": "object",
        "properties": {
            "page_id": {"type": "string"},
            "command": {"type": "string", "enum": ["append", "replace"]},
            "start": {"type": "object"},
            "count": {"type": "integer"},
        },
        "required": ["page_id", "command", "start", "count", "page_id"],
    }
    assert required_args_hint(schema) == "page_id, command=append|replace, start:object, count:integer"


def test_required_args_hint_long_enum_is_not_listed():
    schema = {"properties": {"k": {"type": "string", "enum": ["v" * 70, "w" * 70]}}, "required": ["k"]}
    assert required_args_hint(schema) == "k"


@pytest.mark.parametrize("schema", [None, {}, {"required": "x"}, {"properties": {}}])
def test_required_args_hint_empty(schema):
    assert required_args_hint(schema) == ""


# ---------------------------------------------------------------- 카탈로그


def test_catalog_line_has_summary_and_hint_only():
    catalog = build_catalog(load_entries({PLUGIN: RAW_TOOLS}))
    name, line = catalog[0]
    assert name == "notes__tool_00"
    assert line == "tool_00 does one thing. (args: field_0, mode=append|replace)"
    assert "Detailed explanation" not in json.dumps(catalog)


def test_catalog_is_sorted_regardless_of_input_order():
    entries = load_entries({PLUGIN: RAW_TOOLS})
    shuffled = entries[:]
    random.Random(7).shuffle(shuffled)
    assert build_catalog(shuffled) == build_catalog(entries)
    assert dispatcher_schema(build_catalog(shuffled)) == dispatcher_schema(build_catalog(entries))


def test_dispatcher_input_schema_does_not_depend_on_catalog():
    a = dispatcher_schema([])
    b = dispatcher_schema(build_catalog(load_entries({PLUGIN: RAW_TOOLS})))
    assert a["input_schema"] == b["input_schema"]
    assert a["name"] == b["name"] == DISPATCHER


# ---------------------------------------------------------------- 걸러내기와 이름 규약


def test_filter_returns_same_object_when_nothing_to_remove():
    cands = _hub_candidates()
    assert filter_deferred(cands, []) is cands
    assert filter_deferred(cands, {"other__x"}) is cands


def test_filter_removes_only_catalogued():
    cands = _hub_candidates()
    kept = filter_deferred(cands, {exposed_name(PLUGIN, "tool_00")})
    assert [c["name"] for c in kept] == [c["name"] for c in cands[1:]]


def test_catalog_keys_match_hub_names():
    """카탈로그 키와 허브 노출 이름이 같아야 걸러내기가 실제로 일어난다."""
    keys = {name for name, _ in build_catalog(load_entries({PLUGIN: RAW_TOOLS}))}
    assert keys == {c["name"] for c in _hub_candidates()}


def test_raw_name_catalog_filters_nothing():
    """원본에서 실제로 난 결함: 카탈로그를 raw 이름으로 만들면 아무것도 빠지지 않는다."""
    raw_keys = {t["name"] for t in RAW_TOOLS}
    cands = _hub_candidates()
    assert filter_deferred(cands, raw_keys) is cands


# ---------------------------------------------------------------- 고를 때만 펼치기


def test_call_without_args_returns_full_schema_and_runs_nothing():
    s = _session()
    r = s.resolve(DISPATCHER, {"name": "notes__tool_03"})
    assert r.kind == "schema"
    assert r.name == "notes__tool_03"
    assert '"field_11"' in r.text
    assert "Detailed explanation of field 3" in r.text


def test_missing_required_returns_schema_in_error():
    s = _session()
    r = s.resolve(DISPATCHER, {"name": "notes__tool_03", "args": {"field_0": "a"}})
    assert r.kind == "error"
    assert "mode" in r.text and '"enum"' in r.text


def test_valid_call_unwraps_to_inner_tool():
    s = _session()
    r = s.resolve(DISPATCHER, {"name": "notes__tool_03", "args": {"field_0": "a", "mode": "append"}})
    assert (r.kind, r.name, r.args) == ("run", "notes__tool_03", {"field_0": "a", "mode": "append"})


def test_empty_args_means_run_without_args():
    entry = {"name": "p__ping", "description": "Ping.", "input_schema": {"type": "object"}}
    r = resolve_call(DISPATCHER, {"name": "p__ping", "args": {}}, {"p__ping": entry}.get)
    assert r.kind == "run" and r.args == {}


@pytest.mark.parametrize("args, fragment", [
    ({}, "requires 'name'"),
    ({"name": "nope"}, "unknown tool 'nope'"),
    ({"name": DISPATCHER, "args": {}}, "unknown tool 'use_tool'"),
])
def test_bad_dispatcher_calls(args, fragment):
    r = _session().resolve(DISPATCHER, args)
    assert r.kind == "error" and fragment in r.text


def test_unknown_tool_lists_available_names():
    r = _session().resolve(DISPATCHER, {"name": "nope"})
    assert "notes__tool_00" in r.text


def test_non_dispatcher_call_passes_through():
    r = _session().resolve("read_file", {"path": "a.txt"})
    assert (r.kind, r.name, r.args) == ("run", "read_file", {"path": "a.txt"})


def test_schema_echo_is_capped():
    huge = _long_tool("huge", n_props=200)
    r = resolve_call(DISPATCHER, {"name": "huge"}, {"huge": huge}.get)
    body = r.text.split("\n", 1)[1]
    assert len(body) == MAX_SCHEMA_ECHO + 1


def test_help_returns_original_description():
    s = _session()
    doc = s.help("notes__tool_05")
    assert "More detail here." in doc and '"field_0"' in doc
    assert s.help("nope").startswith("Error")


# ---------------------------------------------------------------- 세션 안에서 고정


def test_tools_shape():
    names = [t["name"] for t in _session().tools()]
    assert names == ["read_file", DISPATCHER]


def test_prefix_is_byte_identical_across_turns_and_calls():
    s = _session()
    before = s.prefix()
    s.resolve(DISPATCHER, {"name": "notes__tool_01"})
    s.resolve(DISPATCHER, {"name": "notes__tool_01", "args": {"field_0": "a", "mode": "replace"}})
    s.help("notes__tool_02")
    assert s.prefix() == before
    assert json.dumps(s.tools(), ensure_ascii=False) == before


def test_caller_mutation_does_not_leak_into_frozen_tools():
    s = _session()
    before = s.prefix()
    got = s.tools()
    got.append({"name": "injected"})
    got[0]["description"] = "changed"
    assert s.prefix() == before


def test_late_registration_resolves_but_keeps_prefix():
    s = _session()
    before = s.prefix()
    late = {"name": "cal__list_events", "description": "List events.",
            "input_schema": {"type": "object", "required": ["day"]}}
    s.register_late([late])
    assert s.prefix() == before
    assert s.resolve(DISPATCHER, {"name": "cal__list_events", "args": {"day": "mon"}}).kind == "run"


def test_same_inputs_give_same_prefix_in_new_session():
    entries = load_entries({PLUGIN: RAW_TOOLS})
    shuffled = entries[:]
    random.Random(3).shuffle(shuffled)
    a = SessionToolset(CORE, _hub_candidates(), entries)
    b = SessionToolset(CORE, _hub_candidates(), shuffled)
    assert a.prefix() == b.prefix()


def test_uncatalogued_plugin_tool_stays_in_tools():
    """스키마 캐시가 없어 카탈로그에 못 오른 도구는 tools[]에 남는다."""
    extra = {"name": "other__ping", "description": "Ping.", "input_schema": {"type": "object"}}
    s = SessionToolset(CORE, _hub_candidates() + [extra], load_entries({PLUGIN: RAW_TOOLS}))
    assert [t["name"] for t in s.tools()] == ["read_file", DISPATCHER, "other__ping"]


def test_no_deferred_entries_means_no_dispatcher():
    s = SessionToolset(CORE, _hub_candidates(), [])
    assert [t["name"] for t in s.tools()] == ["read_file"] + [c["name"] for c in _hub_candidates()]


# ---------------------------------------------------------------- 크기 비교


def test_deferred_prefix_is_smaller_than_full_schemas():
    """토크나이저 대신 글자 수로 센다. 크기 순서만 확인하고 비율은 주장하지 않는다."""
    full = SessionToolset(CORE, _hub_candidates(), [])
    deferred = _session()
    assert measure(deferred.tools(), len) < measure(full.tools(), len)
    assert "Detailed explanation" not in deferred.prefix()
