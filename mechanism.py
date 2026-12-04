"""极式测面仪（polar planimeter）的运动学与测轮积分。

这个模块不依赖任何界面，方便单独测试。坐标使用屏幕坐标（x 向右、y 向下），
所有面积、角度都按同一套坐标计算，因此符号可能和直觉相反，但几何面积与
测轮推算面积一定同号，可以直接比较。

机构的两个约束：
    |E - P| = R     极臂
    |T - E| = L     描迹臂
其中 P 是极点，E 是肘关节，T 是描迹针。给定 T，E 是两圆交点，取与上一帧
连续的那一个解。

测轮安装在描迹臂上，距肘关节 w；轮轴平行于描迹臂，因此只记录运动在
“垂直于描迹臂”方向上的分量：
    ds = dW · n,   n = perp(unit(T - E))
闭合回路积分满足：
    A = L·s + winding·π·r²
其中 r² = R² + L² - 2·L·w 是零圆半径的平方，winding 是描迹针绕极点的
圈数（极点在图形外时为 0）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Optional

Vec = tuple[float, float]


def dist(a: Vec, b: Vec) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1])


def _add(a: Vec, b: Vec) -> Vec:
    return (a[0] + b[0], a[1] + b[1])


def _mul(a: Vec, k: float) -> Vec:
    return (a[0] * k, a[1] * k)


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _cross(a: Vec, b: Vec) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _unit(a: Vec) -> Vec:
    n = math.hypot(a[0], a[1])
    if n < 1e-12:
        return (1.0, 0.0)
    return (a[0] / n, a[1] / n)


def _wrap_angle(a: float) -> float:
    """把角度折到 (-π, π]，用于逐步累计转角。"""
    while a > math.pi:
        a -= 2.0 * math.pi
    while a <= -math.pi:
        a += 2.0 * math.pi
    return a


def polygon_area(points: Iterable[Vec]) -> float:
    """多边形带符号面积（格林公式 / 鞋带公式）。"""
    pts = list(points)
    if len(pts) < 3:
        return 0.0
    s = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        s += x1 * y2 - x2 * y1
    return 0.5 * s


def point_in_polygon(p: Vec, points: Iterable[Vec]) -> bool:
    """射线法判断点是否在多边形内部。"""
    pts = list(points)
    if len(pts) < 3:
        return False
    x, y = p
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                inside = not inside
        j = i
    return inside


@dataclass
class PlanimeterConfig:
    pole: Vec
    pole_arm: float          # R：极臂长度
    tracer_arm: float        # L：描迹臂长度
    wheel_offset: float      # w：测轮到肘关节的距离

    @classmethod
    def with_wheel_ratio(
        cls, pole: Vec, pole_arm: float, tracer_arm: float, ratio: float = 0.5
    ) -> "PlanimeterConfig":
        return cls(pole, pole_arm, tracer_arm, ratio * tracer_arm)

    @property
    def reach(self) -> float:
        """描迹针离极点的最大距离。"""
        return self.pole_arm + self.tracer_arm

    @property
    def min_reach(self) -> float:
        """描迹针离极点的最小距离（内圈空腔半径）。"""
        return abs(self.pole_arm - self.tracer_arm)

    @property
    def zero_radius(self) -> float:
        """零圆（中性圆）半径；当 w = L/2 时恰好等于 R。"""
        r2 = (
            self.pole_arm ** 2
            + self.tracer_arm ** 2
            - 2.0 * self.tracer_arm * self.wheel_offset
        )
        return math.sqrt(max(0.0, r2))


@dataclass
class MeasurementResult:
    polygon_area: float       # 几何面积（带符号）
    swept_area: float         # 实时累计的扇形积分（带符号）
    wheel_area: float         # 仪器换算面积（含零圆修正，带符号）
    raw_wheel_area: float     # 未加修正的 L·s
    wheel_roll: float         # 测轮滚过弧长（带符号）
    wheel_turns: float        # 测轮转数
    winding: int              # 描迹针绕极点圈数
    pole_inside: bool         # 极点是否在闭合图形内
    zero_radius: float
    correction: float         # winding·π·r²
    path_length: float
    points: list[Vec]

    @property
    def relative_error(self) -> float:
        if abs(self.polygon_area) < 1e-9:
            return 0.0
        return (self.wheel_area - self.polygon_area) / self.polygon_area


class Planimeter:
    """一台可交互的极式测面仪。

    典型用法：
        plan = Planimeter(cfg)
        plan.begin(mouse_pos)          # 按下鼠标，开始记录
        plan.set_tracer(mouse_pos)     # 拖动时不断喂入鼠标位置
        result = plan.finalize()       # 松开鼠标，自动闭合后结算
    """

    def __init__(self, config: PlanimeterConfig, tracer: Optional[Vec] = None):
        self.cfg = config
        if tracer is None:
            mid = 0.5 * (config.min_reach + config.reach)
            tracer = (config.pole[0] + mid, config.pole[1])
        self._branch = 1.0
        self.tracer, self._clamped = self._clamp(tracer)
        self.elbow = self._solve_elbow(self.tracer, None)
        self.points: list[Vec] = [self.tracer]
        self.recording = False
        self.closed = False
        self.result: Optional[MeasurementResult] = None
        self._reset_metrics()

    # ---- 几何 -------------------------------------------------------

    def _clamp(self, target: Vec) -> tuple[Vec, bool]:
        """把目标点限制在可达圆环内，返回 (点, 是否被截断)。"""
        pole = self.cfg.pole
        d = dist(pole, target)
        if d < 1e-9:
            direction = (1.0, 0.0)
            d = 1e-9
        else:
            direction = ((target[0] - pole[0]) / d, (target[1] - pole[1]) / d)
        if d > self.cfg.reach:
            return (_add(pole, _mul(direction, self.cfg.reach)), True)
        if d < self.cfg.min_reach:
            return (_add(pole, _mul(direction, self.cfg.min_reach)), True)
        return target, False

    def _solve_elbow(self, tracer: Vec, prev: Optional[Vec]) -> Vec:
        """由极点、描迹针求两圆交点的肘关节，并用连续性选择分支。"""
        pole = self.cfg.pole
        R, L = self.cfg.pole_arm, self.cfg.tracer_arm
        d = dist(pole, tracer)
        if d < 1e-9:
            d = 1e-9
        a = (R * R - L * L + d * d) / (2.0 * d)
        h2 = R * R - a * a
        h = math.sqrt(max(0.0, h2))
        ux = (tracer[0] - pole[0]) / d
        uy = (tracer[1] - pole[1]) / d
        bx, by = pole[0] + a * ux, pole[1] + a * uy
        # 垂直方向
        px, py = -uy, ux
        cand_pos = (bx + self._branch * h * px, by + self._branch * h * py)
        cand_neg = (bx - self._branch * h * px, by - self._branch * h * py)
        if prev is None or h < 1e-6:
            return cand_pos
        if dist(cand_neg, prev) + 1e-9 < dist(cand_pos, prev):
            self._branch = -self._branch
            return cand_neg
        return cand_pos

    def set_pole(self, pole: Vec) -> None:
        """移动极点（仅在未记录时使用）。"""
        self.cfg.pole = pole
        self.elbow = self._solve_elbow(self.tracer, self.elbow)

    # ---- 状态与度量 -------------------------------------------------

    def _reset_metrics(self) -> None:
        self.wheel_roll = 0.0
        self.path_length = 0.0
        self.swept_area = 0.0
        self.tracer_turn = 0.0
        self.pole_turn = 0.0
        self.arm_turn = 0.0

        # 测轮位移分解：实际轨迹、滚动分量路径、沿杆滑移分量路径
        w = self.wheel_point
        self.wheel_points: list[Vec] = [w]
        self.roll_points: list[Vec] = [w]
        self.slide_points: list[Vec] = [w]
        self.slide_total = 0.0
        self.wheel_path_length = 0.0
        self.last_wheel_move: Vec = (0.0, 0.0)
        self.last_u: Vec = (1.0, 0.0)
        self.last_n: Vec = (0.0, 1.0)
        self.last_ds = 0.0
        self.last_dl = 0.0

    def reset(self, tracer: Optional[Vec] = None) -> None:
        if tracer is not None:
            self.tracer, self._clamped = self._clamp(tracer)
        self.elbow = self._solve_elbow(self.tracer, self.elbow)
        self.points = [self.tracer]
        self.recording = False
        self.closed = False
        self.result = None
        self._reset_metrics()

    def begin(self, tracer: Vec) -> None:
        """开始记录，并把起点设在当前描迹针位置。"""
        self.preview(tracer)
        self.points = [self.tracer]
        self.result = None
        self.closed = False
        self._reset_metrics()
        self.recording = True

    def preview(self, target: Vec) -> None:
        """只移动机构、不记录（鼠标悬停时用）。"""
        self._advance(target, record=False)

    def set_tracer(self, target: Vec, record: bool = True) -> None:
        """喂入鼠标位置；record=True 时累计测轮、面积等。"""
        self._advance(target, record=record and self.recording)

    def _advance(self, target: Vec, record: bool) -> None:
        new_tracer, clamped = self._clamp(target)
        old_tracer = self.tracer
        old_elbow = self.elbow
        if dist(new_tracer, old_tracer) < 1e-9:
            self.tracer = new_tracer
            self._clamped = clamped
            return
        new_elbow = self._solve_elbow(new_tracer, old_elbow)
        if record:
            self._accumulate(old_tracer, old_elbow, new_tracer, new_elbow)
            self.points.append(new_tracer)
        self.tracer = new_tracer
        self.elbow = new_elbow
        self._clamped = clamped

    def _accumulate(
        self, t0: Vec, e0: Vec, t1: Vec, e1: Vec
    ) -> None:
        L = self.cfg.tracer_arm
        w = self.cfg.wheel_offset
        p = self.cfg.pole

        u0 = _mul(_sub(t0, e0), 1.0 / L)
        u1 = _mul(_sub(t1, e1), 1.0 / L)

        # 测轮中心位置
        w0 = _add(e0, _mul(u0, w))
        w1 = _add(e1, _mul(u1, w))
        n0 = (-u0[1], u0[0])
        n1 = (-u1[1], u1[0])
        du = _add(u0, u1)
        u = _unit(du) if math.hypot(*du) > 1e-9 else u0
        dn = _add(n0, n1)
        n = _unit(dn) if math.hypot(*dn) > 1e-9 else n0

        # 把测轮位移分解成：沿杆滑移分量 + 垂直杆滚动分量
        dw = _sub(w1, w0)
        dl = _dot(dw, u)
        ds = _dot(dw, n)
        self.wheel_roll += ds
        self.slide_total += dl
        self.last_wheel_move = dw
        self.last_u = u
        self.last_n = n
        self.last_ds = ds
        self.last_dl = dl

        # 三条用于显示的历史路径
        self.wheel_points.append(w1)
        self.roll_points.append(_add(self.roll_points[-1], _mul(n, ds)))
        self.slide_points.append(_add(self.slide_points[-1], _mul(u, dl)))
        self.wheel_path_length += dist(w0, w1)

        # 描迹针相对极点的扇形积分
        self.swept_area += 0.5 * _cross(_sub(t0, p), _sub(t1, p))
        self.path_length += dist(t0, t1)

        # 累计转角（逐步解包）
        self.tracer_turn += _wrap_angle(
            math.atan2(t1[1] - p[1], t1[0] - p[0])
            - math.atan2(t0[1] - p[1], t0[0] - p[0])
        )
        self.pole_turn += _wrap_angle(
            math.atan2(e1[1] - p[1], e1[0] - p[0])
            - math.atan2(e0[1] - p[1], e0[0] - p[0])
        )
        self.arm_turn += _wrap_angle(
            math.atan2(t1[1] - e1[1], t1[0] - e1[0])
            - math.atan2(t0[1] - e0[1], t0[0] - e0[0])
        )

    def finalize(self, close_steps: int = 240) -> Optional[MeasurementResult]:
        """结束记录，自动补一段回到起点的直线，并结算面积。"""
        if not self.recording:
            return self.result
        self.recording = False
        start = self.points[0]
        last = self.tracer
        # 用细小的折线补全闭合段，使测轮积分与几何面积在同一路径上比较
        d = dist(last, start)
        steps = max(2, min(close_steps, int(d / 2.0) + 2))
        for i in range(1, steps + 1):
            a = i / steps
            p = (
                last[0] + (start[0] - last[0]) * a,
                last[1] + (start[1] - last[1]) * a,
            )
            self._advance(p, record=True)

        # 确保首尾严格一致（浮点误差）
        if self.points:
            self.points[-1] = self.points[0]

        self.closed = True
        winding = int(round(self.tracer_turn / (2.0 * math.pi)))
        zero_r = self.cfg.zero_radius
        correction = winding * math.pi * zero_r * zero_r
        raw = self.cfg.tracer_arm * self.wheel_roll
        wheel_area = raw + correction
        self.result = MeasurementResult(
            polygon_area=polygon_area(self.points),
            swept_area=self.swept_area,
            wheel_area=wheel_area,
            raw_wheel_area=raw,
            wheel_roll=self.wheel_roll,
            wheel_turns=self.wheel_roll / (2.0 * math.pi * self.wheel_radius),
            winding=winding,
            pole_inside=point_in_polygon(self.cfg.pole, self.points),
            zero_radius=zero_r,
            correction=correction,
            path_length=self.path_length,
            points=list(self.points),
        )
        return self.result

    # ---- 显示用的派生量 ---------------------------------------------

    @property
    def clamped(self) -> bool:
        """当前描迹针是否被可达范围截断。"""
        return self._clamped

    @property
    def wheel_radius(self) -> float:
        """测轮的“物理”半径（屏幕像素），只用于把弧长换算成圈数。"""
        return 16.0

    @property
    def wheel_point(self) -> Vec:
        u = _unit(_sub(self.tracer, self.elbow))
        return _add(self.elbow, _mul(u, self.cfg.wheel_offset))

    @property
    def pole_angle(self) -> float:
        return math.atan2(
            self.elbow[1] - self.cfg.pole[1],
            self.elbow[0] - self.cfg.pole[0],
        )

    @property
    def arm_angle(self) -> float:
        return math.atan2(
            self.tracer[1] - self.elbow[1],
            self.tracer[0] - self.elbow[0],
        )

    @property
    def elbow_angle(self) -> float:
        a = _sub(self.cfg.pole, self.elbow)      # 肘 -> 极点
        b = _sub(self.tracer, self.elbow)        # 肘 -> 描迹针
        c = _dot(_unit(a), _unit(b))
        return math.acos(max(-1.0, min(1.0, c)))
