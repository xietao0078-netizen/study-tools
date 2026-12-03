"""把场景整理成给人打开、调姿势用的 Blender 工程：贴图转成 JPEG 打包进 .blend（单文件，挪到哪都能打开）。

用法：Blender -b --python bow-hold/blender/pack_project.py -- <场景 .blend> <输出 .blend> <临时目录>
"""
import bpy, sys, os, subprocess

argv = sys.argv[sys.argv.index('--') + 1:]
src, out, tmp = argv[0], argv[1], argv[2]
os.makedirs(tmp, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=src)

# 大贴图转 JPEG（系统 Python + Pillow），再改指向并打包
big = [im for im in bpy.data.images if im.source == 'FILE' and max(im.size) >= 1024]
jobs = []
for im in big:
    path = bpy.path.abspath(im.filepath)
    dst = os.path.join(tmp, os.path.splitext(os.path.basename(path))[0].replace('.TGA', '') + '.jpg')
    jobs.append((path, dst))
script = ("import sys,json\nfrom PIL import Image\n"
          "for a,b in json.loads(sys.argv[1]):\n    Image.open(a).convert('RGB').save(b, quality=90)\n")
import json
subprocess.run(['python3', '-P', '-c', script, json.dumps(jobs)], check=True)
for im, (_, dst) in zip(big, jobs):
    cs = im.colorspace_settings.name
    im.filepath = dst
    im.reload()
    im.colorspace_settings.name = cs
bpy.ops.file.pack_all()
# 贴图已经打包进文件；把记录的原始路径换成相对路径，免得把本机目录（含用户名）带进公开仓库
for im in bpy.data.images:
    if im.packed_file:
        name = os.path.basename(im.filepath) or (im.name + '.png')
        im.filepath = im.filepath_raw = '//textures/' + name

# 打开时：视图里显示材质、选中骨架方便调姿势；默认显示标准握法
scn = bpy.context.scene
arm = bpy.data.objects['HandRig']
arm.animation_data.action = bpy.data.actions['std']
scn.frame_set(1)
scn.camera = bpy.data.objects.get('Cam_1_正面') or scn.camera
bpy.ops.wm.save_as_mainfile(filepath=out, compress=False)
print('saved', out, os.path.getsize(out), 'bytes')
# 注意：.blend 文件头会记下保存时的完整路径。放进公开仓库前要用 scrub_blend.py 去掉，再压缩。
