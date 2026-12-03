"""把场景导出成网页用的 glb：右手（骨骼 + std/tip/wrist 三段单帧动画）、琴弓、袖口。

用法：Blender -b --python bow-hold/blender/export_web.py -- <场景 .blend> <输出 .glb> [额外细分级数，默认 0]
之后再用 gltf-transform 压缩（见 bow-hold/README.md）。
"""
import bpy, sys, os, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pose_tools as PT  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:]
blend, out = argv[0], argv[1]
subdiv = int(argv[2]) if len(argv) > 2 else 0   # 网格在 build_scene 里已经细分过
bpy.ops.wm.open_mainfile(filepath=blend)
scn = bpy.context.scene
arm = bpy.data.objects['HandRig']; me = bpy.data.objects['Hand']

# 0) 五指接触点（网页上的编号圆点、受力箭头从这里出发）：绑定姿势下各接触部位顶点的中心，
#    沿表面法线往外推 1.5mm；写进骨架的自定义属性，导出成 glTF extras。坐标换成 glTF（Y 朝上）。
ANCHOR_REGIONS = {
    'thumb': ('thumb_03', dict(x_max=-2 * PT.MM, y_min=0.5)),
    'index': ('index_02', dict(x_max=-3 * PT.MM, y_min=0.35)),
    'middle': ('middle_02', dict(x_max=-3 * PT.MM, y_max=0.45)),
    'ring': ('ring_03', dict(x_max=-2 * PT.MM, y_min=0.45)),
    'pinky': ('pinky_03', dict(y_min=0.8)),
}
rig = PT.Rig(arm, me)
normals = np.array([v.normal[:] for v in me.data.vertices])
anchors = {}
for f, (bone, kw) in ANCHOR_REGIONS.items():
    ids = rig.region(bone, **kw)
    c = rig.V[ids].mean(0); n = normals[ids].mean(0); n /= np.linalg.norm(n)
    p = c + n * 1.5 * PT.MM
    anchors[f] = {'bone': bone, 'rest': [round(float(p[0]), 5), round(float(p[2]), 5), round(float(-p[1]), 5)]}
arm['bowhold_anchors'] = json.dumps(anchors)
print('anchors', anchors)

# 1) 手的网格细分一级（在绑定姿势下应用，顶点权重会跟着插值），轮廓更圆润
if subdiv > 0:
    ad = arm.animation_data
    keep_action = ad.action
    ad.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    bpy.context.view_layer.objects.active = me
    for o in bpy.context.selected_objects:
        o.select_set(False)
    me.select_set(True)
    mod = me.modifiers.new('subdiv', 'SUBSURF')
    mod.levels = subdiv; mod.render_levels = subdiv
    mod.uv_smooth = 'PRESERVE_CORNERS'
    # 细分要排在骨骼修改器前面
    while me.modifiers.find('subdiv') > 0:
        bpy.ops.object.modifier_move_up(modifier='subdiv')
    bpy.ops.object.modifier_apply(modifier='subdiv')
    ad.action = keep_action

# 2) 环境光遮蔽贴图：glTF 导出器认「glTF Material Output」节点组的 Occlusion 输入
mat = me.data.materials[0]
nt = mat.node_tree
ao = next((n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.label.startswith('AO')), None)
if ao is not None:
    grp = bpy.data.node_groups.get('glTF Material Output')
    if grp is None:
        grp = bpy.data.node_groups.new('glTF Material Output', 'ShaderNodeTree')
        grp.interface.new_socket('Occlusion', in_out='INPUT', socket_type='NodeSocketFloat')
    gn = nt.nodes.new('ShaderNodeGroup'); gn.node_tree = grp
    sep = nt.nodes.new('ShaderNodeSeparateColor')
    nt.links.new(ao.outputs['Color'], sep.inputs['Color'])
    nt.links.new(sep.outputs[0], gn.inputs['Occlusion'])

# 3) 只导出手、骨架、琴弓、袖子
for o in bpy.context.view_layer.objects:
    o.select_set(False)
export_objs = [arm, me] + [o for o in bpy.data.objects if o.name.startswith('Bow') or o.name in ('Cuff', 'Sleeve')]
for o in export_objs:
    o.hide_set(False); o.select_set(True)
bpy.context.view_layer.objects.active = arm

kw = dict(filepath=out, export_format='GLB', use_selection=True, export_apply=True,
          export_yup=True, export_texcoords=True, export_normals=True, export_tangents=False,
          export_materials='EXPORT', export_image_format='WEBP', export_image_quality=88,
          export_skins=True, export_all_influences=False, export_def_bones=True,
          export_animations=True, export_animation_mode='ACTIONS', export_force_sampling=False,
          export_frame_range=False, export_anim_single_armature=True, export_reset_pose_bones=True,
          export_cameras=False, export_lights=False, export_extras=True)
props = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
kw = {k: v for k, v in kw.items() if k in props or k == 'filepath'}
missing = [k for k in ('export_image_format', 'export_animation_mode', 'export_def_bones') if k not in props]
print('exporter options not available:', missing)
bpy.ops.export_scene.gltf(**kw)
print('exported', out, os.path.getsize(out), 'bytes')
