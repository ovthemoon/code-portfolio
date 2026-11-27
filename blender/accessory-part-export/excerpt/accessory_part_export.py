"""원본 scripts/blender/accessory_part_export.py 발췌. Blender(bpy)가 필요해서 이 폴더에서는 실행하지 않는다.

같은 판단을 bpy 없이 다시 쓴 버전은 ../accessory_part.py 에 있다.
- 원본 1-15행(사용법)은 내보내기 경로 예시가 들어 있어 뺐다.
- 6단계 FBX 내보내기는 출력 경로와 텍스처 옵션을 가리고 계약 옵션만 남겼다.
"""

# 장신구 파츠 변환/내보내기: Tripo(등 외부 생성) 메쉬 → OpenDesk 의상 파츠 FBX.
#
# 계약 (이 스크립트가 지키는 것. 어기면 런타임이 조용히 무시하거나 위치가 틀어진다):
#   - 부착은 코드가 아니라 **스킨 웨이트**가 결정한다: 앵커 뼈 1개에 전 정점 1.0.
#     (CharacterPartSwapper 는 웨이트가 가리키는 뼈로 리맵할 뿐 슬롯별 뼈를 모른다.)
#   - head 슬롯만 "CrownLift" 셰이프키를 갖는다: 풀 델타 = +87mm 수직 상승.
#     WardrobeApplier 가 헤어 옵션의 _crownLift(= 정수리 높이 mm / 87)를 가중치로 먹인다.
#     이 상수를 바꾸면 WardrobePartOptionSO 의 주석/기입값과 함께 바꿔야 한다.
#   - FBX 내보내기 전 mesh.vertices == Basis 동기화 필수. Blender FBX 익스포터는
#     Basis 가 아니라 mesh.vertices 를 기준 지오메트리로 쓴다.
#   - REST 포즈에서 내보낸다. apply_scale_options='FBX_SCALE_UNITS',
#     add_leaf_bones=True, bake_anim=False (기존 파츠 전체와 동일 계약).

import bpy
from mathutils import Vector

ARMATURE_NAME = "Armature"
BODY_NAME = "model_sd.001"
CROWN_LIFT_M = 0.087  # CrownLift 셰이프키 풀 델타(+z). 헤어 _crownLift 정규화 분모와 한 쌍.

# 슬롯 → (앵커 뼈, 기준점 계산). 손목은 왼손 기준(시계 관례). 오른손목/양손목
# 장신구는 웨이트를 그쪽 뼈로 실으면 되고 슬롯은 그대로 wrist 를 쓴다.
_SLOTS = {
    "head":  {"bone": "mixamorig:Head",        "prefix": "accessory_head"},
    "neck":  {"bone": "mixamorig:Neck",        "prefix": "accessory_neck"},
    "wrist": {"bone": "mixamorig:LeftForeArm", "prefix": "accessory_wrist"},
}


def _skull_top_z(dg):
    """맨머리 정수리 z (head 슬롯의 얹힘 기준). 하드코딩 대신 매번 실측."""
    body = bpy.data.objects[BODY_NAME]
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ev.matrix_world
    z = max((mw @ v.co).z for v in me.vertices)
    ev.to_mesh_clear()
    return z


def _anchor_point(slot, dg):
    arm = bpy.data.objects[ARMATURE_NAME]
    bone = arm.pose.bones[_SLOTS[slot]["bone"]]
    head_w = arm.matrix_world @ bone.head
    tail_w = arm.matrix_world @ bone.tail
    if slot == "head":
        # 모자는 뼈 위치가 아니라 두개골 꼭대기에 얹는다.
        return Vector((0.0, head_w.y, _skull_top_z(dg)))
    if slot == "wrist":
        return tail_w  # ForeArm 끝 = 손목
    return (head_w + tail_w) / 2  # neck: 뼈 중간


def convert_accessory(src_name, slot, number, fit_width_mm=0, export_dir=None,
                      drop_to_anchor=True, crown_lift=None, embed_textures=True):
    # crown_lift: None = head 슬롯이면 켠다. 모자처럼 "헤어 위에 얹히는" 것만 켜야 한다.
    # 안경/머리핀은 두개골 고정이라 켜면 큰 헤어에서 87mm 떠오른다(False 로 부를 것).
    assert slot in _SLOTS, f"slot must be one of {list(_SLOTS)}"
    cfg = _SLOTS[slot]
    part_name = f"{cfg['prefix']}.{number:03d}"
    src = bpy.data.objects[src_name]
    assert src.type == "MESH", "src must be a mesh object"
    dg = bpy.context.evaluated_depsgraph_get()

    # ── 1. 트랜스폼 정리 + 스케일 맞춤 ─────────────────────────────
    bpy.ops.object.select_all(action="DESELECT")
    src.select_set(True)
    bpy.context.view_layer.objects.active = src
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    if fit_width_mm > 0:
        xs = [v.co.x for v in src.data.vertices]
        cur_w = max(xs) - min(xs)
        if cur_w > 1e-9:
            f = (fit_width_mm / 1000.0) / cur_w
            for v in src.data.vertices:
                v.co *= f

    # ── 2. 앵커로 이동 ────────────────────────────────────────────
    if drop_to_anchor:
        anchor = _anchor_point(slot, dg)
        zs = [v.co.z for v in src.data.vertices]
        xs = [v.co.x for v in src.data.vertices]
        ys = [v.co.y for v in src.data.vertices]
        center = Vector(((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, min(zs)))
        if slot != "head":
            center.z = (max(zs) + min(zs)) / 2  # 목/손목은 바닥이 아니라 중심을 맞춘다
        delta = anchor - center
        for v in src.data.vertices:
            v.co += delta

    # ── 3. 리깅: 앵커 뼈 1개, 전 정점 1.0 ─────────────────────────
    arm = bpy.data.objects[ARMATURE_NAME]
    src.name = part_name
    src.data.name = part_name
    for vg in list(src.vertex_groups):
        src.vertex_groups.remove(vg)
    g = src.vertex_groups.new(name=cfg["bone"])
    g.add(list(range(len(src.data.vertices))), 1.0, "REPLACE")
    for m in list(src.modifiers):
        if m.type == "ARMATURE":
            src.modifiers.remove(m)
    mod = src.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    src.parent = arm

    # ── 4. head 슬롯: CrownLift 셰이프키 ─────────────────────────
    if crown_lift is None:
        crown_lift = slot == "head"
    if crown_lift:
        if src.data.shape_keys:
            # 외부 산출물이 셰이프키를 들고 왔으면 형상을 굳히고 버린다.
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        basis = src.shape_key_add(name="Basis", from_mix=False)
        lift = src.shape_key_add(name="CrownLift", from_mix=False)
        lift.value = 0.0  # Blender 5.x 는 1.0 으로 만든다. 켜진 채 두면 FBX 에 가중치 100 이 실린다
        for i in range(len(src.data.vertices)):
            lift.data[i].co = basis.data[i].co + Vector((0, 0, CROWN_LIFT_M))

    # ── 5. mesh.vertices ← Basis 동기화 (내보내기 기준 지오메트리) ──
    if src.data.shape_keys:
        basis = src.data.shape_keys.key_blocks[0]
        for i, v in enumerate(src.data.vertices):
            v.co = basis.data[i].co.copy()

    # ── 6. FBX 내보내기 (출력 경로와 텍스처 옵션은 가림) ─────────────
    if export_dir:
        out = ...  # [가림] 출력 경로 구성
        prev_pose = arm.data.pose_position
        arm.data.pose_position = "REST"
        bpy.ops.object.select_all(action="DESELECT")
        src.select_set(True)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.export_scene.fbx(
            filepath=out,
            use_selection=True,
            object_types={"ARMATURE", "MESH"},
            apply_scale_options="FBX_SCALE_UNITS",
            add_leaf_bones=True,
            bake_anim=False,
            # [가림] 텍스처 처리 옵션
        )
        arm.data.pose_position = prev_pose

    return src
