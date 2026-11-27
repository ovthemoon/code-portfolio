"""장신구 파츠 변환: 슬롯 결정, 공통 뼈대 검증, 셰이프키와 FBX 계약 검사. bpy 없이 돈다.

뼈 좌표와 메시는 테스트용으로 지어낸 값이다. 실제 마네킹 치수가 아니다.
"""

from __future__ import annotations

import copy

import pytest

import accessory_part as ap
from accessory_part import CROWN_LIFT_M, Rig

RIG = Rig(
    bones={
        "mixamorig:Hips": ((0.0, 0.0, 0.40), (0.0, 0.0, 0.50)),
        "mixamorig:Neck": ((0.0, 0.01, 0.70), (0.0, 0.01, 0.74)),
        "mixamorig:Head": ((0.0, 0.02, 0.74), (0.0, 0.02, 0.90)),
        "mixamorig:LeftForeArm": ((0.20, 0.0, 0.60), (0.30, 0.0, 0.58)),
        "mixamorig:RightForeArm": ((-0.20, 0.0, 0.60), (-0.30, 0.0, 0.58)),
    },
    skull_top_z=1.00,
)
SKELETON = set(RIG.bones)


def box(w=0.17, d=0.10, h=0.05, at=(1.0, 2.0, 3.0)):
    """외부 산출물처럼 원점과 크기가 제각각인 상자 메시."""
    x, y, z = at
    return [(x + dx, y + dy, z + dz) for dx in (0, w) for dy in (0, d) for dz in (0, h)]


def bounds(vs, axis):
    vals = [v[axis] for v in vs]
    return min(vals), max(vals)


# ── 슬롯과 이름 ────────────────────────────────────────────────

@pytest.mark.parametrize("slot,bone,name", [
    ("head", "mixamorig:Head", "accessory_head.000"),
    ("neck", "mixamorig:Neck", "accessory_neck.000"),
    ("wrist", "mixamorig:LeftForeArm", "accessory_wrist.000"),
])
def test_three_slots_have_one_anchor_bone_and_prefix(slot, bone, name):
    assert ap.slot_rule(slot).bone == bone
    assert ap.part_name(slot, 0) == name
    assert ap.parse_part_name(name) == (slot, 0)


def test_part_name_round_trips_and_pads_three_digits():
    for slot in ap.SLOTS:
        for n in (0, 7, 42, 999):
            assert ap.parse_part_name(ap.part_name(slot, n)) == (slot, n)
    assert ap.part_name("neck", 7) == "accessory_neck.007"


@pytest.mark.parametrize("slot", ["hand", "Head", "", "glasses"])
def test_unknown_slot_is_rejected(slot):
    with pytest.raises(ValueError):
        ap.part_name(slot, 0)


@pytest.mark.parametrize("number", [-1, 1000, 1.0, True, "1"])
def test_number_must_fit_three_digits(number):
    with pytest.raises(ValueError):
        ap.part_name("head", number)


@pytest.mark.parametrize("name", [
    "accessory_head.0", "accessory_head.0000", "accessory_hand.000",
    "top.000", "accessory_head", "accessory_head.000.fbx", "Accessory_head.000",
])
def test_names_outside_the_rule_are_not_parts(name):
    with pytest.raises(ValueError):
        ap.parse_part_name(name)


def test_crown_lift_defaults_to_head_only_and_can_be_turned_off():
    assert ap.wants_crown_lift("head") is True
    assert ap.wants_crown_lift("neck") is False
    assert ap.wants_crown_lift("wrist") is False
    assert ap.wants_crown_lift("head", False) is False  # 안경, 머리핀


# ── 크기와 위치 ────────────────────────────────────────────────

def test_fit_scale_matches_target_width_in_mm():
    assert ap.fit_scale(box(w=0.17), 340) == pytest.approx(2.0)
    assert ap.fit_scale(box(w=0.17), 0) == 1.0
    assert ap.fit_scale([(0.5, 0, 0), (0.5, 1, 1)], 340) == 1.0  # 폭이 없으면 그대로


def test_anchor_point_per_slot():
    head = ap.anchor_point("head", (0.3, 0.02, 0.74), (0.3, 0.02, 0.90), 1.0)
    assert head == (0.0, 0.02, 1.0)  # 뼈가 아니라 정수리, x 는 가운데
    assert ap.anchor_point("wrist", (0.2, 0, 0.6), (0.3, 0, 0.58), 1.0) == (0.3, 0, 0.58)
    assert ap.anchor_point("neck", (0, 0, 0.70), (0, 0, 0.74), 1.0) == pytest.approx((0, 0, 0.72))


def test_head_rests_bottom_on_anchor_others_center_on_it():
    vs = box(h=0.2, at=(0, 0, 0))
    assert ap.drop_offset("head", vs, (0, 0, 1.0))[2] == pytest.approx(1.0)
    assert ap.drop_offset("neck", vs, (0, 0, 1.0))[2] == pytest.approx(0.9)
    assert ap.drop_offset("wrist", vs, (0, 0, 1.0))[2] == pytest.approx(0.9)


# ── 변환 결과가 계약을 지킨다 ─────────────────────────────────

def test_hat_lands_on_skull_top_with_crown_lift():
    part = ap.convert(box(), "head", 3, RIG, fit_width_mm=340)
    assert part.name == "accessory_head.003"
    assert ap.check_part(part, SKELETON) == []
    x0, x1 = bounds(part.vertices, 0)
    assert x1 - x0 == pytest.approx(0.34)
    assert (x0 + x1) / 2 == pytest.approx(0.0)
    assert bounds(part.vertices, 2)[0] == pytest.approx(RIG.skull_top_z)
    names = [k.name for k in part.shape_keys]
    assert names == ["Basis", "CrownLift"]
    assert part.shape_keys[1].value == 0.0
    for b, l in zip(part.shape_keys[0].coords, part.shape_keys[1].coords):
        assert l[2] - b[2] == pytest.approx(CROWN_LIFT_M)


def test_glasses_on_head_slot_without_crown_lift():
    part = ap.convert(box(), "head", 0, RIG, crown_lift=False)
    assert part.shape_keys == []
    assert ap.check_part(part, SKELETON) == []


@pytest.mark.parametrize("slot", ["neck", "wrist"])
def test_neck_and_wrist_center_on_anchor_with_one_bone(slot):
    part = ap.convert(box(), slot, 1, RIG)
    assert ap.check_part(part, SKELETON) == []
    bone = ap.slot_rule(slot).bone
    assert list(part.groups) == [bone]
    assert set(part.groups[bone].values()) == {1.0}
    anchor = ap.anchor_point(slot, *RIG.bones[bone], RIG.skull_top_z)
    for axis in range(3):
        lo, hi = bounds(part.vertices, axis)
        assert (lo + hi) / 2 == pytest.approx(anchor[axis])


def test_convert_refuses_rig_without_anchor_bone():
    rig = Rig(bones={"Bip01 Head": ((0, 0, 0), (0, 0, 1))}, skull_top_z=1.0)
    with pytest.raises(ValueError):
        ap.convert(box(), "head", 0, rig)


def test_keep_position_when_drop_is_off():
    vs = box(at=(0.1, 0.2, 0.3))
    part = ap.convert(vs, "neck", 0, RIG, drop_to_anchor=False)
    assert part.vertices == vs


# ── 계약을 어긴 파츠를 잡는다 ─────────────────────────────────

def good(slot="head"):
    return ap.convert(box(), slot, 0, RIG)


def test_crown_lift_forced_on_neck_is_flagged():
    part = ap.convert(box(), "neck", 0, RIG, crown_lift=True)
    assert any("only for the head slot" in p for p in ap.check_part(part, SKELETON))


def test_bone_from_another_rig_is_flagged():
    part = good()
    part.groups = {"Bip01 Head": part.groups["mixamorig:Head"]}
    problems = ap.check_part(part, SKELETON)
    assert any("not a bone of the shared skeleton" in p for p in problems)
    assert any("expected one vertex group" in p for p in problems)


def test_second_vertex_group_is_flagged():
    part = good()
    part.groups["mixamorig:Neck"] = {0: 0.5}
    assert any("expected one vertex group" in p for p in ap.check_part(part, SKELETON))


def test_partial_or_missing_weight_is_flagged():
    part = good()
    part.groups["mixamorig:Head"][0] = 0.5
    del part.groups["mixamorig:Head"][1]
    problems = ap.check_part(part, SKELETON)
    assert any("no weight" in p for p in problems)
    assert any("other than 1.0" in p for p in problems)


def test_crown_lift_left_on_is_flagged():
    part = good()
    part.shape_keys[1].value = 1.0  # Blender 5.x 가 새 셰이프키를 1.0 으로 만든다
    assert any("value must be 0.0" in p for p in ap.check_part(part, SKELETON))


def test_wrong_crown_lift_delta_is_flagged():
    part = good()
    lift = part.shape_keys[1]
    lift.coords[0] = (lift.coords[0][0], lift.coords[0][1], lift.coords[0][2] + 0.01)
    assert any("delta must be" in p for p in ap.check_part(part, SKELETON))


def test_mesh_vertices_out_of_sync_with_basis_is_flagged():
    part = good()
    part.vertices = [(x, y, z + 0.001) for x, y, z in part.vertices]
    assert any("differ from Basis" in p for p in ap.check_part(part, SKELETON))


def test_not_parented_to_armature_is_flagged():
    part = good("neck")
    part.parent = None
    assert any("parented" in p for p in ap.check_part(part, SKELETON))


def test_bad_name_or_wrong_slot_is_flagged():
    part = good()
    part.name = "tripo_hat"
    assert ap.check_part(part, SKELETON) == ["not an accessory part name: 'tripo_hat'"]
    part = good("neck")
    assert any("is not a head part" in p for p in ap.check_part(part, SKELETON, slot="head"))


def test_other_wrist_needs_explicit_anchor_bone():
    part = good("wrist")
    part.groups = {"mixamorig:RightForeArm": part.groups["mixamorig:LeftForeArm"]}
    assert ap.check_part(part, SKELETON) != []
    assert ap.check_part(part, SKELETON, anchor_bone="mixamorig:RightForeArm") == []


def test_check_does_not_modify_the_part():
    part = good()
    before = copy.deepcopy(part)
    ap.check_part(part, SKELETON)
    assert part == before


# ── FBX 내보내기 규칙 ──────────────────────────────────────────

def test_contract_options_pass_in_rest_pose():
    assert ap.check_export(ap.fbx_options(), "REST") == []


def test_object_types_may_be_any_set_type():
    opts = ap.fbx_options() | {"object_types": {"MESH", "ARMATURE"}}
    assert ap.check_export(opts, "REST") == []


def test_posed_export_is_flagged():
    assert ap.check_export(ap.fbx_options(), "POSE") == ["export in REST pose, got 'POSE'"]


@pytest.mark.parametrize("key,bad", [
    ("apply_scale_options", "FBX_SCALE_NONE"),
    ("add_leaf_bones", False),
    ("bake_anim", True),
    ("use_selection", False),
    ("object_types", {"MESH"}),
])
def test_each_option_off_contract_is_flagged(key, bad):
    problems = ap.check_export(ap.fbx_options() | {key: bad}, "REST")
    assert len(problems) == 1 and problems[0].startswith(key)


def test_missing_option_is_flagged():
    opts = ap.fbx_options()
    del opts["add_leaf_bones"]
    assert ap.check_export(opts, "REST") == ["add_leaf_bones must be True, got None"]
