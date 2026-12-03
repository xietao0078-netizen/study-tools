"""按四张照片的机位渲染某个姿势，并和照片左右拼成对照图。

用法：
  Blender -b --python bow-hold/blender/render_compare.py -- <场景 .blend> <姿势名> <照片目录> <输出目录> [samples]
照片目录里是 1-正面.jpg 2-弓尾正对.jpg 3-仰视拇指侧.jpg 4-演奏者视角.jpg。
输出：每个机位一张「照片 | 渲染」对照图，外加一张四合一总图。照片不会写进仓库。
"""
import bpy, sys, os, subprocess

argv = sys.argv[sys.argv.index('--') + 1:]
blend, pose, photo_dir, out_dir = argv[:4]
samples = int(argv[4]) if len(argv) > 4 else 48
os.makedirs(out_dir, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=blend)
scn = bpy.context.scene
arm = bpy.data.objects['HandRig']
arm.animation_data.action = bpy.data.actions[pose]
scn.frame_set(1)
scn.cycles.samples = samples
VIEWS = [('Cam_1_正面', '1-正面.jpg'), ('Cam_2_弓尾正对', '2-弓尾正对.jpg'),
         ('Cam_3_仰视拇指侧', '3-仰视拇指侧.jpg'), ('Cam_4_演奏者视角', '4-演奏者视角.jpg')]
# 手部放大图的裁剪框（照片像素）
ZOOM = {'Cam_1_正面': (80, 280, 760, 700), 'Cam_2_弓尾正对': (250, 250, 960, 720),
        'Cam_3_仰视拇指侧': (250, 250, 900, 700), 'Cam_4_演奏者视角': (250, 250, 960, 750)}
renders = []
for cam, photo in VIEWS:
    scn.camera = bpy.data.objects[cam]
    p = os.path.join(out_dir, f'render_{pose}_{cam}.png')
    scn.render.filepath = p
    bpy.ops.render.render(write_still=True)
    renders.append((p, os.path.join(photo_dir, photo), cam, ZOOM[cam]))

# 拼图交给系统 Python + Pillow（Blender 自带的 Python 没有 Pillow）
script = r'''
import sys, os, json
from PIL import Image, ImageDraw, ImageFont
items = json.loads(sys.argv[1]); out_dir = sys.argv[2]; pose = sys.argv[3]
font = ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc', 30)
pairs = []
zooms = []
for rp, pp, cam, box in items:
    r = Image.open(rp).convert('RGB'); ph = Image.open(pp).convert('RGB').resize(r.size)
    W, H = r.size
    s = Image.new('RGB', (W * 2 + 20, H + 60), (255, 255, 255))
    s.paste(ph, (0, 60)); s.paste(r, (W + 20, 60))
    d = ImageDraw.Draw(s)
    d.text((10, 12), '照片 ' + os.path.basename(pp), fill=(0, 0, 0), font=font)
    d.text((W + 30, 12), '渲染 ' + cam + '（' + pose + '）', fill=(0, 0, 0), font=font)
    p = os.path.join(out_dir, f'对照_{pose}_{cam}.jpg'); s.save(p, quality=88); pairs.append(s)
    print('wrote', p)
    a = ph.crop(box); b = r.crop(box)
    z = Image.new('RGB', (a.width * 2 + 10, a.height), (255, 255, 255)); z.paste(a, (0, 0)); z.paste(b, (a.width + 10, 0))
    z = z.resize((1400, int(z.height * 1400 / z.width)), Image.LANCZOS); zooms.append(z)
    p = os.path.join(out_dir, f'对照放大_{pose}_{cam}.jpg'); z.save(p, quality=90); print('wrote', p)
Ht = sum(z.height for z in zooms) + 10 * len(zooms)
zs = Image.new('RGB', (1400, Ht), (255, 255, 255)); y = 0
for z in zooms:
    zs.paste(z, (0, y)); y += z.height + 10
p = os.path.join(out_dir, f'对照放大总图_{pose}.jpg'); zs.save(p, quality=88); print('wrote', p)
w = pairs[0].width // 2; h = pairs[0].height // 2
sheet = Image.new('RGB', (w * 2 + 10, h * 2 + 10), (255, 255, 255))
for k, s in enumerate(pairs):
    sheet.paste(s.resize((w, h)), ((k % 2) * (w + 10), (k // 2) * (h + 10)))
p = os.path.join(out_dir, f'对照总图_{pose}.jpg'); sheet.save(p, quality=88); print('wrote', p)
'''
import json
subprocess.run(['python3', '-P', '-c', script, json.dumps(renders), out_dir, pose], check=True)
