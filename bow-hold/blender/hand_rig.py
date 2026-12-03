"""手模型：导入、只留右手和一截前臂、骨骼改名重挂、配皮肤材质、加袖口。

手模型来源：「Hands model rigged」by SomeOne34321，CC BY 4.0
https://sketchfab.com/3d-models/hands-model-rigged-cbefd9fe847541dd8192e3281adf1bce
（原下载包里的 Hands.fbx 与 Color/Normal/Roughness/Occlusion 贴图）
"""
import bpy, bmesh, math, os
from mathutils import Vector, Matrix

MM = 0.001
HAND_SCALE = 0.93          # 按照片里手指宽度和弓杆直径的比例缩放
KEEP_FOREARM = 105 * MM    # 从手腕往肘部保留的前臂长度（其余藏在袖子里，删掉）
FINGER_SLIM = 0.90         # 手指截面收细（长度不变）：原模型手指偏粗，照片里是修长的年轻人的手

# 原模型骨骼名 → 新名字（只保留右臂）
RENAME = {
    'Bone': 'upperarm',
    'Bone.001': 'forearm_01', 'Bone.018': 'forearm_02',
    'Bone.020': 'wrist', 'Bone.002': 'hand',
    'Bone.015': 'thumb_01', 'Bone.016': 'thumb_02', 'Bone.017': 'thumb_03',
    'Bone.012': 'index_01', 'Bone.013': 'index_02', 'Bone.014': 'index_03',
    'Bone.009': 'middle_01', 'Bone.010': 'middle_02', 'Bone.011': 'middle_03',
    'Bone.006': 'ring_01', 'Bone.007': 'ring_02', 'Bone.008': 'ring_03',
    'Bone.003': 'pinky_01', 'Bone.004': 'pinky_02', 'Bone.005': 'pinky_03',
}
FINGERS = ['thumb', 'index', 'middle', 'ring', 'pinky']


def _dominant(me_obj):
    names = {g.index: g.name for g in me_obj.vertex_groups}
    out = []
    for v in me_obj.data.vertices:
        out.append(names[max(v.groups, key=lambda g: g.weight).group] if v.groups else None)
    return out


def import_hand(src_dir):
    """导入 FBX，返回 (armature, mesh)。手腕点放在原点，单位米。"""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(src_dir, 'Hands.fbx'))
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == 'ARMATURE')
    me = next(o for o in new if o.type == 'MESH')
    if arm.animation_data:
        arm.animation_data_clear()
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()

    # 1) 删左臂、上臂和离手腕较远的前臂顶点
    keep = set(RENAME) - {'Bone'}
    wrist = arm.matrix_world @ arm.data.bones['Bone.020'].head_local
    elbow = arm.matrix_world @ arm.data.bones['Bone.001'].head_local
    axis = (elbow - wrist).normalized()
    dom = _dominant(me)
    bm = bmesh.new(); bm.from_mesh(me.data); bm.verts.ensure_lookup_table()
    kill = []
    for v, g in zip(bm.verts, dom):
        p = me.matrix_world @ v.co
        if g not in keep or (p - wrist).dot(axis) > KEEP_FOREARM:
            kill.append(v)
    bmesh.ops.delete(bm, geom=kill, context='VERTS')
    bm.to_mesh(me.data); bm.free()

    # 2) 骨骼：删多余的，改名，手腕挂到前臂下面
    bpy.context.view_layer.objects.active = arm
    for o in bpy.context.selected_objects:
        o.select_set(False)
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    for b in list(eb):
        if b.name not in RENAME or b.name == 'Bone':
            eb.remove(b)
    for old, new_name in RENAME.items():
        if old in eb:
            eb[old].name = new_name
    eb['wrist'].parent = eb['forearm_02']
    eb['wrist'].use_connect = False
    bpy.ops.object.mode_set(mode='OBJECT')
    for g in list(me.vertex_groups):
        if g.name in RENAME:
            g.name = RENAME[g.name]
        if g.name not in RENAME.values() or g.name == 'upperarm':
            me.vertex_groups.remove(g)
    arm.name = arm.data.name = 'HandRig'
    me.name = me.data.name = 'Hand'

    # 3) 以手腕为原点、按比例缩放，并把缩放应用进网格和骨骼
    wrist = arm.matrix_world @ arm.data.bones['wrist'].head_local
    S = Matrix.Diagonal((HAND_SCALE,) * 3).to_4x4() @ Matrix.Translation(-wrist)
    for o in (arm, me):
        o.matrix_world = S @ o.matrix_world
    for o in bpy.context.selected_objects:
        o.select_set(False)
    arm.select_set(True); me.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    slim_fingers(arm, me, FINGER_SLIM)
    subdivide(me, 1)
    return arm, me


def subdivide(me, levels):
    """绑定姿势下细分网格（顶点权重随之插值）。原模型网格较粗，顶点间距 4~5mm，
    比 8.6mm 粗的弓杆细不了多少——不细分的话，弓杆会从两个顶点之间的面上穿过去而查不出来。
    细分后摆姿势、做穿模检查、导出网页，用的都是同一套网格。"""
    for o in bpy.context.selected_objects:
        o.select_set(False)
    me.select_set(True); bpy.context.view_layer.objects.active = me
    mod = me.modifiers.new('subdiv', 'SUBSURF'); mod.levels = levels; mod.render_levels = levels
    mod.uv_smooth = 'PRESERVE_CORNERS'
    while me.modifiers.find('subdiv') > 0:
        bpy.ops.object.modifier_move_up(modifier='subdiv')
    bpy.ops.object.modifier_apply(modifier='subdiv')


def slim_fingers(arm, me, k):
    """把手指顶点朝骨骼轴线收拢（按权重平滑过渡），手指变细、长度不变。拇指根部和手掌不动。"""
    import numpy as np
    bones = [b for b in arm.data.bones if b.name.split('_')[0] in FINGERS and b.name != 'thumb_01']
    segs = {b.name: (np.array(b.head_local), np.array(b.tail_local)) for b in bones}
    gidx = {g.name: g.index for g in me.vertex_groups}
    co = np.array([v.co[:] for v in me.data.vertices])
    disp = np.zeros_like(co)
    for v in me.data.vertices:
        for g in v.groups:
            name = me.vertex_groups[g.group].name
            if name in segs:
                a, b = segs[name]
                ab = b - a; t = np.clip((co[v.index] - a) @ ab / (ab @ ab), 0, 1)
                proj = a + ab * t
                disp[v.index] += g.weight * (proj - co[v.index]) * (1 - k)
    for v, d in zip(me.data.vertices, disp):
        v.co = v.co + __import__('mathutils').Vector(d.tolist())


SKIN_TONE = dict(saturation=1.25, value=0.92, warm=(1.03, 1.0, 0.95))   # 按照片肤色调：更饱和、略暗、偏暖


def toned_color(src_dir, work_dir):
    """生成调过色的皮肤颜色贴图（Blender 渲染和网页共用），返回文件路径。"""
    import numpy as np
    os.makedirs(work_dir, exist_ok=True)
    out = os.path.join(work_dir, 'skin_color.png')
    im = bpy.data.images.load(os.path.join(src_dir, 'Color.png'))
    w, h = im.size
    px = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(-1, 4)
    rgb = px[:, :3]
    lum = (rgb @ np.array([0.299, 0.587, 0.114], np.float32))[:, None]
    rgb = lum + (rgb - lum) * SKIN_TONE['saturation']
    rgb = rgb * SKIN_TONE['value'] * np.array(SKIN_TONE['warm'], np.float32)
    px[:, :3] = np.clip(rgb, 0, 1); px[:, 3] = 1.0
    new = bpy.data.images.new('skin_color', w, h, alpha=False)
    new.pixels.foreach_set(px.ravel())
    new.filepath_raw = out; new.file_format = 'PNG'; new.save()
    bpy.data.images.remove(new); bpy.data.images.remove(im)
    return out


def skin_material(src_dir, color_path=None):
    def img(name, cs):
        path = name if os.path.isabs(name) else os.path.join(src_dir, name)
        im = bpy.data.images.load(path, check_existing=True)
        im.colorspace_settings.name = cs
        return im
    mat = bpy.data.materials.new('Skin')
    nt = mat.node_tree; nodes, links = nt.nodes, nt.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    t_col = nodes.new('ShaderNodeTexImage'); t_col.image = img(color_path or 'Color.png', 'sRGB')
    t_rgh = nodes.new('ShaderNodeTexImage'); t_rgh.image = img('Roughness.png', 'Non-Color')
    t_nrm = nodes.new('ShaderNodeTexImage'); t_nrm.image = img('Normal.png', 'Non-Color')
    t_ao = nodes.new('ShaderNodeTexImage'); t_ao.image = img('Occlusion.TGA.png', 'Non-Color'); t_ao.label = 'AO (web only)'
    nmap = nodes.new('ShaderNodeNormalMap')
    links.new(t_col.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(t_rgh.outputs['Color'], bsdf.inputs['Roughness'])
    links.new(t_nrm.outputs['Color'], nmap.inputs['Color'])
    links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Subsurface Weight'].default_value = 0.2
    bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.35, 0.2)
    bsdf.inputs['Subsurface Scale'].default_value = 0.004
    return mat


def _fabric(name, color, rough):
    m = bpy.data.materials.new(name)
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Sheen Weight'].default_value = 0.4
    return m


def add_sleeves(arm, me):
    """白衬衫袖口 + 橄榄绿毛衣袖子，刚性挂在 forearm_02 / forearm_01 骨骼上。"""
    W = arm.matrix_world
    wrist = W @ arm.data.bones['wrist'].head_local
    elbow = W @ arm.data.bones['forearm_01'].head_local
    ax = (elbow - wrist).normalized()
    # 用前臂顶点量截面大小
    ref = ax.cross(Vector((0, 0, 1))).normalized() if abs(ax.z) < 0.9 else Vector((1, 0, 0))
    up = ref.cross(ax).normalized()
    pts = [me.matrix_world @ v.co for v in me.data.vertices]

    def section(t):
        a, b = 0.0, 0.0
        for p in pts:
            d = p - wrist
            if abs(d.dot(ax) - t) < 6 * MM:
                q = d - ax * d.dot(ax)
                a = max(a, abs(q.dot(ref))); b = max(b, abs(q.dot(up)))
        return a, b

    def tube(name, t0, t1, pad0, pad1, mat, bone, flare=0.0, segs=40, rings=8, wobble=0.0):
        bm = bmesh.new()
        allr = []
        for i in range(rings + 1):
            t = t0 + (t1 - t0) * i / rings
            a, b = section(min(t, KEEP_FOREARM - 8 * MM))
            pad = pad0 + (pad1 - pad0) * i / rings + (flare if i == 0 else 0)
            ring = []
            for s in range(segs):
                ang = 2 * math.pi * s / segs
                w = 1 + wobble * math.sin(ang * 5 + i * 1.3) * math.sin(ang * 3)
                p = wrist + ax * t + ref * math.cos(ang) * (a + pad) * w + up * math.sin(ang) * (b + pad) * w
                ring.append(bm.verts.new(p))
            allr.append(ring)
        for i in range(rings):
            for s in range(segs):
                bm.faces.new((allr[i][s], allr[i][(s + 1) % segs], allr[i + 1][(s + 1) % segs], allr[i + 1][s]))
        # 袖口加一点厚度（往里翻一圈）
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name); bm.to_mesh(mesh); bm.free()
        for p in mesh.polygons:
            p.use_smooth = True
        mesh.materials.append(mat)
        ob = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(ob)
        sol = ob.modifiers.new('thick', 'SOLIDIFY'); sol.thickness = 2.0 * MM; sol.offset = -1
        # 刚性挂到骨骼
        mw = ob.matrix_world.copy()
        ob.parent = arm; ob.parent_type = 'BONE'; ob.parent_bone = bone
        bpy.context.view_layer.update()
        ob.matrix_world = mw
        return ob

    shirt = _fabric('Shirt', (0.80, 0.80, 0.78), 0.85)
    knit = _fabric('Knit', (0.030, 0.040, 0.020), 0.95)
    cuff = tube('Cuff', 42 * MM, 95 * MM, 5.5 * MM, 7.5 * MM, shirt, 'forearm_02', flare=1.5 * MM, wobble=0.015)
    sleeve = tube('Sleeve', 88 * MM, 200 * MM, 13 * MM, 20 * MM, knit, 'forearm_01', flare=1.0 * MM, wobble=0.03)
    return cuff, sleeve
