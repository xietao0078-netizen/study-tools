"""摆姿势用的工具：numpy 版骨骼蒙皮（和 Blender 的骨骼修改器一致）、琴弓的距离场、简单优化器。

所有长度单位：米。角度：度。
手指骨骼的局部轴（本模型实测）：Y 沿手指，X 指向手背，Z 指向拇指一侧。
  绕 Z 正转 = 往掌心弯（屈）；绕 X 正转 = 往拇指一侧偏。
"""
import math
import numpy as np
import bpy
from mathutils import Matrix, Euler, Quaternion, Vector

import build_bow as BB

MM = 0.001
FINGER_BONES = {
    'thumb': ['thumb_01', 'thumb_02', 'thumb_03'],
    'index': ['index_01', 'index_02', 'index_03'],
    'middle': ['middle_01', 'middle_02', 'middle_03'],
    'ring': ['ring_01', 'ring_02', 'ring_03'],
    'pinky': ['pinky_01', 'pinky_02', 'pinky_03'],
}


# ---------------------------------------------------------------- 琴弓距离场
def _poly_sdf(px, pz, poly):
    """点到二维多边形（x,z）的有符号距离，里面为负。"""
    poly = np.asarray(poly)
    n = len(poly)
    d = np.full(px.shape, np.inf)
    inside = np.zeros(px.shape, bool)
    for i in range(n):
        ax, az = poly[i]; bx, bz = poly[(i + 1) % n]
        ex, ez = bx - ax, bz - az
        wx, wz = px - ax, pz - az
        t = np.clip((wx * ex + wz * ez) / (ex * ex + ez * ez), 0, 1)
        dx, dz = wx - ex * t, wz - ez * t
        d = np.minimum(d, np.sqrt(dx * dx + dz * dz))
        c = ((az > pz) != (bz > pz)) & (px < (bx - ax) * (pz - az) / (bz - az + 1e-12) + ax)
        inside ^= c
    return np.where(inside, -d, d)


FROG_POLY = None


def frog_poly():
    global FROG_POLY
    if FROG_POLY is None:
        prof = [(0, -2.5), (0, -26.0), (44.0, -26.0), (47.2, -25.6), (47.6, -16.5), (46.6, -14.6),
                (44.2, -12.6), (43.0, -10.2), (43.6, -7.6), (45.6, -5.4), (48.6, -3.8), (52.0, -2.6)]
        k = BB.FROG_LEN / (52 * MM)
        FROG_POLY = [(BB.FROG_X0 + px * k * MM, pz * MM) for px, pz in prof]
    return FROG_POLY


def stick_radius(x):
    r = np.where(x < 0, 4.4 * MM, 4.3 * MM)
    r = np.where((x >= BB.LEATHER[0]) & (x < BB.LEATHER[1]), 5.0 * MM, r)
    r = np.where((x >= BB.WINDING[0]) & (x < BB.WINDING[1]), 4.85 * MM, r)
    far = x >= 0.25
    r = np.where(far, (4.3 - 1.6 * np.clip((x - 0.25) / (BB.STICK_END - 0.25), 0, 1)) * MM, r)
    return r


def stick_center_z(x):
    x0, x1 = BB.CAMBER_START, BB.STICK_END
    t = np.clip((x - x0) / (x1 - x0), 0, 1)
    return np.where((x > x0) & (x < x1), -BB.CAMBER * np.sin(np.pi * t), 0.0)


def bow_sdf(P, parts=('stick', 'frog', 'hair')):
    """P: (N,3) 弓坐标（米）。返回 (N,) 有符号距离（米）和最近的部件名。"""
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    out = []
    if 'stick' in parts:
        zc = stick_center_z(x)
        rad = np.sqrt(y * y + (z - zc) ** 2) - stick_radius(x)
        cap = np.maximum(-0.018 - x, x - BB.STICK_END)
        out.append(np.where(cap > 0, np.sqrt(np.maximum(rad, 0) ** 2 + cap ** 2), np.maximum(rad, cap)))
    if 'frog' in parts:
        d2 = _poly_sdf(x, z, frog_poly())
        dy = np.abs(y) - BB.frog_halfwidth_np(z)
        outside = np.sqrt(np.maximum(d2, 0) ** 2 + np.maximum(dy, 0) ** 2)
        out.append(outside + np.minimum(np.maximum(d2, dy), 0))
    if 'hair' in parts:
        hx0, hx1 = BB.FROG_X0 + 36 * MM, BB.HEAD_X - 4 * MM
        q = np.stack([np.abs(x - (hx0 + hx1) / 2) - (hx1 - hx0) / 2, np.abs(y) - 5.5 * MM, np.abs(z - BB.HAIR_Z) - 0.6 * MM], 1)
        out.append(np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0))
    return np.min(np.stack(out, 1), 1)


# ---------------------------------------------------------------- 骨骼与蒙皮
class Rig:
    def __init__(self, arm, mesh):
        self.arm, self.mesh = arm, mesh
        self.names = [b.name for b in arm.data.bones]
        self.idx = {n: i for i, n in enumerate(self.names)}
        self.parent = [self.idx[b.parent.name] if b.parent else -1 for b in arm.data.bones]
        self.rest = np.array([np.array(b.matrix_local) for b in arm.data.bones])
        self.rest_inv = np.linalg.inv(self.rest)
        self.length = np.array([b.length for b in arm.data.bones])
        # 顶点与权重（只保留骨骼的顶点组，归一化）
        self.V = np.array([v.co[:] for v in mesh.data.vertices])
        gname = {g.index: g.name for g in mesh.vertex_groups}
        nV, nB = len(self.V), len(self.names)
        Wt = np.zeros((nV, nB))
        for v in mesh.data.vertices:
            for g in v.groups:
                n = gname.get(g.group)
                if n in self.idx:
                    Wt[v.index, self.idx[n]] += g.weight
        s = Wt.sum(1, keepdims=True); s[s == 0] = 1
        self.W = Wt / s
        self.dom = self.W.argmax(1)
        # 每个顶点在其主骨骼局部坐标里的位置（用来挑「掌侧」「指尖」等区域）
        Vh = np.c_[self.V, np.ones(nV)]
        self.local = np.einsum('vij,vj->vi', self.rest_inv[self.dom], Vh)[:, :3]
        # 在拓扑顺序里排好（父在前）
        self.order = []
        seen = set()
        while len(self.order) < nB:
            for i in range(nB):
                if i not in seen and (self.parent[i] == -1 or self.parent[i] in seen):
                    self.order.append(i); seen.add(i)

    def fk(self, basis):
        """basis: dict 骨骼名 → 4x4 局部变换（Blender 的 matrix_basis）。返回每根骨骼的姿势矩阵（骨架空间）。"""
        M = np.zeros_like(self.rest)
        for i in self.order:
            B = basis.get(self.names[i])
            B = np.eye(4) if B is None else B
            p = self.parent[i]
            if p < 0:
                M[i] = self.rest[i] @ B
            else:
                M[i] = M[p] @ (self.rest_inv[p] @ self.rest[i]) @ B
        return M

    def skin(self, M, verts=None):
        S = M @ self.rest_inv                      # (B,4,4)
        idx = np.arange(len(self.V)) if verts is None else verts
        W = self.W[idx]
        Vh = np.c_[self.V[idx], np.ones(len(idx))]
        Sv = np.einsum('vb,bij->vij', W, S)
        return np.einsum('vij,vj->vi', Sv, Vh)[:, :3]

    def verts_of(self, bones, min_w=0.25):
        ids = [self.idx[b] for b in bones]
        return np.where(self.W[:, ids].sum(1) >= min_w)[0]

    def region(self, bone, x_max=None, x_min=None, y_min=None, y_max=None, z_min=None, z_max=None):
        """某根骨骼为主的顶点里，按局部坐标筛选（X 手背+，Y 沿骨，Z 拇指侧+）。y 用骨长的比例。"""
        i = self.idx[bone]; L = self.length[i]
        m = self.dom == i
        lx, ly, lz = self.local[:, 0], self.local[:, 1] / L, self.local[:, 2]
        if x_max is not None: m &= lx <= x_max
        if x_min is not None: m &= lx >= x_min
        if y_min is not None: m &= ly >= y_min
        if y_max is not None: m &= ly <= y_max
        if z_min is not None: m &= lz >= z_min
        if z_max is not None: m &= lz <= z_max
        return np.where(m)[0]


def euler_basis(rx=0.0, ry=0.0, rz=0.0, order='ZXY', loc=(0, 0, 0)):
    m = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), order).to_matrix().to_4x4()
    m.translation = Vector(loc)
    return np.array(m)


def world_to_basis(rig, M_pose, name, M_world_target):
    """已知父骨骼姿势矩阵 M_pose（数组），求让该骨骼达到目标世界矩阵所需的 matrix_basis。"""
    i = rig.idx[name]; p = rig.parent[i]
    if p < 0:
        return rig.rest_inv[i] @ M_world_target
    return np.linalg.inv(M_pose[p] @ rig.rest_inv[p] @ rig.rest[i]) @ M_world_target


def frame(origin, y_axis, x_hint):
    """由原点、骨骼 Y 轴方向、X 轴大致方向，构造 4x4 世界矩阵。"""
    y = np.asarray(y_axis, float); y /= np.linalg.norm(y)
    x = np.asarray(x_hint, float); x = x - y * (x @ y); x /= np.linalg.norm(x)
    z = np.cross(x, y)
    M = np.eye(4); M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = x, y, z, origin
    return M


# ---------------------------------------------------------------- 优化
def nelder_mead(f, x0, step, iters=400, tol=1e-6, lo=None, hi=None):
    x0 = np.asarray(x0, float); n = len(x0)
    clip = (lambda v: np.clip(v, lo, hi)) if lo is not None else (lambda v: v)
    pts = [clip(x0)] + [clip(x0 + np.eye(n)[i] * step[i]) for i in range(n)]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        o = np.argsort(vals); pts = [pts[i] for i in o]; vals = [vals[i] for i in o]
        if abs(vals[-1] - vals[0]) < tol:
            break
        c = np.mean(pts[:-1], 0)
        xr = clip(c + (c - pts[-1])); fr = f(xr)
        if fr < vals[0]:
            xe = clip(c + 2 * (c - pts[-1])); fe = f(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = clip(c + 0.5 * (pts[-1] - c)); fc = f(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0]] + [clip(pts[0] + 0.5 * (p - pts[0])) for p in pts[1:]]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
    i = int(np.argmin(vals))
    return pts[i], vals[i]


def softmin(d, k=0.0008):
    return -k * np.log(np.sum(np.exp(-(d - d.min()) / k))) + d.min()


# ---------------------------------------------------------------- 写回 Blender
def apply_basis(arm, basis):
    for pb in arm.pose.bones:
        B = basis.get(pb.name)
        pb.matrix_basis = Matrix(B.tolist()) if B is not None else Matrix.Identity(4)
    bpy.context.view_layer.update()


def key_pose(arm, basis, action_name):
    """把一个姿势存成独立的动作（一帧），导出 glTF 时变成一段动画。
    注意：写之前先摘掉骨架上当前的动作，否则场景一更新姿势就被旧动作覆盖回去。"""
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = None
    for t in ad.nla_tracks:
        t.mute = True
    apply_basis(arm, basis)
    act = bpy.data.actions.get(action_name) or bpy.data.actions.new(action_name)
    act.use_fake_user = True
    ad.action = act
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        q = pb.matrix_basis.to_quaternion()
        pb.rotation_quaternion = q
        pb.location = pb.matrix_basis.to_translation()
        pb.scale = (1, 1, 1)
        for path in ('location', 'rotation_quaternion', 'scale'):
            pb.keyframe_insert(path, frame=1, group=pb.name)
    return act
