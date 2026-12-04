"""mechanism.py 的单元测试。

运行：
    python -m unittest -v test_mechanism
"""

import math
import random
import unittest

from mechanism import (
    Planimeter,
    PlanimeterConfig,
    dist,
    point_in_polygon,
    polygon_area,
)


def make_plan(pole=(0.0, 0.0), R=500.0, L=450.0, w=100.0, tracer=(300.0, 0.0)):
    cfg = PlanimeterConfig(pole, R, L, w)
    return Planimeter(cfg, tracer=tracer)


def trace_circle(plan: Planimeter, center, radius, n=3600, ccw=True):
    """让描迹针沿圆走一圈，返回结算结果。"""
    sign = 1.0 if ccw else -1.0
    plan.begin(
        (
            center[0] + radius,
            center[1],
        )
    )
    for i in range(1, n + 1):
        t = sign * 2.0 * math.pi * i / n
        plan.set_tracer(
            (center[0] + radius * math.cos(t), center[1] + radius * math.sin(t))
        )
    return plan.finalize()


class GeometryTest(unittest.TestCase):
    def test_elbow_satisfies_both_arm_lengths(self):
        plan = make_plan()
        random.seed(7)
        for _ in range(200):
            # 在可达圆环内随机取点
            ang = random.uniform(-math.pi, math.pi)
            r = random.uniform(plan.cfg.min_reach + 1, plan.cfg.reach - 1)
            t = (r * math.cos(ang), r * math.sin(ang))
            plan.set_tracer(t, record=False)
            self.assertAlmostEqual(dist(plan.cfg.pole, plan.elbow), 500.0, places=6)
            self.assertAlmostEqual(dist(t, plan.elbow), 450.0, places=6)

    def test_clamp_to_annulus(self):
        plan = make_plan()
        # 远超外圈
        plan.set_tracer((3000.0, 0.0), record=False)
        self.assertAlmostEqual(dist(plan.cfg.pole, plan.tracer), 950.0, places=6)
        # 落入内圈空腔
        plan.set_tracer((10.0, 0.0), record=False)
        self.assertAlmostEqual(dist(plan.cfg.pole, plan.tracer), 50.0, places=6)

    def test_polygon_area_and_inside(self):
        square = [(0, 0), (10, 0), (10, 10), (0, 10)]
        self.assertAlmostEqual(abs(polygon_area(square)), 100.0)
        self.assertTrue(point_in_polygon((5, 5), square))
        self.assertFalse(point_in_polygon((15, 5), square))


class AreaTest(unittest.TestCase):
    def test_pole_outside_circle(self):
        plan = make_plan()
        res = trace_circle(plan, center=(300.0, 0.0), radius=200.0)
        self.assertFalse(res.pole_inside)
        self.assertEqual(res.winding, 0)
        self.assertAlmostEqual(res.wheel_area, res.polygon_area, delta=2.0)

    def test_pole_outside_circle_clockwise(self):
        plan = make_plan()
        res = trace_circle(plan, center=(300.0, 0.0), radius=200.0, ccw=False)
        self.assertAlmostEqual(res.wheel_area, res.polygon_area, delta=2.0)

    def test_pole_inside_uses_neutral_circle(self):
        plan = make_plan()
        res = trace_circle(plan, center=(0.0, 0.0), radius=200.0)
        self.assertTrue(res.pole_inside)
        self.assertEqual(abs(res.winding), 1)
        self.assertAlmostEqual(res.wheel_area, res.polygon_area, delta=2.0)
        # 修正项应等于 winding·π·r²
        expected = res.winding * math.pi * plan.cfg.zero_radius ** 2
        self.assertAlmostEqual(res.correction, expected)

    def test_pole_inside_circle_clockwise(self):
        plan = make_plan()
        res = trace_circle(plan, center=(0.0, 0.0), radius=200.0, ccw=False)
        self.assertAlmostEqual(res.wheel_area, res.polygon_area, delta=2.0)

    def test_wheel_position_does_not_matter_when_pole_outside(self):
        results = []
        for w in (30.0, 100.0, 225.0, 400.0):
            plan = make_plan(w=w)
            results.append(trace_circle(plan, center=(300.0, 0.0), radius=200.0))
        base = results[0].polygon_area
        for r in results:
            self.assertAlmostEqual(r.wheel_area, base, delta=3.0)

    def test_wheel_offset_half_tracer_arm_gives_zero_radius_equal_to_pole_arm(self):
        plan = make_plan(R=500.0, L=450.0, w=225.0)
        self.assertAlmostEqual(plan.cfg.zero_radius, 500.0)

    def test_trace_polygon(self):
        plan = make_plan()
        verts = [(200, 100), (500, 100), (500, 300), (200, 300)]
        plan.begin(verts[0])
        # 沿每条边细分，模拟鼠标拖动
        for a, b in zip(verts, verts[1:] + verts[:1]):
            for i in range(1, 101):
                t = i / 100.0
                plan.set_tracer((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        res = plan.finalize()
        self.assertAlmostEqual(abs(res.polygon_area), 300.0 * 200.0, delta=1.0)
        self.assertAlmostEqual(res.wheel_area, res.polygon_area, delta=2.0)

    def test_neutral_circle_has_zero_wheel_roll(self):
        # w = L/2 时零圆半径 r = R；沿半径 R 的圆走一圈，测轮净读数应为 0
        plan = make_plan(R=500.0, L=450.0, w=225.0)
        res = trace_circle(plan, center=(0.0, 0.0), radius=500.0)
        self.assertTrue(res.pole_inside)
        self.assertAlmostEqual(res.wheel_roll, 0.0, delta=1e-6)
        self.assertAlmostEqual(res.wheel_area, res.polygon_area, delta=2.0)

    def test_wheel_displacement_decomposition(self):
        plan = make_plan()
        trace_circle(plan, center=(300.0, 0.0), radius=200.0)
        O = plan.roll_points[0]
        R = plan.roll_points[-1]
        S = plan.slide_points[-1]
        W = plan.wheel_points[-1]
        # 滚动分量路径 + 滑移分量路径 = 测轮实际位移（平行四边形）
        self.assertAlmostEqual(R[0] + S[0] - O[0], W[0], delta=1e-6)
        self.assertAlmostEqual(R[1] + S[1] - O[1], W[1], delta=1e-6)
        # 滚动路径长度是“总滚动距离”，净读数可能因测轮短暂反转而更小
        roll_len = sum(
            dist(a, b) for a, b in zip(plan.roll_points, plan.roll_points[1:])
        )
        self.assertGreaterEqual(roll_len, abs(plan.wheel_roll) - 1e-6)
        self.assertGreater(abs(plan.slide_total), 10.0)

    def test_short_path_still_closes(self):
        plan = make_plan()
        plan.begin((200, 0))
        for i in range(1, 50):
            plan.set_tracer((200 + i * 4, i * 2))
        res = plan.finalize()
        self.assertEqual(len(res.points) > 3, True)
        self.assertAlmostEqual(res.wheel_area, res.polygon_area, delta=5.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
