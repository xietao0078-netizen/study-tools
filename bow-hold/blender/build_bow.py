"""按真实尺寸搭一把小提琴弓（单位：米）。

坐标约定（Blender 世界坐标）：
  X 沿弓杆指向弓尖；Z 朝上（弓杆在上、马尾在下）；
  -Y 是「手指垂下来的那一侧」（照片 1 正面机位在 -Y 方向往 +Y 看）。
  原点 = 弓尾螺丝的前端面中心（弓杆轴线上）。

尺寸按照片 1 的比例推算（弓杆直径 8.6mm、螺丝长 18mm 作标尺，约 3.95 像素/毫米）：
  马尾库后端距螺丝 15mm、长 48mm；百合花饰在马尾库后端往前 14mm，贝壳眼 35.6mm；
  皮套 66~99mm；金色缠丝 99~139mm；整根弓杆到弓头约 710mm。

用法：作为模块被 build_scene.py 调用：build_bow.build(textures_dir)
"""
import bpy, bmesh, math, os
from mathutils import Vector, Matrix

MM = 0.001
FROG_X0 = 15 * MM          # 马尾库后端
FROG_LEN = 48 * MM
FROG_TOP = -2.5 * MM       # 马尾库顶面（嵌进弓杆一点，免得有缝）
FROG_BOT = -26.0 * MM
HAIR_Z = -19.0 * MM        # 马尾中心高度
LEATHER = (66 * MM, 99 * MM)
WINDING = (99 * MM, 139 * MM)
STICK_END = 0.700
HEAD_X = 0.712


CAMBER = 0.009            # 弓杆弯度：中段向马尾方向下沉约 9mm
CAMBER_START = 0.12       # 手握的这一段基本是直的


def stick_z(x):
    x0, x1 = CAMBER_START, STICK_END
    if x <= x0 or x >= x1:
        return 0.0
    t = (x - x0) / (x1 - x0)
    return -CAMBER * math.sin(math.pi * t)


def stick_r(x):
    if x < 0.25:
        return 4.3 * MM
    t = min(1.0, (x - 0.25) / (STICK_END - 0.25))
    return (4.3 - 1.6 * t) * MM


def frog_halfwidth(z):
    """马尾库宽度：顶部 9mm、底部 13mm。"""
    t = min(1.0, max(0.0, (FROG_TOP - z) / (FROG_TOP - FROG_BOT)))
    return (4.5 + 2.0 * t) * MM


def frog_halfwidth_np(z):
    import numpy as np
    t = np.clip((FROG_TOP - z) / (FROG_TOP - FROG_BOT), 0.0, 1.0)
    return (4.5 + 2.0 * t) * MM


# ---------- 材质 ----------
def principled(name, base, rough=0.4, metal=0.0, coat=0.0, image=None, repeat=True):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*base, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = coat
    if image:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = image
        t.extension = 'REPEAT' if repeat else 'EXTEND'
        if base != (1.0, 1.0, 1.0):
            mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
            mix.inputs['Factor'].default_value = 1.0
            nt.links.new(t.outputs['Color'], mix.inputs['A'])
            mix.inputs['B'].default_value = (*base, 1)
            nt.links.new(mix.outputs['Result'], b.inputs['Base Color'])
        else:
            nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
    return m


def load_img(tex_dir, name, cs='sRGB'):
    im = bpy.data.images.load(os.path.join(tex_dir, name), check_existing=True)
    im.colorspace_settings.name = cs
    return im


# ---------- 几何工具 ----------
def new_obj(name, bm, mats, parent=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if parent:
        ob.parent = parent
    for p in me.polygons:
        p.use_smooth = True
    return ob


def tube(bm, uv, xs, radius_fn, center_fn, sides=24, mat=0, uv_mode=None, cap0=False, cap1=False, u_scale=1.0, v_scale=1.0):
    """沿 X 的管子。uv_mode='around'：u=周向、v=沿长；'along'：u=沿长、v=周向。"""
    rings = []
    for x in xs:
        c = center_fn(x); r = radius_fn(x)
        ring = []
        for s in range(sides + 1):
            a = 2 * math.pi * s / sides
            ring.append(bm.verts.new((x, c[1] + r * math.sin(a), c[2] + r * math.cos(a))))
        rings.append(ring)
    L = xs[-1] - xs[0]
    for i in range(len(xs) - 1):
        for s in range(sides):
            f = bm.faces.new((rings[i][s], rings[i + 1][s], rings[i + 1][s + 1], rings[i][s + 1]))
            f.material_index = mat
            for loop, (ii, ss) in zip(f.loops, ((i, s), (i + 1, s), (i + 1, s + 1), (i, s + 1))):
                along = (xs[ii] - xs[0]) / L
                around = ss / sides
                if uv_mode == 'along':
                    loop[uv].uv = (along * u_scale, around * v_scale)
                else:
                    loop[uv].uv = (around * u_scale, along * v_scale)
    # 管子的接缝顶点合并（s=0 与 s=sides 位置相同，但 UV 不同，所以保留分开）
    # 环上顶点的顺序本身朝 -X，所以起点端直接用、终点端反过来
    if cap0:
        f = bm.faces.new(rings[0][:-1]); f.material_index = mat; f.smooth = False
    if cap1:
        f = bm.faces.new(list(reversed(rings[-1][:-1]))); f.material_index = mat; f.smooth = False
    return rings


def straight(c):
    return lambda x: c


def build(tex_dir):
    T_leather = load_img(tex_dir, 'leather.jpg')
    T_wind = load_img(tex_dir, 'winding.png')
    T_frog = load_img(tex_dir, 'frog_side.jpg')
    T_hair = load_img(tex_dir, 'hair.png')

    M_stick = principled('Bow_Stick', (0.055, 0.010, 0.007), rough=0.25, coat=0.5)
    M_ebony = principled('Bow_Ebony', (0.012, 0.011, 0.011), rough=0.32, coat=0.3)
    M_gold = principled('Bow_Gold', (0.95, 0.70, 0.32), rough=0.26, metal=1.0)
    M_pearl = principled('Bow_Pearl', (0.86, 0.86, 0.83), rough=0.22, coat=0.6)
    M_leather = principled('Bow_Leather', (1.0, 1.0, 1.0), rough=0.42, coat=0.4, image=T_leather)
    M_wind = principled('Bow_Winding', (1.0, 1.0, 1.0), rough=0.3, metal=1.0, image=T_wind)
    M_frog = principled('Bow_FrogSide', (1.0, 1.0, 1.0), rough=0.32, coat=0.3, image=T_frog, repeat=False)
    M_hair = principled('Bow_Hair', (1.0, 1.0, 1.0), rough=0.6, image=T_hair)
    M_silver = principled('Bow_Silver', (0.82, 0.82, 0.84), rough=0.25, metal=1.0)

    root = bpy.data.objects.new('Bow', None)
    bpy.context.scene.collection.objects.link(root)
    root.empty_display_size = 0.05

    center = lambda x: (x, 0.0, stick_z(x))

    # 弓杆
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    xs = [i * MM for i in range(0, 90, 2)] + [x * MM for x in range(90, 300, 6)] + [x * MM for x in range(300, 701, 12)]
    xs = sorted(set([round(x, 6) for x in xs] + [STICK_END]))
    tube(bm, uv, xs, stick_r, center, sides=20, cap0=False, cap1=True)
    stick = new_obj('Bow_Stick', bm, [M_stick], root)

    # 螺丝（弓尾）：[端帽+珍珠片][金环][乌木带+珍珠点][金环][乌木领]
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    segs = [(-18.0, -16.8, 1, 4.25), (-16.8, -14.6, 2, 4.45), (-14.6, -5.6, 1, 4.4), (-5.6, -3.4, 2, 4.45), (-3.4, 0.2, 1, 4.3)]
    for x0, x1, mi, r in segs:
        tube(bm, uv, [x0 * MM, x1 * MM], straight(r * MM), center, sides=24, mat=mi - 1 if mi == 1 else 1,
             cap0=(x0 == -18.0))
    button = new_obj('Bow_Button', bm, [M_ebony, M_gold], root)
    # 端面珍珠片 + 乌木带上的珍珠点
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    tube(bm, uv, [-18.25 * MM, -17.9 * MM], straight(2.4 * MM), center, sides=20, cap0=True)
    for k in range(8):
        a = 2 * math.pi * k / 8
        p = Vector((-10.1 * MM, 4.38 * MM * math.sin(a), 4.38 * MM * math.cos(a)))
        n = Vector((0, math.sin(a), math.cos(a)))
        geom = bmesh.ops.create_circle(bm, cap_ends=True, segments=12, radius=1.15 * MM)
        rot = n.to_track_quat('Z', 'X').to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=Matrix.Translation(p + n * 0.05 * MM) @ rot, verts=geom['verts'])
    new_obj('Bow_ButtonPearl', bm, [M_pearl], root)

    # 皮套（蛇皮）和金色缠丝
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    xs = [LEATHER[0] + (LEATHER[1] - LEATHER[0]) * i / 8 for i in range(9)]
    tube(bm, uv, xs, straight(5.0 * MM), center, sides=28, uv_mode='around', u_scale=1.0, v_scale=0.65)
    # 两端斜削的小台阶
    leather = new_obj('Bow_Leather', bm, [M_leather], root)
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    xs = [WINDING[0] + (WINDING[1] - WINDING[0]) * i / 16 for i in range(17)]
    # 贴图一格 = 16 圈丝，每圈 0.36mm
    tube(bm, uv, xs, straight(4.85 * MM), center, sides=28, uv_mode='along', u_scale=(WINDING[1] - WINDING[0]) / (16 * 0.36 * MM), v_scale=1.0)
    winding = new_obj('Bow_Winding', bm, [M_wind], root)
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    for x0 in (WINDING[0] - 0.4 * MM, WINDING[1] - 1.4 * MM):
        tube(bm, uv, [x0, x0 + 1.8 * MM], straight(5.15 * MM), center, sides=28)
    new_obj('Bow_WindingRings', bm, [M_gold], root)

    # 马尾库：侧面轮廓（x 从后端起算，单位 mm）
    prof = [(0, -2.5), (0, -26.0), (44.0, -26.0), (47.2, -25.6), (47.6, -16.5), (46.6, -14.6),
            (44.2, -12.6), (43.0, -10.2), (43.6, -7.6), (45.6, -5.4), (48.6, -3.8), (52.0, -2.6)]
    prof = [(px * FROG_LEN / (52 * MM), pz) for px, pz in prof]
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    L, R = [], []
    for (px, pz) in prof:
        x = FROG_X0 + px * MM; z = pz * MM; hw = frog_halfwidth(z)
        L.append(bm.verts.new((x, +hw, z))); R.append(bm.verts.new((x, -hw, z)))
    n = len(prof)
    fl = bm.faces.new(L); fr = bm.faces.new(list(reversed(R)))
    for f, side in ((fl, 1), (fr, -1)):
        f.material_index = 1
        for loop in f.loops:
            co = loop.vert.co
            loop[uv].uv = ((co.x - FROG_X0) / FROG_LEN, (co.z - FROG_BOT) / (FROG_TOP - FROG_BOT))
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((L[i], L[j], R[j], R[i]))
        f.material_index = 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    frog = new_obj('Bow_Frog', bm, [M_ebony, M_frog], root)
    # 平面着色 + 小倒角：侧面保持平整（自定义法线导出到网页后会被抹圆，导致整面发灰）
    for p in frog.data.polygons:
        p.use_smooth = False
    bev = frog.modifiers.new('bevel', 'BEVEL'); bev.width = 0.7 * MM; bev.segments = 3; bev.limit_method = 'ANGLE'
    bev.angle_limit = math.radians(35)

    # 贝壳眼（两侧各一）：金圈 + 珍珠片
    bm = bmesh.new(); bmp = bmesh.new()
    ex, ez = FROG_X0 + 35.6 * MM, -13.5 * MM
    for s in (1, -1):
        hw = frog_halfwidth(ez)
        for b_, r, t, off in ((bm, 3.9 * MM, 0.35 * MM, 0.05 * MM), (bmp, 3.15 * MM, 0.45 * MM, 0.12 * MM)):
            geom = bmesh.ops.create_cone(b_, cap_ends=True, segments=24, radius1=r, radius2=r, depth=t)
            M = Matrix.Translation((ex, s * (hw + off), ez)) @ Matrix.Rotation(math.radians(90), 4, 'X')
            bmesh.ops.transform(b_, matrix=M, verts=geom['verts'])
    new_obj('Bow_EyeRing', bm, [M_gold], root)
    new_obj('Bow_Eye', bmp, [M_pearl], root)

    # 金属箍（马尾库前下方的 U 形箍）
    bm = bmesh.new()
    xs0, xs1 = FROG_X0 + 40.2 * MM, FROG_X0 + 44.2 * MM
    zt, zb = -15.6 * MM, FROG_BOT - 0.35 * MM
    hw = frog_halfwidth(FROG_BOT) + 0.35 * MM
    pts = [(-hw, zt), (-hw, zb + 1.5 * MM), (-hw + 0.6 * MM, zb + 0.4 * MM), (-hw + 1.6 * MM, zb), (hw - 1.6 * MM, zb), (hw - 0.6 * MM, zb + 0.4 * MM), (hw, zb + 1.5 * MM), (hw, zt)]
    A = [bm.verts.new((xs0, y, z)) for (y, z) in pts]
    B = [bm.verts.new((xs1, y, z)) for (y, z) in pts]
    for i in range(len(pts) - 1):
        bm.faces.new((A[i], A[i + 1], B[i + 1], B[i]))
    ferrule = new_obj('Bow_Ferrule', bm, [M_silver], root)
    sol = ferrule.modifiers.new('solid', 'SOLIDIFY'); sol.thickness = 0.5 * MM; sol.offset = 1.0

    # 马尾（从马尾库里一直到弓头）
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    hx0, hx1 = FROG_X0 + 36 * MM, HEAD_X - 4 * MM
    hw0, hw1, th = 5.5 * MM, 5.0 * MM, 0.6 * MM
    N = 40
    rows = []
    for i in range(N + 1):
        t = i / N; x = hx0 + (hx1 - hx0) * t; hw = hw0 + (hw1 - hw0) * t
        rows.append([bm.verts.new((x, y, HAIR_Z + z)) for (y, z) in ((-hw, th), (hw, th), (hw, -th), (-hw, -th))])
    for i in range(N):
        for k in range(4):
            f = bm.faces.new((rows[i][k], rows[i + 1][k], rows[i + 1][(k + 1) % 4], rows[i][(k + 1) % 4]))
            for loop, (ii, kk) in zip(f.loops, ((i, k), (i + 1, k), (i + 1, (k + 1) % 4), (i, (k + 1) % 4))):
                loop[uv].uv = ((rows[ii][kk].co.y + hw0) / (2 * hw0), (rows[ii][kk].co.x - hx0) / 0.05)
    hair = new_obj('Bow_Hair', bm, [M_hair], root)
    for p in hair.data.polygons:
        p.use_smooth = False

    # 弓头（简化的斧头形 + 象牙色面板）
    prof = [(-12.0, 2.6), (-2.0, 2.9), (4.0, 1.4), (6.0, -3.0), (4.6, -12.5), (1.6, -21.0), (-6.0, -21.0), (-4.0, -12.0), (-7.5, -5.0), (-12.0, -2.4)]
    bm = bmesh.new()
    L = [bm.verts.new((HEAD_X + px * MM, 3.0 * MM, stick_z(STICK_END) + pz * MM)) for px, pz in prof]
    R = [bm.verts.new((HEAD_X + px * MM, -3.0 * MM, stick_z(STICK_END) + pz * MM)) for px, pz in prof]
    bm.faces.new(L); bm.faces.new(list(reversed(R)))
    for i in range(len(prof)):
        j = (i + 1) % len(prof)
        bm.faces.new((L[i], L[j], R[j], R[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    head = new_obj('Bow_Head', bm, [M_stick], root)
    for p in head.data.polygons:
        p.use_smooth = False
    bev = head.modifiers.new('bevel', 'BEVEL'); bev.width = 0.8 * MM; bev.segments = 2; bev.limit_method = 'ANGLE'
    bm = bmesh.new()
    plate = [(4.0, 1.4), (6.0, -3.0), (4.6, -12.5), (1.6, -21.0), (2.6, -21.0), (5.6, -12.5), (7.0, -3.0), (5.0, 1.6)]
    L = [bm.verts.new((HEAD_X + px * MM, 3.1 * MM, pz * MM)) for px, pz in plate]
    R = [bm.verts.new((HEAD_X + px * MM, -3.1 * MM, pz * MM)) for px, pz in plate]
    bm.faces.new(L); bm.faces.new(list(reversed(R)))
    for i in range(len(plate)):
        j = (i + 1) % len(plate)
        bm.faces.new((L[i], L[j], R[j], R[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    plate = new_obj('Bow_HeadPlate', bm, [M_pearl], root)
    for p in plate.data.polygons:
        p.use_smooth = False

    return root


if __name__ == '__main__':
    import sys
    argv = sys.argv[sys.argv.index('--') + 1:]
    bpy.ops.wm.read_homefile(use_empty=True)
    build(argv[0])
    bpy.ops.wm.save_as_mainfile(filepath=argv[1])
    print('saved', argv[1])
