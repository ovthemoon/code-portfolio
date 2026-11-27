"""플러그인 도구를 이름과 한 줄 요약으로만 싣고, 고를 때만 전체 스키마를 돌려준다.

판단은 모두 순수 함수다. 프롬프트 캐시의 앞부분은 system 메시지와 tools[]이므로
세션 안에서 tools[]가 한 글자도 바뀌지 않게 하는 것이 이 모듈의 불변식이다.

- 디퍼드 도구는 tools[]에서 빠지고, 고정 스키마 디스패처 `use_tool` 하나의
  description에 "이름: 한 줄 요약 (args: 필수 인자)" 목록으로만 남는다.
- 전체 스키마는 tools[]에 다시 넣지 않는다. `use_tool`을 `args` 없이 부르거나
  인자가 스키마와 맞지 않을 때 도구 결과로 돌려준다.
- 카탈로그는 세션 시작에 한 번 만들어 굳힌다. 대화 중에 도구가 늘어도 이름 해석
  경로만 늘고 tools[]는 그대로다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping

DISPATCHER = "use_tool"
NAME_SEP = "__"  # 허브가 쓰는 노출 이름 `{plugin}__{raw}`의 구분자

SENTENCE_WINDOW = 240  # 첫 문장 경계를 찾는 범위
HARD_CUT_CHARS = 120  # 경계가 없을 때 자르는 길이
MAX_SCHEMA_ECHO = 4000  # 도구 결과로 돌려주는 스키마 JSON의 상한
MAX_HINT_ENUM_CHARS = 120  # 필수 인자 힌트에 enum 값을 늘어놓는 상한

_SENTENCE_ENDERS = (". ", ".\n", "! ", "!\n", "? ", "?\n", "。", "．")
_MD_HEADING = re.compile(r"^\s*#{1,6}[^\n]*(?:\n|$)")
_ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e|etc|vs|Mr|Mrs|Ms|Dr)$", re.IGNORECASE)

_DISPATCHER_INTRO = (
    "Run one of the additional tools listed below. Pass their arguments as `args`."
    " The (args: ...) note on each line lists REQUIRED parameters."
    " If you are not sure of the shape, call this tool with `name` and NO `args`;"
    " it returns that tool's input schema instead of running it."
)

_DISPATCHER_INPUT = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "Target tool name from the list"},
        "args": {"type": "object", "description": "Arguments for the target tool"},
    },
    "required": ["name"],
}


# ---------------------------------------------------------------- 요약판 만들기


def summarize(text: str) -> str:
    """도구 설명을 한 줄로 접어 첫 문장만 남긴다.

    앞의 마크다운 제목은 문장이 아니라서 뺀다. 줄바꿈이 남으면 카탈로그에서 한
    도구가 여러 줄로 보이므로 공백 하나로 접는다. 첫 문장 경계가 앞 240자 안에
    없으면 120자에서 자른다. `e.g.` 같은 약어의 마침표는 경계로 보지 않는다.
    """
    s = (text or "").strip()
    while s:
        m = _MD_HEADING.match(s)
        if m is None or m.end() == 0:
            break
        s = s[m.end():].lstrip()
    s = " ".join(s.split())
    if not s:
        return s
    window = s[:SENTENCE_WINDOW]
    best = -1
    for ender in _SENTENCE_ENDERS:
        i = window.find(ender)
        while i != -1 and ender.startswith(".") and _ABBREVIATION.search(window[:i]):
            i = window.find(ender, i + 1)
        if i != -1 and (best == -1 or i < best):
            best = i
    if best != -1:
        return window[: best + 1].rstrip()
    return s if len(s) <= HARD_CUT_CHARS else s[:HARD_CUT_CHARS].rstrip()


def required_args_hint(schema: Any) -> str:
    """최상위 required 키를 `k1, k2=a|b, k3:object` 꼴로 적는다. 없으면 빈 문자열.

    스키마가 tools[]에 없으면 모델이 인자 이름을 추측한다. 필수 키만 실어 첫 호출을
    맞게 하되, 스키마 전체를 싣지는 않는다(그러면 디퍼드로 줄인 것을 되돌린다).
    """
    if not isinstance(schema, dict):
        return ""
    required = schema.get("required")
    if not isinstance(required, list):
        return ""
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    parts: list[str] = []
    seen: set[str] = set()
    for key in required:
        k = str(key or "").strip()
        if not k or k in seen:
            continue
        seen.add(k)
        prop = props.get(k) if isinstance(props.get(k), dict) else {}
        enum = prop.get("enum")
        if isinstance(enum, list) and enum and all(isinstance(v, str) for v in enum):
            joined = "|".join(enum)
            if len(joined) <= MAX_HINT_ENUM_CHARS:
                parts.append(f"{k}={joined}")
                continue
        ptype = prop.get("type")
        if isinstance(ptype, str) and ptype not in ("", "string"):
            parts.append(f"{k}:{ptype}")
            continue
        parts.append(k)
    return ", ".join(parts)


def exposed_name(plugin: str, raw: str) -> str:
    """허브가 도구를 부르는 이름. 카탈로그 키도 반드시 이 이름이어야 한다."""
    return f"{plugin}{NAME_SEP}{raw}"


def load_entries(plugin_schemas: Mapping[str, Iterable[dict]]) -> list[dict]:
    """플러그인별 스키마 캐시(raw 이름)를 허브 노출 이름의 엔트리 목록으로 바꾼다."""
    entries: list[dict] = []
    for plugin, tools in plugin_schemas.items():
        pid = str(plugin or "").strip()
        if not pid:
            continue
        for tool in tools or []:
            if isinstance(tool, dict) and tool.get("name"):
                entries.append({**tool, "name": exposed_name(pid, str(tool["name"]))})
    return entries


def build_catalog(entries: Iterable[dict]) -> list[tuple[str, str]]:
    """(이름, 요약 한 줄 + 필수 인자 힌트) 목록. 이름순이라 입력 순서와 무관하다."""
    by_name: dict[str, dict] = {}
    for e in entries:
        if isinstance(e, dict) and str(e.get("name") or "").strip():
            by_name[str(e["name"]).strip()] = e
    out: list[tuple[str, str]] = []
    for name in sorted(by_name):
        e = by_name[name]
        line = summarize(str(e.get("description") or ""))
        hint = required_args_hint(e.get("input_schema"))
        out.append((name, f"{line} (args: {hint})" if hint else line))
    return out


def dispatcher_schema(catalog: list[tuple[str, str]]) -> dict:
    """카탈로그를 description에 담은 `use_tool` 스키마. input_schema는 늘 같다."""
    lines = [_DISPATCHER_INTRO]
    for name, summary in catalog:
        s = (summary or "").strip()
        lines.append(f"- {name}: {s}" if s else f"- {name}")
    return {
        "name": DISPATCHER,
        "description": "\n".join(lines),
        "input_schema": json.loads(json.dumps(_DISPATCHER_INPUT)),
    }


def filter_deferred(candidates: list, deferred_names: Iterable[str]) -> list:
    """허브 후보 스키마에서 카탈로그에 오른 도구를 뺀다.

    뺄 것이 없으면 입력 리스트 객체를 그대로 돌려준다. 카탈로그에 못 오른 도구는
    tools[]에 남으므로, 어느 쪽에도 없어 부를 수 없는 도구는 생기지 않는다.
    """
    names = set(deferred_names)
    if not candidates or not names:
        return candidates
    kept = [c for c in candidates if not (isinstance(c, dict) and c.get("name") in names)]
    return kept if len(kept) != len(candidates) else candidates


# ---------------------------------------------------------------- 선택된 도구만 펼치기


@dataclass(frozen=True)
class Resolution:
    """`use_tool` 호출을 푼 결과.

    kind
      - "run": `name`, `args`로 실제 도구를 실행한다(정책 게이트는 이 이름으로 판정).
      - "schema": 실행하지 않고 `text`(전체 스키마)를 도구 결과로 돌려준다.
      - "error": 실행하지 않고 `text`를 도구 결과로 돌려준다.
    """

    kind: str
    name: str
    args: dict
    text: str = ""


def schema_echo(schema: Any) -> str:
    body = json.dumps(schema, ensure_ascii=False)
    return body if len(body) <= MAX_SCHEMA_ECHO else body[:MAX_SCHEMA_ECHO] + "…"


def missing_required(schema: Any, args: dict) -> list[str]:
    if not isinstance(schema, dict) or not isinstance(schema.get("required"), list):
        return []
    return [str(k) for k in schema["required"] if str(k) not in args]


def resolve_call(name: str, args: Any, lookup: Callable[[str], dict | None],
                 available: Iterable[str] = ()) -> Resolution:
    """모델이 고른 도구만 펼친다. 다른 도구의 스키마는 끝까지 보내지 않는다.

    - `use_tool`이 아닌 호출은 그대로 통과한다.
    - `args` 키 자체가 없으면 "인자가 뭐냐"는 질문으로 보고 전체 스키마를 돌려준다.
      `args: {}`는 "인자 없이 실행"이라는 다른 뜻이라 가로채지 않는다.
    - 필수 키가 빠졌으면 실행하지 않고 전체 스키마를 동봉한 오류를 돌려준다.
    """
    args = args if isinstance(args, dict) else {}
    if name != DISPATCHER:
        return Resolution("run", name, args)
    inner = str(args.get("name") or "").strip()
    if not inner:
        return Resolution("error", name, args,
                          "Error: use_tool requires 'name' (the target tool to run).")
    entry = lookup(inner) if inner != DISPATCHER else None
    if entry is None:
        names = ", ".join(available)
        hint = f" Available via use_tool: {names}." if names else ""
        return Resolution("error", name, args, f"Error: unknown tool '{inner}'.{hint}")
    schema = entry.get("input_schema")
    inner_args = args.get("args")
    if not isinstance(inner_args, dict):
        return Resolution("schema", inner, {}, (
            f"Input schema for '{inner}' (nothing was run). Call use_tool again with"
            f" `args` matching this:\n{schema_echo(schema)}"
        ))
    missing = missing_required(schema, inner_args)
    if missing:
        return Resolution("error", inner, inner_args, (
            f"Error: args for '{inner}' miss required {', '.join(missing)}."
            f" Nothing was executed. Retry with args matching this schema: {schema_echo(schema)}"
        ))
    return Resolution("run", inner, inner_args)


def full_doc(name: str, entry: dict | None) -> str:
    """`tool_help`가 돌려주는 전체 문서(설명 원문과 스키마)."""
    if entry is None:
        return f"Error: unknown tool '{name}'."
    desc = str(entry.get("description") or "").strip()
    return f"{name}\n{desc}\n\nInput schema:\n{schema_echo(entry.get('input_schema'))}"


# ---------------------------------------------------------------- 세션 안에서 고정


class SessionToolset:
    """세션 시작에 tools[]를 한 번 조립해 문자열로 굳힌다.

    core: 늘 노출하는 도구 스키마. mcp_candidates: 허브가 알려 준 플러그인 도구 스키마.
    deferred_entries: 카탈로그에만 올릴 도구(전체 스키마 포함). 순서는 core,
    `use_tool`, 카탈로그에 오르지 못한 플러그인 도구다.
    """

    def __init__(self, core: list[dict], mcp_candidates: list[dict],
                 deferred_entries: Iterable[dict]):
        self._entries: dict[str, dict] = {}
        for e in deferred_entries:
            if isinstance(e, dict) and str(e.get("name") or "").strip():
                self._entries[str(e["name"]).strip()] = e
        catalog = build_catalog(self._entries.values())
        remaining = filter_deferred(list(mcp_candidates), self._entries)
        tools = list(core)
        if catalog:
            tools.append(dispatcher_schema(catalog))
        tools.extend(remaining)
        self._frozen = json.dumps(tools, ensure_ascii=False)

    def prefix(self) -> str:
        """요청에 실리는 tools[]의 바이트. 세션 내내 같은 값이다."""
        return self._frozen

    def tools(self) -> list[dict]:
        """매번 새 객체를 돌려준다. 호출자가 고쳐도 굳힌 값은 바뀌지 않는다."""
        return json.loads(self._frozen)

    def register_late(self, entries: Iterable[dict]) -> None:
        """대화 중 장착된 도구. 이름 해석 경로만 늘리고 tools[]는 건드리지 않는다."""
        for e in entries:
            if isinstance(e, dict) and str(e.get("name") or "").strip():
                self._entries[str(e["name"]).strip()] = e

    def lookup(self, name: str) -> dict | None:
        return self._entries.get(name)

    def resolve(self, name: str, args: Any) -> Resolution:
        return resolve_call(name, args, self.lookup, sorted(self._entries))

    def help(self, name: str) -> str:
        return full_doc(name, self.lookup(name))


def measure(tools: list[dict], count: Callable[[str], int]) -> int:
    """tools[]의 크기. 토크나이저는 주입한다(테스트는 글자 수로 대신 센다)."""
    return count(json.dumps(tools, ensure_ascii=False))
