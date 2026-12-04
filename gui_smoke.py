"""GUI 冒烟测试：自动打开测量层，模拟鼠标沿矩形描迹并检查结算误差。

默认离屏运行（不弹窗、不截取桌面，适合命令行快速自查）；加 --live 则在真实
桌面上短暂打开全屏测量层，验证截图与全屏路径。

运行：
    python gui_smoke.py
    python gui_smoke.py --live
"""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="面积仪 GUI 冒烟测试")
    parser.add_argument(
        "--live",
        action="store_true",
        help="在真实桌面上运行（会短暂打开全屏测量层）",
    )
    args = parser.parse_args()

    if not args.live:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    sys.path.insert(0, str(ROOT))

    from PySide6.QtCore import QPointF, Qt, QTimer
    from PySide6.QtWidgets import QApplication

    import planimeter

    class FakeMouseEvent:
        def __init__(self, x: float, y: float):
            self._p = QPointF(x, y)

        def position(self) -> QPointF:
            return self._p

        def button(self):
            return Qt.LeftButton

    planimeter.enable_dpi_awareness()
    app = QApplication([])
    ctrl = planimeter.PlanimeterApp(app)
    ctrl.ready.center_on_screen()
    ctrl.ready.show()
    state = {"ok": False}

    def finish() -> None:
        ctrl.quit()

    def simulate() -> None:
        ov = ctrl.overlay
        if ov is None or ov.plan is None:
            print("FAIL: 测量层没有打开")
            finish()
            return
        if args.live:
            print("screenshot null:", ov.bg.isNull() if ov.bg is not None else "none")
            print(
                "screen geo:",
                ov.screen_geo.width(),
                ov.screen_geo.height(),
                "overlay:",
                ov.width(),
                ov.height(),
            )
        geo = ov.screen_geo
        cx, cy = 0.55 * geo.width(), 0.45 * geo.height()
        r = min(geo.width(), geo.height()) * 0.14
        pts = [
            (cx - r, cy - r),
            (cx + r, cy - r),
            (cx + r, cy + r),
            (cx - r, cy + r),
            (cx - r, cy - r),
        ]
        ov.mousePressEvent(FakeMouseEvent(*pts[0]))
        for a, b in zip(pts, pts[1:]):
            for i in range(1, 61):
                t = i / 60.0
                ov.mouseMoveEvent(
                    FakeMouseEvent(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                )
        ov.mouseReleaseEvent(FakeMouseEvent(*pts[-1]))

        out = ROOT / ".cache" / "gui_smoke"
        out.mkdir(parents=True, exist_ok=True)
        if args.live:
            # 用纯色背景重新渲染，避免把桌面内容写进检查图
            ov.bg = None
            ov.repaint()
            path = out / "overlay_live.png"
        else:
            path = out / "overlay.png"
        ov.grab().save(str(path))

        res = ov.result
        if res is None:
            print("FAIL: 没有结算结果")
        else:
            err = abs(res.relative_error)
            print(
                f"result: area={res.polygon_area:.1f} wheel={res.wheel_area:.1f} "
                f"rel_err={err:.2e} inside={res.pole_inside}"
            )
            print("render:", path)
            if err < 1e-3:
                print("SMOKE OK")
                state["ok"] = True
            else:
                print("FAIL: 误差过大")
        if args.live:
            QTimer.singleShot(600, finish)
        else:
            finish()

    QTimer.singleShot(300 if args.live else 200, ctrl.open_overlay)
    QTimer.singleShot(1300 if args.live else 1100, simulate)
    QTimer.singleShot(5000 if args.live else 4000, finish)  # 兜底
    app.exec()
    print("done:", state["ok"])
    return 0 if state["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
