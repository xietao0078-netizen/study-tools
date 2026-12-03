"""三种握弓姿势的定义和求解。

依据：朋友给的 4 张老师示范照片（标准握法）+ 页面里整理好的五指落点说明。
所有坐标是「弓坐标」（米）：X 指向弓尖，Z 朝上，-Y 是手指垂下的一侧，原点在螺丝前端面。
照片 1 量得（约 3.95 像素/毫米）：小指尖距螺丝 ~22mm 立在弓杆顶面；无名指尖 ~39mm、
中指尖 ~57mm 都在马尾库侧面、比弓杆中心低约 20mm；食指在 ~94mm（皮套与缠丝交界）搭过弓杆。

求解步骤：先摆手掌（指根关节对准目标点），再逐根手指优化弯曲角度：
  指尖/指肚接近目标点 + 指定部位刚好贴住弓（距离≈0）+ 全指不穿进弓 + 不压进相邻手指。
"""
import copy
import math
import numpy as np
import pose_tools as PT
from pose_tools import MM

# ---------------------------------------------------------------- 姿势定义
STD = {
    'hand': {
        # 指根关节（掌指关节）大致位置：手背像一道拱，指根在弓杆后上方（演奏者一侧），手指伸展着从弓杆上方垂下
        'mcp': {'index': (0.094, 0.030, 0.052), 'middle': (0.071, 0.032, 0.059),
                'ring': (0.050, 0.032, 0.059), 'pinky': (0.031, 0.028, 0.053)},
        'mcp_w': 0.3,
        # 照片 2/3：前臂几乎水平地伸向演奏者一侧，手腕和弓杆差不多高
        'wrist': (0.020, 0.095, 0.015), 'wrist_w': 0.25,
        'y_axis': (0.25, -0.85, 0.40),     # 手腕 → 中指根（手背往指根方向上扬）
        'x_hint': (0.25, 0.35, 0.90),      # 手背朝向（前臂微内旋，食指侧略低）
        'elbow_dir': (-0.55, 0.80, -0.20), # 手腕 → 肘（照片 2/3/4：前臂大致水平、略低于弓杆，伸向演奏者右后方）
        'max_wrist_bend': 30,              # 手腕最多弯 30°，保持手腕小臂平顺
        # 指根到指肚目标的距离 ≈ 手指全长 × 系数（手指伸展着搭在弓上）
        'reach': {'index': 0.80, 'middle': 0.80, 'ring': 0.80, 'pinky': 0.62, 'thumb': 0.80},
        'reach_w': 1.0,
        # 指肚相对指根在「拇指侧」方向的偏移（mm）：食指略往外分开，其余基本平行
        'lateral': {'index': 6.0, 'middle': 0.0, 'ring': -2.0, 'pinky': -4.0},
        'lateral_w': 0.5,
    },
    'fingers': {
        # pad: 指肚中心目标（权重分 x/y/z）；touch: 哪一段贴弓；init: 初始角度 [屈1, 侧摆1, 屈2, 屈3]
        'index': {'pad': (0.094, -0.012, -0.004), 'pad_w': (1, 0.4, 1),
                  'touch': [('index_02', dict(x_max=-3 * MM, y_min=0.35))],
                  'init': [20, 0, 50, 20]},
        'middle': {'pad': (0.057, -0.0115, -0.021), 'pad_w': (1, 0.2, 1),
                   'touch': [('middle_02', dict(x_max=-3 * MM, y_max=0.45)), ('middle_03', dict(x_max=-2 * MM, y_min=0.45))],
                   'init': [20, 0, 55, 20]},
        'ring': {'pad': (0.039, -0.011, -0.019), 'pad_w': (1, 0.2, 1),
                 'touch': [('ring_03', dict(x_max=-2 * MM, y_min=0.45))],
                 'init': [20, 0, 55, 20]},
        'pinky': {'tip': (0.022, -0.001, 0.0088), 'tip_w': (1, 1, 0.5),
                  'touch': [('pinky_03', dict(y_min=0.8))],
                  'init': [10, 0, 75, 40]},
        # 拇指：指尖顶在弓杆靠演奏者一侧偏下，和马尾库喉口相接
        'thumb': {'pad': (0.066, 0.0065, -0.0068), 'pad_w': (1, 1, 1),
                  'touch': [('thumb_03', dict(x_max=-2 * MM, y_min=0.5))],
                  'init': [-8, -50, -10, 25, 45],  # thumb_01 (x,y,z) + thumb_02 屈 + thumb_03 屈
                  'ip_range': (30, 60), 'mcp_range': (8, 45), 'cmc_twist': (-95, -20)},
    },
}



def _shift(p, dx=0.0, dy=0.0, dz=0.0):
    return (p[0] + dx, p[1] + dy, p[2] + dz)


# ---- 错误姿势 1：弓尖滑浅 + 小指拉平（页面原文：整手向弓尾滑浅，小指退至螺丝边缘并僵直塌陷，
#      大拇指发直导致圆环变扁——失去弹性缓冲）
SLIDE = -0.014                       # 整只手往弓尾（螺丝方向）滑约 14mm
TIP = copy.deepcopy(STD)
TIP['hand']['mcp'] = {f: _shift(v, SLIDE, 0.004, -0.002) for f, v in STD['hand']['mcp'].items()}
TIP['hand']['wrist'] = _shift(STD['hand']['wrist'], SLIDE, 0.004)
TIP['hand']['reach']['pinky'] = 0.95   # 小指伸直了
TIP['fingers']['index'].update(pad=_shift(STD['fingers']['index']['pad'], SLIDE, 0, 0.004))
TIP['fingers']['middle'].update(pad=_shift(STD['fingers']['middle']['pad'], SLIDE, 0, 0.007))   # 搭得浅
TIP['fingers']['ring'].update(pad=_shift(STD['fingers']['ring']['pad'], SLIDE, 0, 0.007))
TIP['fingers']['pinky'] = {
    'tip': (0.004, -0.001, 0.0075), 'tip_w': (1, 1, 1),            # 小指尖退到螺丝边上
    'touch': [('pinky_03', dict(x_max=-1 * MM, y_min=0.3))],        # 指肚平躺在弓杆上
    'init': [10, -10, 5, 0],
    'bounds': ([-10, -35, -5, -12], [85, 15, 12, 6]),               # 中节、末节伸直（僵直塌陷）
}
TIP['fingers']['thumb'].update(pad=_shift(STD['fingers']['thumb']['pad'], SLIDE, 0.002, 0.001),
                               ip_range=(-15, 5), mcp_range=(-5, 35), cmc_twist=(-85, 0))  # 拇指末节顶直，圆环变扁
TIP['fingers']['middle']['touch'] = [('middle_03', dict(x_max=-2 * MM, y_min=0.45))]   # 搭得浅，只有指尖贴马尾库
TIP['hand']['lateral']['pinky'] = -8.0

# ---- 错误姿势 2：G 弦抬肘折腕（页面原文：右肘与前臂抬过高迫使手腕向下折弯，截断大臂重力向食指的传导）
#      手在弓上的落点不变，只是前臂陡抬、手腕向下折
WRIST = copy.deepcopy(STD)
WRIST['hand']['elbow_dir'] = (-0.40, 0.55, 0.73)
WRIST['hand']['max_wrist_bend'] = 70
WRIST['fingers_from'] = 'std'        # 手指角度和标准握法完全一样，只有前臂和手腕不同

POSES = {'std': STD, 'tip': TIP, 'wrist': WRIST}


# ---------------------------------------------------------------- 求解
def hand_world(rig, spec):
    """优化手掌位置和朝向，让四个指根关节对准目标。返回 hand 骨骼的世界矩阵。"""
    h = spec['hand']
    i_hand = rig.idx['hand']
    rel = {f: rig.rest_inv[i_hand] @ rig.rest[rig.idx[f + '_01']] for f in h['mcp']}
    R0 = PT.frame((0, 0, 0), h['y_axis'], h['x_hint'])
    # hand 骨骼原点到四个指根的平均位置，用来给出初始平移
    off = np.mean([(R0 @ rel[f])[:3, 3] for f in h['mcp']], 0)
    t0 = np.mean([np.array(v) for v in h['mcp'].values()], 0) - off

    def make(p):
        R = np.eye(4); R[:3, :3] = _rotvec(p[3:6]) @ R0[:3, :3]; R[:3, 3] = t0 + p[:3]
        return R

    fl = list(h['mcp']) + (['thumb'] if 'thumb' in h.get('reach', {}) else [])
    rel.update({'thumb': rig.rest_inv[i_hand] @ rig.rest[rig.idx['thumb_01']]})
    flen = {f: sum(rig.length[rig.idx[b]] for b in PT.FINGER_BONES[f]) for f in fl}
    pads = {f: np.array(spec['fingers'][f].get('pad', spec['fingers'][f].get('tip'))) for f in fl}

    def cost(p):
        M = make(p); e = 0.0
        if 'thumb' in flen:                     # 拇指根到拇指指肚目标的距离也要够得着
            cmc = (M @ rel['thumb'])[:3, 3]
            d = np.linalg.norm(pads['thumb'] - cmc)
            e += h.get('reach_w', 1.0) * (d - h['reach']['thumb'] * flen['thumb']) ** 2 / (3 * MM) ** 2
        for f, tgt in h['mcp'].items():
            mcp = (M @ rel[f])[:3, 3]
            e += h.get('mcp_w', 1.0) * np.sum((mcp - tgt) ** 2) / (3 * MM) ** 2
            if 'reach' in h:
                d = np.linalg.norm(pads[f] - mcp)
                e += h.get('reach_w', 1.0) * (d - h['reach'][f] * flen[f]) ** 2 / (3 * MM) ** 2
            if 'lateral' in h:
                lat = (pads[f] - mcp) @ M[:3, 2]
                e += h.get('lateral_w', 1.0) * (lat - h['lateral'][f] * MM) ** 2 / (3 * MM) ** 2
        e += h.get('wrist_w', 0) * np.sum((M[:3, 3] - h['wrist']) ** 2) / (3 * MM) ** 2
        return e

    p, v = PT.nelder_mead(cost, np.zeros(6), [5 * MM] * 3 + [0.1] * 3, iters=4000, tol=1e-12)
    p, v = PT.nelder_mead(cost, p, [2 * MM] * 3 + [0.05] * 3, iters=4000, tol=1e-12)
    M = make(p)
    for f in h['mcp']:
        mcp = (M @ rel[f])[:3, 3]
        print(f'    {f:6s} mcp={np.round(mcp / MM, 1)}  reach={np.linalg.norm(pads[f] - mcp) / MM:.1f}mm / len {flen[f] / MM:.1f}mm')
    print('    wrist', np.round(M[:3, 3] / MM, 1))
    return M, v


def _rotvec(w):
    th = np.linalg.norm(w)
    if th < 1e-12:
        return np.eye(3)
    k = w / th; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K


def arm_basis(rig, spec, H):
    """前臂从肘到手腕一条直线，末端接在手腕；返回 forearm/wrist/hand 的 matrix_basis。"""
    h = spec['hand']
    wrist_pt = H[:3, 3]
    ed = np.array(h['elbow_dir'], float); ed /= np.linalg.norm(ed)
    straight = -H[:3, 1]                       # 手腕不弯时前臂的方向
    ang = math.degrees(math.acos(np.clip(ed @ straight, -1, 1)))
    lim = h.get('max_wrist_bend', 180)
    if ang > lim:                              # 从「不弯」往目标方向转，最多 lim 度
        axis = np.cross(straight, ed); axis /= np.linalg.norm(axis)
        ed = _rotvec(axis * math.radians(lim)) @ straight
    print(f'    wrist bend {min(ang, lim):.1f} deg (wanted {ang:.1f})')
    L = rig.length[rig.idx['forearm_01']] + rig.length[rig.idx['forearm_02']]
    F1 = PT.frame(wrist_pt + ed * L, -ed, H[:3, 0])        # forearm_01 的 Y 指向手腕，X 跟手背同向
    basis = {}
    basis['forearm_01'] = PT.world_to_basis(rig, None, 'forearm_01', F1)
    M = rig.fk(basis)
    # forearm_02 末端 = 手腕骨骼起点；wrist 骨骼保持原样
    M = rig.fk(basis)
    basis['hand'] = PT.world_to_basis(rig, M, 'hand', H)
    # 手腕骨骼起点和 forearm 末端可能有一点偏差，用 forearm_01 平移补上
    M = rig.fk(basis)
    gap = H[:3, 3] - M[rig.idx['wrist']][:3, 3]
    F1[:3, 3] += gap
    basis['forearm_01'] = PT.world_to_basis(rig, None, 'forearm_01', F1)
    M = rig.fk(basis)
    basis['hand'] = PT.world_to_basis(rig, M, 'hand', H)
    return basis


class FingerSolver:
    def __init__(self, rig):
        self.rig = rig
        self.cache = {}

    def verts(self, finger):
        if finger not in self.cache:
            self.cache[finger] = self.rig.verts_of(PT.FINGER_BONES[finger], min_w=0.3)
        return self.cache[finger]

    def capsules(self, M, fingers):
        """相邻手指的胶囊体（骨段 + 半径），用来防止手指互相穿插。"""
        caps = []
        R = {'index': (8.0, 7.0, 6.0), 'middle': (8.5, 7.3, 6.2), 'ring': (8.0, 6.8, 5.8), 'pinky': (7.0, 6.0, 5.2), 'thumb': (11, 9.0, 7.5)}
        for f in fingers:
            for k, b in enumerate(PT.FINGER_BONES[f]):
                i = self.rig.idx[b]
                a = M[i][:3, 3]; t = (M[i] @ np.array([0, self.rig.length[i], 0, 1]))[:3]
                caps.append((a, t, R[f][k] * MM * 1.0))
        return caps

    def solve(self, basis, finger, fspec, neighbors=()):
        rig = self.rig
        bones = PT.FINGER_BONES[finger]
        vids = self.verts(finger)
        touch = [(rig.region(b, **kw)) for b, kw in fspec.get('touch', [])]
        if 'pad' in fspec:
            pad_ids = rig.region(bones[2], x_max=-2 * MM, y_min=0.55)
            tgt, tw = np.array(fspec['pad']), np.array(fspec['pad_w'])
        else:
            pad_ids = rig.region(bones[2], y_min=0.85)
            tgt, tw = np.array(fspec['tip']), np.array(fspec['tip_w'])
        M_other = rig.fk(basis)
        caps = self.capsules(M_other, neighbors)
        init = np.array(fspec['init'], float)
        thumb = finger == 'thumb'

        def make(p):
            b = dict(basis)
            if thumb:
                b[bones[0]] = PT.euler_basis(rx=p[0], ry=p[1], rz=p[2])
                b[bones[1]] = PT.euler_basis(rz=p[3])
                b[bones[2]] = PT.euler_basis(rz=p[4])
            else:
                b[bones[0]] = PT.euler_basis(rx=p[1], rz=p[0])
                b[bones[1]] = PT.euler_basis(rz=p[2])
                b[bones[2]] = PT.euler_basis(rz=p[3])
            return b

        def cost(p, detail=False):
            b = make(p)
            M = rig.fk(b)
            V = rig.skin(M, vids)
            Vmap = dict(zip(vids.tolist(), range(len(vids))))
            sd = PT.bow_sdf(V)
            # 允许皮肤被压进 0.7mm 以内；贴弓部位的目标是微压 0.35mm（网页版细分一级后表面会内缩一点，正好贴合）
            e_pen = np.sum(np.maximum(0, -sd - 0.7 * MM) ** 2) / (0.3 * MM) ** 2
            P = np.mean(rig.skin(M, pad_ids), 0)
            e_tgt = np.sum(tw * (P - tgt) ** 2) / (3 * MM) ** 2
            e_touch = 0.0
            for ids in touch:
                d = PT.bow_sdf(rig.skin(M, ids))
                e_touch += (min(d.min(), 0.02) + 0.35 * MM) ** 2 / (0.6 * MM) ** 2
            e_col = 0.0
            for a, t, r in caps:
                ab = t - a; w = np.clip(((V - a) @ ab) / (ab @ ab), 0, 1)
                dist = np.linalg.norm(V - (a + np.outer(w, ab)), axis=1)
                e_col += np.sum(np.maximum(0, r - dist) ** 2) / (0.5 * MM) ** 2
            e_reg = np.sum(((p - init) / 40.0) ** 2) * 0.5
            # 手指关节联动：放松的手指，指尖关节（DIP）弯曲约为中间关节（PIP）的 2/3，
            # 不会出现中间关节几乎不弯、指尖关节单独折下去的样子（伸直僵硬的错误姿势除外）
            e_couple = 0.0 if (thumb or 'bounds' in fspec) else (max(0.0, p[3] - 0.9 * p[2] - 8.0) / 7.0) ** 2
            tot = e_pen + e_tgt + e_touch + e_col + e_reg + e_couple
            if detail:
                return dict(total=tot, pen=e_pen, tgt=e_tgt, touch=e_touch, col=e_col, reg=e_reg, couple=e_couple,
                            min_sd_mm=sd.min() / MM, pad_err_mm=np.linalg.norm(P - tgt) / MM)
            return tot

        if thumb:
            lo = np.array([-60, -85, -60, -10, -15]); hi = np.array([60, 85, 60, 60, 80])
            if 'ip_range' in fspec:            # 拇指末节（IP 关节）弯曲范围：标准握法必须向外弯，不能反弓
                lo[4], hi[4] = fspec['ip_range']
            if 'mcp_range' in fspec:
                lo[3], hi[3] = fspec['mcp_range']
            if 'cmc_twist' in fspec:           # 拇指掌骨绕自身轴的扭转范围（避免解到另一种别扭的扭法）
                lo[1], hi[1] = fspec['cmc_twist']
            step = [10, 10, 10, 10, 10]
        else:
            lo = np.array([-10, -25, 0, -5]); hi = np.array([95, 25, 110, 80])
            if 'bounds' in fspec:
                lo, hi = np.array(fspec['bounds'][0], float), np.array(fspec['bounds'][1], float)
            step = [10, 5, 10, 10]
        # 多组起点（手指从弓杆上方慢慢弯下来的几种情况），取最好的，避免卡在弓杆另一侧
        if thumb:
            starts = [init, init + np.array([0, -30, 0, 0, 0]), init + np.array([0, 30, 0, 0, 0]),
                      init + np.array([20, 0, 0, 0, 0]), init + np.array([-20, 0, 0, 0, 0])]
        else:
            starts = [init, np.array([5, 0, 25, 10]), np.array([15, 0, 45, 15]), np.array([30, 0, 70, 25]),
                      np.array([10, 0, 60, 40]), np.array([40, 0, 40, 10])]
        starts = [np.clip(np.asarray(x0, float), lo, hi) for x0 in starts]
        best = None
        for x0 in starts:
            p, v = PT.nelder_mead(cost, np.clip(x0, lo, hi), step, iters=1500, tol=1e-9, lo=lo, hi=hi)
            if best is None or v < best[1]:
                best = (p, v)
        for s in range(2):
            x0 = best[0] + np.random.default_rng(s).normal(0, 5, len(init))
            p, v = PT.nelder_mead(cost, np.clip(x0, lo, hi), step, iters=1500, tol=1e-9, lo=lo, hi=hi)
            if v < best[1]:
                best = (p, v)
        p = best[0]
        return make(p), p, cost(p, detail=True)


SOLVED = {}   # 已经解好的姿势（名字 → (hand 世界矩阵, basis)），供 fingers_from 复用


def solve_pose(rig, spec, log=print, name=None):
    if spec.get('fingers_from') in SOLVED:
        H, src = SOLVED[spec['fingers_from']]
        basis = dict(src)
        basis.update(arm_basis(rig, spec, H))       # 只换前臂、手腕；手指沿用
        log(f"  fingers copied from {spec['fingers_from']}")
        return basis, {'fingers_from': spec['fingers_from']}
    H, err = hand_world(rig, spec)
    log(f'  hand fit cost {err:.2f}')
    basis = arm_basis(rig, spec, H)
    fs = FingerSolver(rig)
    order = ['pinky', 'ring', 'middle', 'index', 'thumb']
    done = []
    angles = {}
    for f in order:
        fspec = spec['fingers'][f]
        nb = [n for n in done if n != f]
        basis, p, info = fs.solve(basis, f, fspec, neighbors=nb)
        angles[f] = np.round(p, 1).tolist()
        log(f'  {f:6s} angles {angles[f]}  ' + '  '.join(f'{k}={v:.2f}' for k, v in info.items()))
        done.append(f)
    if name:
        SOLVED[name] = (H, basis)
    return basis, angles
