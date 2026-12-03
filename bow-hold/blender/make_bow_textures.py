"""生成琴弓用的几张小贴图（蛇皮皮套、金色缠丝、马尾库侧面、马尾）。

用法（需要 Pillow 和 numpy）：
  python3 bow-hold/blender/make_bow_textures.py bow-hold/textures
"""
import sys, os, math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
rng = np.random.default_rng(7)


def save(im, name):
    p = os.path.join(out, name)
    im.save(p, quality=90) if name.endswith('.jpg') else im.save(p)
    print('wrote', p, im.size)


# 1) 蛇皮皮套：错位排列的菱形鳞片，红棕色，鳞片边缘深色（可平铺）
N = 256
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
cols, rows = 8, 10                       # 鳞片个数（横向沿圆周、纵向沿弓杆）
cw, ch = N / cols, N / rows
best = np.full((N, N), 1e9, np.float32); second = np.full((N, N), 1e9, np.float32)
cell_id = np.zeros((N, N), np.int32)
centers = []
for r in range(rows):
    for c in range(cols):
        cx = (c + 0.5 * (r % 2)) * cw + rng.uniform(-1.5, 1.5)
        cy = r * ch + rng.uniform(-1.5, 1.5)
        centers.append((cx, cy))
for i, (cx, cy) in enumerate(centers):
    for ox in (-N, 0, N):
        for oy in (-N, 0, N):
            dx = (xx - (cx + ox)) / cw; dy = (yy - (cy + oy)) / ch
            d = np.abs(dx) + np.abs(dy) * 1.15          # 菱形距离
            m = d < best
            second = np.where(m, best, np.minimum(second, d))
            best = np.where(m, d, best); cell_id = np.where(m, i, cell_id)
edge = np.clip((second - best) * 6.0, 0, 1)            # 0=边缘 1=鳞片中心
shade = 0.75 + 0.25 * np.clip(1 - best, 0, 1)
tone = rng.uniform(0.85, 1.12, len(centers)).astype(np.float32)[cell_id]
base = np.array([0.50, 0.17, 0.10], np.float32)        # 红棕
dark = np.array([0.16, 0.05, 0.03], np.float32)
img = (dark[None, None, :] * (1 - edge[..., None]) + base[None, None, :] * edge[..., None] * (shade * tone)[..., None])
img = np.clip(img + rng.normal(0, 0.012, img.shape), 0, 1)
save(Image.fromarray((img * 255).astype(np.uint8)), 'leather.jpg')

# 2) 金色缠丝：沿弓杆方向的一圈圈细丝，间隔有深色线（可平铺，u 沿弓杆）
W, H = 64, 8
stripe = np.zeros((H, W, 3), np.float32)
for x in range(W):
    ph = (x % 4) / 4.0
    v = 0.78 + 0.22 * math.sin(ph * math.pi)           # 每根丝的圆弧高光
    if x % 32 in (0, 1):
        v *= 0.35                                       # 深色装饰线
    stripe[:, x] = np.array([1.0, 0.80, 0.42]) * v
save(Image.fromarray((stripe * 255).astype(np.uint8)), 'winding.png')

# 3) 马尾库侧面：乌木黑 + 金色百合花饰（u 沿弓杆 0..48mm，v 沿高度 -26..-2.5mm）
FW, FH = 512, 256
fr = np.full((FH, FW, 3), 0.055, np.float32)
grain = rng.normal(0, 1, (FH // 8, FW)).astype(np.float32)
grain = np.array(Image.fromarray(((grain - grain.min()) / (np.ptp(grain)) * 255).astype(np.uint8)).resize((FW, FH), Image.BILINEAR), np.float32) / 255
fr *= (0.85 + 0.3 * grain[..., None])
im = Image.fromarray((np.clip(fr, 0, 1) * 255).astype(np.uint8))
d = ImageDraw.Draw(im)
def mm(x_mm, z_mm):  # 马尾库局部坐标 → 像素（马尾库长 48mm）
    return (x_mm / 48.0 * FW, (1 - (z_mm + 26.0) / 23.5) * FH)
gold = (205, 160, 70)
cx, cz = 13.9, -14.5                                     # 花饰中心（照片量得）
# 中间花瓣
d.polygon([mm(cx, cz + 6.5), mm(cx + 1.4, cz + 2.0), mm(cx + 0.9, cz - 1.0), mm(cx - 0.9, cz - 1.0), mm(cx - 1.4, cz + 2.0)], fill=gold)
# 两侧花瓣
for s in (-1, 1):
    d.polygon([mm(cx + s * 0.8, cz + 0.5), mm(cx + s * 3.6, cz + 4.2), mm(cx + s * 4.6, cz + 2.0), mm(cx + s * 3.2, cz - 0.2), mm(cx + s * 1.2, cz - 1.2)], fill=gold)
# 横带和底座
d.rectangle([mm(cx - 3.2, cz - 1.0), mm(cx + 3.2, cz - 2.1)], fill=gold)
d.polygon([mm(cx - 1.0, cz - 2.1), mm(cx + 1.0, cz - 2.1), mm(cx + 2.2, cz - 5.0), mm(cx - 2.2, cz - 5.0)], fill=gold)
im = im.filter(ImageFilter.GaussianBlur(0.6))
save(im.convert('RGB'), 'frog_side.jpg')

# 4) 马尾：沿长度方向的细丝明暗（可平铺，v 沿长度）
HW, HH = 64, 4
hair = np.ones((HH, HW, 3), np.float32) * np.array([0.92, 0.87, 0.76])
hair *= (0.88 + 0.12 * rng.random((1, HW, 1))).astype(np.float32)
save(Image.fromarray((np.clip(hair, 0, 1) * 255).astype(np.uint8)), 'hair.png')
