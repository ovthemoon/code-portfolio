"""장신구 파츠 변환의 판단 부분을 bpy 없이 떼어 낸 모듈.

원본(excerpt/accessory_part_export.py)은 Blender 안에서 메시를 직접 고친다.
여기서는 같은 순서를 좌표 목록과 사전으로 다시 쓰고, 원본 주석의 계약을 검사 함수로 옮겼다.

- slot_rule, part_name, parse_part_name: 슬롯별 앵커 뼈와 파츠 이름 규칙
- fit_scale, anchor_point, drop_offset: 크기 맞춤과 앵커로 옮기는 양
- convert: 원본 convert_accessory 의 1~5단계(정리, 이동, 리깅, CrownLift, Basis 동기화)
- check_part, check_export: 내보내기 전에 계약을 어겼는지 문제 목록으로 돌려준다
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

Vec = tuple[float, float, float]

ARMATURE_NAME = "Armature"
BASIS_KEY = "Basis"
CROWN_LIFT_KEY = "CrownLift"
# CrownLift 셰이프키의 풀 델타(+z, m). 헤어 쪽 정규화 분모와 한 쌍이라 한쪽만 바꾸면 안 된다.
CROWN_LIFT_M = 0.087
TOLERANCE_M = 1e-6


@dataclass(frozen=True)
class SlotRule:
    bone: str          # 전 정점을 1.0 으로 싣는 앵커 뼈
    prefix: str        # 파츠 이름 앞부분이자 Unity 쪽 슬롯 이름
    rest_on_bottom: bool  # True 면 바닥을 앵커에 얹고, False 면 중심을 맞춘다


# 손목은 왼손 기준이다. 다른 손목에 둘 때는 웨이트만 그쪽 뼈로 싣고 슬롯은 wrist 를 쓴다.
SLOTS: dict[str, SlotRule] = {
    "head": SlotRule("mixamorig:Head", "accessory_head", rest_on_bottom=True),
    "neck": SlotRule("mixamorig:Neck", "accessory_neck", rest_on_bottom=False),
    "wrist": SlotRule("mixamorig:LeftForeArm", "accessory_wrist", rest_on_bottom=False),
}

# FBX 내보내기 계약. 기존 파츠 전체와 같은 값이다. 경로와 텍스처 옵션은 싣지 않았다.
FBX_RULES: dict[str, object] = {
    "use_selection": True,
    "object_types": frozenset({"ARMATURE", "MESH"}),
    "apply_scale_options": "FBX_SCALE_UNITS",
    "add_leaf_bones": True,
    "bake_anim": False,
}
EXPORT_POSE = "REST"

_NAME_RE = re.compile(r"^(?P<prefix>[a-z_]+)\.(?P<number>\d{3})$")


# ── 슬롯과 이름 ────────────────────────────────────────────────

def slot_rule(slot: str) -> SlotRule:
    if slot not in SLOTS:
        raise ValueError(f"slot must be one of {list(SLOTS)}: {slot!r}")
    return SLOTS[slot]


def part_name(slot: str, number: int) -> str:
    """accessory_head.000 같은 파츠 이름. 번호는 세 자리라 0~999 만 받는다."""
    rule = slot_rule(slot)
    if isinstance(number, bool) or not isinstance(number, int) or not 0 <= number <= 999:
        raise ValueError(f"number must be an int in 0..999: {number!r}")
    return f"{rule.prefix}.{number:03d}"


def parse_part_name(name: str) -> tuple[str, int]:
    """파츠 이름에서 (슬롯, 번호)를 읽는다. 규칙에 맞지 않으면 ValueError."""
    m = _NAME_RE.match(name)
    if m:
        for slot, rule in SLOTS.items():
            if rule.prefix == m["prefix"]:
                return slot, int(m["number"])
    raise ValueError(f"not an accessory part name: {name!r}")


def wants_crown_lift(slot: str, crown_lift: bool | None = None) -> bool:
    """None 이면 head 슬롯만 켠다. 안경이나 머리핀처럼 두개골에 붙는 것은 False 로 불러야 한다."""
    slot_rule(slot)
    return slot == "head" if crown_lift is None else bool(crown_lift)


# ── 크기와 위치 ────────────────────────────────────────────────

def _bounds(vertices: list[Vec], axis: int) -> tuple[float, float]:
    vals = [v[axis] for v in vertices]
    return min(vals), max(vals)


def fit_scale(vertices: list[Vec], fit_width_mm: float) -> float:
    """가로(x) 폭을 fit_width_mm 로 맞추는 배율. 0 이하거나 폭이 없으면 1.0."""
    if fit_width_mm <= 0 or not vertices:
        return 1.0
    lo, hi = _bounds(vertices, 0)
    width = hi - lo
    if width <= 1e-9:
        return 1.0
    return (fit_width_mm / 1000.0) / width


def anchor_point(slot: str, bone_head: Vec, bone_tail: Vec, skull_top_z: float) -> Vec:
    """슬롯별 기준점. head 는 뼈가 아니라 맨머리 정수리, wrist 는 아래팔 끝, neck 은 뼈 중간."""
    slot_rule(slot)
    if slot == "head":
        return (0.0, bone_head[1], skull_top_z)
    if slot == "wrist":
        return tuple(bone_tail)
    return tuple((h + t) / 2 for h, t in zip(bone_head, bone_tail))


def drop_offset(slot: str, vertices: list[Vec], anchor: Vec) -> Vec:
    """메시를 앵커로 옮기는 이동량. x, y 는 경계 상자 중심, z 는 슬롯 규칙(바닥 또는 중심)."""
    rule = slot_rule(slot)
    (x0, x1), (y0, y1), (z0, z1) = (_bounds(vertices, a) for a in range(3))
    z = z0 if rule.rest_on_bottom else (z0 + z1) / 2
    center = ((x0 + x1) / 2, (y0 + y1) / 2, z)
    return tuple(a - c for a, c in zip(anchor, center))


# ── 변환 결과와 변환 ───────────────────────────────────────────

@dataclass(frozen=True)
class Rig:
    """공통 뼈대. bones 는 뼈 이름 → (head, tail) 월드 좌표, skull_top_z 는 맨머리 정수리 높이."""
    bones: dict[str, tuple[Vec, Vec]]
    skull_top_z: float


@dataclass
class ShapeKey:
    name: str
    coords: list[Vec]
    value: float = 0.0


@dataclass
class Part:
    name: str
    vertices: list[Vec]                          # mesh.vertices. FBX 익스포터가 기준으로 쓰는 좌표
    groups: dict[str, dict[int, float]]          # 정점 그룹 이름 → {정점 번호: 웨이트}
    shape_keys: list[ShapeKey] = field(default_factory=list)
    parent: str | None = None
    armature_target: str | None = None


def _add(v: Vec, d: Vec) -> Vec:
    return (v[0] + d[0], v[1] + d[1], v[2] + d[2])


def convert(vertices: list[Vec], slot: str, number: int, rig: Rig, *,
            fit_width_mm: float = 0, drop_to_anchor: bool = True,
            crown_lift: bool | None = None) -> Part:
    """원본 convert_accessory 의 1~5단계. vertices 는 트랜스폼을 적용한 뒤의 좌표로 받는다."""
    rule = slot_rule(slot)
    name = part_name(slot, number)
    if not vertices:
        raise ValueError("mesh has no vertices")
    if rule.bone not in rig.bones:
        raise ValueError(f"anchor bone missing in rig: {rule.bone}")
    verts = [tuple(map(float, v)) for v in vertices]

    # 1. 크기 맞춤. 원본처럼 원점 기준으로 곱한다.
    f = fit_scale(verts, fit_width_mm)
    verts = [(x * f, y * f, z * f) for x, y, z in verts]

    # 2. 앵커로 이동
    if drop_to_anchor:
        head, tail = rig.bones[rule.bone]
        anchor = anchor_point(slot, head, tail, rig.skull_top_z)
        d = drop_offset(slot, verts, anchor)
        verts = [_add(v, d) for v in verts]

    # 3. 리깅: 기존 그룹을 지우고 앵커 뼈 하나에 전 정점 1.0
    part = Part(
        name=name,
        vertices=verts,
        groups={rule.bone: {i: 1.0 for i in range(len(verts))}},
        parent=ARMATURE_NAME,
        armature_target=ARMATURE_NAME,
    )

    # 4. CrownLift. 값은 0.0 으로 둔다(켜진 채 두면 FBX 에 가중치가 실린다).
    if wants_crown_lift(slot, crown_lift):
        basis = list(verts)
        lift = [_add(v, (0.0, 0.0, CROWN_LIFT_M)) for v in basis]
        part.shape_keys = [ShapeKey(BASIS_KEY, basis), ShapeKey(CROWN_LIFT_KEY, lift, 0.0)]

    # 5. mesh.vertices 를 Basis 와 맞춘다.
    if part.shape_keys:
        part.vertices = list(part.shape_keys[0].coords)
    return part


# ── 계약 검사 ──────────────────────────────────────────────────

def _close(a: Vec, b: Vec, tol: float = TOLERANCE_M) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def check_part(part: Part, skeleton: set[str] | dict, *, slot: str | None = None,
               anchor_bone: str | None = None) -> list[str]:
    """내보내기 전 파츠가 계약을 지키는지 본다. 빈 목록이면 통과.

    slot 을 주지 않으면 이름에서 읽는다. anchor_bone 은 왼손목이 아닌 손목처럼
    슬롯 기본 뼈 대신 다른 뼈에 웨이트를 실었을 때만 준다.
    """
    problems: list[str] = []
    try:
        name_slot, _ = parse_part_name(part.name)
    except ValueError as e:
        return [str(e)]
    if slot is not None and slot != name_slot:
        problems.append(f"name {part.name!r} is not a {slot} part")
    slot = slot or name_slot
    bone = anchor_bone or slot_rule(slot).bone
    n = len(part.vertices)

    # 부착은 웨이트가 정한다: 뼈 하나, 전 정점 1.0, 그 뼈가 공통 뼈대에 있어야 한다.
    for g in part.groups:
        if g not in skeleton:
            problems.append(f"vertex group {g!r} is not a bone of the shared skeleton")
    if list(part.groups) != [bone]:
        problems.append(f"expected one vertex group {bone!r}, got {sorted(part.groups)}")
    weights = part.groups.get(bone, {})
    missing = [i for i in range(n) if i not in weights]
    off = [i for i, w in weights.items() if abs(w - 1.0) > 1e-6]
    if missing:
        problems.append(f"{len(missing)} vertices have no weight on {bone!r}")
    if off:
        problems.append(f"{len(off)} vertices have weight other than 1.0 on {bone!r}")
    if part.parent != ARMATURE_NAME or part.armature_target != ARMATURE_NAME:
        problems.append(f"part must be parented to and deformed by {ARMATURE_NAME!r}")

    # 셰이프키: CrownLift 는 head 만, 값 0, 전 정점 +z 같은 델타, mesh.vertices == Basis.
    keys = {k.name: k for k in part.shape_keys}
    if part.shape_keys:
        basis = part.shape_keys[0]
        if basis.name != BASIS_KEY:
            problems.append(f"first shape key must be {BASIS_KEY!r}, got {basis.name!r}")
        if len(basis.coords) != n or not all(_close(a, b) for a, b in zip(part.vertices, basis.coords)):
            problems.append("mesh vertices differ from Basis (FBX exports mesh vertices)")
        lift = keys.get(CROWN_LIFT_KEY)
        if lift is not None:
            if slot != "head":
                problems.append(f"{CROWN_LIFT_KEY} is only for the head slot")
            if abs(lift.value) > 1e-9:
                problems.append(f"{CROWN_LIFT_KEY} value must be 0.0, got {lift.value}")
            want = (0.0, 0.0, CROWN_LIFT_M)
            bad = len(lift.coords) != n or not all(
                _close((l[0] - b[0], l[1] - b[1], l[2] - b[2]), want)
                for l, b in zip(lift.coords, basis.coords))
            if bad:
                problems.append(f"{CROWN_LIFT_KEY} delta must be +{CROWN_LIFT_M} m on z for every vertex")
    return problems


def fbx_options() -> dict[str, object]:
    """계약대로의 FBX 내보내기 옵션(경로와 텍스처 옵션 제외)."""
    return dict(FBX_RULES)


def check_export(options: dict[str, object], pose_position: str) -> list[str]:
    """내보내기 호출이 계약(REST 포즈, 단위 스케일, 리프 뼈, 애니메이션 굽기 끔)을 지키는지 본다."""
    problems: list[str] = []
    if pose_position != EXPORT_POSE:
        problems.append(f"export in {EXPORT_POSE} pose, got {pose_position!r}")
    for key, want in FBX_RULES.items():
        got = options.get(key)
        if isinstance(want, frozenset):
            got = frozenset(got) if got is not None else None
        if got != want:
            problems.append(f"{key} must be {want!r}, got {got!r}")
    return problems
