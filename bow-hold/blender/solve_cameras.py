"""由照片上量出的琴弓关键点，反推四张照片的相机位置（手机主摄，焦距约 960 像素 / 960×1280 竖拍）。

关键点的弓上坐标（毫米，弓坐标系：X 指向弓尖，Z 朝上，-Y 是手指垂下的一侧，原点在螺丝前端面中心）
和照片上的像素坐标是人工量的。结果写到 cameras.json，给 build_scene.py 用。
用法：python3 bow-hold/blender/solve_cameras.py bow-hold/blender/cameras.json
"""
import json, sys, math
import numpy as np

F = 960.0; CX, CY = 480.0, 640.0

# (弓坐标 mm, 像素)
LANDMARKS = {
    'front': [  # 1-正面
        ((-18, 0, 0), (102, 537)),      # 螺丝尾端中心
        ((0, 0, 0), (172, 533)),        # 螺丝前端（金箍）中心
        ((15, -6.5, -26), (238, 624)),  # 马尾库后下角（朝镜头一侧）
        ((50.6, -5.6, -13.5), (373, 558)),  # 贝壳眼中心
        ((139, 0, 0), (720, 489)),      # 缠丝前端金环中心
        ((15, -4.5, -4.0), (230, 547)), # 马尾库后上角
    ],
    'axial': [  # 2-弓尾正对
        ((-18, 0, 0), (640, 577)),
        ((139, 0, 0), (640, 577)),      # 正对弓轴：远处的点和螺丝重合
        ((15, 0, -26), (603, 657)),     # 马尾库后端底边中点
    ],
    'under': [  # 3-仰视拇指侧
        ((-18, 0, 0), (568, 318)),      # 螺丝尾端珍珠片
        ((63, 0, -22), (630, 528)),     # 金属箍
        ((712, 0, -8), (738, 805)),     # 弓头
        ((139, 0, 0), (655, 560)),      # 缠丝前端（大约）
    ],
    'player': [  # 4-演奏者视角（镜头其实在弓的下方、弓尖一侧往回看）
        ((139, 0, 0), (448, 393)),      # 缠丝前端金环
        ((99, 0, 0), (436, 470)),       # 皮套/缠丝交界
        ((66, 0, 0), (425, 530)),       # 皮套起点
        ((61, 0, -19), (420, 586)),     # 马尾出金属箍处
    ],
}
INIT = {  # 相机初始位置（mm）与看向的点
    'front': ((60, -260, 40), (60, 0, -5)),
    'axial': ((-260, 20, 10), (60, 0, -5)),
    'under': ((-120, 10, -200), (60, 0, -5)),
    'player': ((-250, 0, -50), (100, 0, 0)),
}


def look_R(C, T, up=(0, 0, 1)):
    f = np.array(T, float) - np.array(C, float); f /= np.linalg.norm(f)
    r = np.cross(f, up); r /= np.linalg.norm(r); u = np.cross(r, f)
    # 相机坐标：x=右, y=上, z=-前（Blender 约定）
    return np.stack([r, u, -f], axis=1)


def rodrigues(w):
    th = np.linalg.norm(w)
    if th < 1e-12:
        return np.eye(3)
    k = w / th; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K


def project(params, R0, P):
    w, C = params[:3], params[3:6]
    R = R0 @ rodrigues(w)
    pc = (P - C) @ R            # 世界 → 相机
    z = -pc[:, 2]
    return np.stack([CX + F * pc[:, 0] / z, CY - F * pc[:, 1] / z], axis=1)


def solve(name):
    P = np.array([l[0] for l in LANDMARKS[name]], float)
    U = np.array([l[1] for l in LANDMARKS[name]], float)
    C0, T0 = INIT[name]
    R0 = look_R(C0, T0)
    best = None
    rng = np.random.default_rng(1)
    for trial in range(40):
        x = np.zeros(6); x[3:] = np.array(C0, float) + (rng.normal(0, 60, 3) if trial else 0)
        x[:3] = rng.normal(0, 0.3, 3) if trial else 0
        lam = 1e-2
        for it in range(300):
            r = (project(x, R0, P) - U).ravel()
            J = np.zeros((r.size, 6)); eps = 1e-5
            for k in range(6):
                d = np.zeros(6); d[k] = eps * (1 if k < 3 else 100)
                J[:, k] = ((project(x + d, R0, P) - U).ravel() - r) / d[k]
            A = J.T @ J; g = J.T @ r
            step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), -g)
            r2 = (project(x + step, R0, P) - U).ravel()
            if r2 @ r2 < r @ r:
                x += step; lam *= 0.5
                if np.linalg.norm(step) < 1e-7: break
            else:
                lam *= 4
        R = R0 @ rodrigues(x[:3])
        fwd = -R[:, 2]
        if (x[3:] - np.array([60, 0, 0])) @ fwd > 0:   # 相机要朝着弓看
            continue
        err = np.sqrt(np.mean(np.sum((project(x, R0, P) - U) ** 2, axis=1)))
        if best is None or err < best[0]:
            best = (err, x.copy(), R)
    err, x, R = best
    return {'location_mm': x[3:].tolist(), 'R_cam_to_world': R.tolist(), 'rms_px': float(err),
            'focal_px': F, 'width': 960, 'height': 1280}


# 目测修正：照片 4 远处的点量不准，只用了近处 4 个点，相机绕弓轴的滚转差一些；
# 对照渲染后绕弓轴（X）转 -20°，让深色弓杆像照片一样露在马尾左边。
ADJUST_ROLL_X_DEG = {'player': -20.0}


def roll_about_x(cam, deg):
    a = math.radians(deg)
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    cam['location_mm'] = (Rx @ np.array(cam['location_mm'])).tolist()
    cam['R_cam_to_world'] = (Rx @ np.array(cam['R_cam_to_world'])).tolist()
    cam['adjust_roll_x_deg'] = deg
    return cam


if __name__ == '__main__':
    out = {k: solve(k) for k in LANDMARKS}
    for k, deg in ADJUST_ROLL_X_DEG.items():
        roll_about_x(out[k], deg)
    for k, v in out.items():
        R = np.array(v['R_cam_to_world'])
        print(k, 'rms %.1f px' % v['rms_px'], 'cam at', np.round(v['location_mm'], 1), 'looking', np.round(-R[:, 2], 2), 'up', np.round(R[:, 1], 2))
    json.dump(out, open(sys.argv[1], 'w'), indent=1)
