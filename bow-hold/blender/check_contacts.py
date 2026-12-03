"""检查某个姿势里手指和琴弓的接触：用 Blender 实际变形后的网格计算。

对每根手指报告：
  最深穿入（负数 = 穿进弓里多少毫米；-0.5mm 以内可以看作皮肤被压扁一点）
  指定部位离弓的最近距离（≈0 表示贴住，正数表示悬空）
另外检查相邻手指之间有没有三角形互相穿插。

用法：Blender -b --python bow-hold/blender/check_contacts.py -- <场景 .blend> <姿势名> [结果 json]
"""
import bpy, sys, os, json
import numpy as np
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pose_tools as PT, poses  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:]
blend, pose = argv[0], argv[1]
out_json = argv[2] if len(argv) > 2 and argv[2] != '-' else None
subdiv = int(argv[3]) if len(argv) > 3 else 0     # 网页版导出时细分了一级，检查时也可以细分一级
bpy.ops.wm.open_mainfile(filepath=blend)
arm = bpy.data.objects['HandRig']; me = bpy.data.objects['Hand']
if subdiv:
    # 和导出网页版完全一样：绑定姿势下把细分应用进网格（顶点权重跟着插值），再摆姿势
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    for o in bpy.context.selected_objects:
        o.select_set(False)
    me.select_set(True); bpy.context.view_layer.objects.active = me
    mod = me.modifiers.new('subdiv', 'SUBSURF'); mod.levels = subdiv; mod.uv_smooth = 'PRESERVE_CORNERS'
    while me.modifiers.find('subdiv') > 0:
        bpy.ops.object.modifier_move_up(modifier='subdiv')
    bpy.ops.object.modifier_apply(modifier='subdiv')
arm.animation_data.action = bpy.data.actions[pose]
bpy.context.scene.frame_set(1)
dg = bpy.context.evaluated_depsgraph_get()
ev = me.evaluated_get(dg)
m = ev.to_mesh()
rig = PT.Rig(arm, me)
V = np.array([me.matrix_world @ v.co for v in m.vertices])
sd = PT.bow_sdf(V)
spec = poses.POSES[pose]
report = {'pose': pose, 'fingers': {}}
print(f'== 姿势 {pose}：手指与琴弓的接触（毫米）')
for f, bones in PT.FINGER_BONES.items():
    ids = rig.verts_of(bones, min_w=0.3)
    r = {'deepest_mm': round(float(sd[ids].min() * 1000), 2)}
    for b, kw in spec['fingers'][f].get('touch', []):
        reg = rig.region(b, **kw)
        r[f'gap_{b}_mm'] = round(float(sd[reg].min() * 1000), 2)
    report['fingers'][f] = r
    print(f'  {f:6s}', '  '.join(f'{k}={v:+.2f}' for k, v in r.items()))
# 手掌、前臂也不能穿弓
for part in (['hand', 'wrist'], ['forearm_01', 'forearm_02']):
    ids = rig.verts_of(part, min_w=0.5)
    print(f'  {"+".join(part):10s} deepest={sd[ids].min() * 1000:+.2f}')
    report['fingers']['+'.join(part)] = {'deepest_mm': round(float(sd[ids].min() * 1000), 2)}

# 手指之间互相穿插：按主骨骼把三角形分到各手指，两两求交（细分模式下跳过）
if subdiv:
    if out_json:
        json.dump(report, open(out_json, 'w'), indent=1, ensure_ascii=False)
    raise SystemExit
polys = [list(p.vertices) for p in m.polygons]
dom = rig.dom
owner = {}
for f, bones in PT.FINGER_BONES.items():
    for b in bones:
        owner[rig.idx[b]] = f
groups = {f: [] for f in PT.FINGER_BONES}
for pi, p in enumerate(polys):
    fs = {owner.get(int(dom[v])) for v in p}
    if len(fs) == 1 and None not in fs:
        groups[fs.pop()].append(p)
trees = {f: BVHTree.FromPolygons([tuple(v) for v in V], ps) for f, ps in groups.items() if ps}
pairs = [('thumb', 'index'), ('thumb', 'middle'), ('index', 'middle'), ('middle', 'ring'), ('ring', 'pinky')]
report['finger_overlaps'] = {}
for a, b in pairs:
    n = len(trees[a].overlap(trees[b])) if a in trees and b in trees else 0
    report['finger_overlaps'][f'{a}-{b}'] = n
    print(f'  手指穿插 {a}-{b}: {n} 对三角形')
ev.to_mesh_clear()
if out_json:
    json.dump(report, open(out_json, 'w'), indent=1, ensure_ascii=False)
