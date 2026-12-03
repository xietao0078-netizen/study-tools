"""搭整个场景：琴弓 + 右手 + 袖口，求解三种姿势存成动作，按照片设好四个相机。

用法（在仓库根目录）：
  Blender -b --python bow-hold/blender/build_scene.py -- <手模型素材目录> <输出 .blend> [姿势名...]
手模型素材目录里要有 Hands.fbx 和四张皮肤贴图（见 hand_rig.py 开头的来源说明）。
"""
import bpy, sys, os, json, math
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_bow, hand_rig, pose_tools as PT, poses  # noqa: E402

CAMERA_NAMES = {'front': 'Cam_1_正面', 'axial': 'Cam_2_弓尾正对', 'under': 'Cam_3_仰视拇指侧', 'player': 'Cam_4_演奏者视角'}


def setup_cameras(path):
    cams = json.load(open(path))
    out = {}
    for key, c in cams.items():
        cd = bpy.data.cameras.new(CAMERA_NAMES[key])
        cd.sensor_fit = 'HORIZONTAL'; cd.sensor_width = 36.0
        cd.lens = 36.0 * c['focal_px'] / c['width']
        cd.clip_start = 0.005; cd.clip_end = 5.0
        ob = bpy.data.objects.new(CAMERA_NAMES[key], cd)
        bpy.context.scene.collection.objects.link(ob)
        R = Matrix(c['R_cam_to_world'])
        M = R.to_4x4(); M.translation = Vector(c['location_mm']) * 0.001
        ob.matrix_world = M
        out[key] = ob
    return out


def setup_lights():
    scn = bpy.context.scene
    w = bpy.data.worlds.new('Studio'); scn.world = w
    bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value = (0.55, 0.55, 0.56, 1); bg.inputs[1].default_value = 0.35
    tgt = Vector((0.06, 0.02, 0.0))

    def area(name, off, energy, size):
        L = bpy.data.objects.new(name, bpy.data.lights.new(name, 'AREA'))
        scn.collection.objects.link(L)
        L.data.energy = energy; L.data.size = size
        L.location = tgt + Vector(off)
        L.rotation_euler = (tgt - L.location).to_track_quat('-Z', 'Y').to_euler()
    area('Key', (0.25, -0.30, 0.55), 30, 0.5)
    area('Fill', (-0.45, 0.25, 0.20), 9, 0.8)
    area('Under', (0.10, -0.20, -0.45), 6, 0.8)
    area('Rim', (0.10, 0.55, 0.30), 12, 0.4)


def render_settings():
    scn = bpy.context.scene
    try:
        scn.render.engine = 'CYCLES'
    except TypeError as e:
        print(e)
    scn.cycles.samples = 48
    scn.cycles.use_denoising = True
    try:
        scn.cycles.device = 'GPU'
    except Exception:
        pass
    scn.render.resolution_x, scn.render.resolution_y = 960, 1280
    scn.view_settings.view_transform = 'AgX'
    scn.render.film_transparent = False


def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    src, out = argv[0], argv[1]
    pose_names = argv[2:] or list(poses.POSES)
    bpy.ops.wm.read_homefile(use_empty=True)
    tex = os.path.join(HERE, '..', 'textures')
    build_bow.build(os.path.abspath(tex))
    arm, me = hand_rig.import_hand(src)
    work = os.path.join(os.path.dirname(os.path.abspath(out)), 'hand_textures')
    color = hand_rig.toned_color(src, work)
    me.data.materials.clear(); me.data.materials.append(hand_rig.skin_material(src, color))
    hand_rig.add_sleeves(arm, me)
    # FBX 自带的几段射击游戏动画用不上，删掉（否则会被一起导出）
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    rig = PT.Rig(arm, me)
    results = {}
    for name in pose_names:
        print('solving pose', name)
        basis, angles = poses.solve_pose(rig, poses.POSES[name], name=name)
        PT.key_pose(arm, basis, name)
        results[name] = angles
    # 打开 .blend 时显示标准握法；在「动作编辑器」里切换 std / tip / wrist 即可看另外两种
    arm.animation_data.action = bpy.data.actions[pose_names[0]]
    json.dump(results, open(os.path.splitext(out)[0] + '_angles.json', 'w'), indent=1, ensure_ascii=False)
    setup_cameras(os.path.join(HERE, 'cameras.json'))
    setup_lights()
    render_settings()
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print('saved', out)


if __name__ == '__main__':
    main()
