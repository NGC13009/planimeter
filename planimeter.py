"""极式测面仪 · 屏幕交互仿真（PySide6 版）

依赖：
    pip install PySide6

启动：
    python planimeter.py

启动后会出现一个小窗口。按 Ctrl+Alt+P（或点击按钮）截取当前屏幕并打开
全屏测量层；按住鼠标左键沿想要测量的闭合边界拖动，松开后自动闭合、
结算面积，并与测轮记录换算出的面积比较。

操作：
    Ctrl+Alt+P   打开 / 关闭测量层（全局快捷键）
    Esc          关闭测量层
    R            重新测量
    拖动极点     移动仪器位置（橙色圆点）
    B            显示 / 隐藏可达圆环
    Z            显示 / 隐藏零圆（中性圆）
    H            显示 / 隐藏信息面板

测轮公式：
    极点在图外：A = L·s
    极点在图内：A = L·s + winding·π·r²
其中 L 为描迹臂长，s 为测轮滚过弧长，r 为零圆半径。
"""

from __future__ import annotations

import math
import queue
import sys
import threading

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mechanism import Planimeter, PlanimeterConfig, dist


def resource_path(relative: str):
    """源码运行与 PyInstaller 单文件运行都能找到资源。"""
    import pathlib

    base = getattr(sys, "_MEIPASS", None)
    if base:
        return pathlib.Path(base) / relative
    return pathlib.Path(__file__).resolve().parent / relative


# ---------------------------------------------------------------------------
# Windows：DPI 感知 + 全局快捷键
# ---------------------------------------------------------------------------

def enable_dpi_awareness() -> None:
    """让 Qt 使用真实像素坐标，截图与绘制才能对齐。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class GlobalHotkey(threading.Thread):
    """用 Win32 RegisterHotKey 注册 Ctrl+Alt+P，消息通过队列交给 Qt 主线程。"""

    WM_HOTKEY = 0x0312
    WM_QUIT = 0x0012
    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    VK_P = 0x50

    def __init__(self, events: "queue.Queue[str]"):
        super().__init__(daemon=True)
        self.events = events
        self.ready = threading.Event()
        self.error: str | None = None
        self._thread_id: int | None = None

    def run(self) -> None:
        if sys.platform != "win32":
            self.error = "全局快捷键仅支持 Windows，请点击按钮开始"
            self.ready.set()
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            self._thread_id = kernel32.GetCurrentThreadId()

            ok = user32.RegisterHotKey(
                None, 1, self.MOD_CONTROL | self.MOD_ALT, self.VK_P
            )
            if not ok:
                self.error = "Ctrl+Alt+P 注册失败（可能被其他程序占用）"
                self.ready.set()
                return
            self.ready.set()

            msg = wintypes.MSG()
            while True:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret == 0 or ret == -1:
                    break
                if msg.message == self.WM_HOTKEY:
                    self.events.put("toggle")
            user32.UnregisterHotKey(None, 1)
        except Exception as exc:  # pragma: no cover - 平台相关
            self.error = f"全局快捷键不可用：{exc}"
            self.ready.set()

    def stop(self) -> None:
        if sys.platform == "win32" and self._thread_id:
            try:
                import ctypes

                ctypes.windll.user32.PostThreadMessageW(
                    self._thread_id, self.WM_QUIT, 0, 0
                )
            except Exception:
                pass


# ---------------------------------------------------------------------------
# 配色与字体
# ---------------------------------------------------------------------------

FONT_UI = "Microsoft YaHei UI" if sys.platform == "win32" else "Helvetica"

COLOR_BG = "#0b1118"
COLOR_PANEL = "#0d151d"
COLOR_BORDER = "#2c4257"
COLOR_TEXT = "#d8e4ee"
COLOR_DIM = "#8fa3b5"
COLOR_ACCENT = "#8be9fd"
COLOR_POLE = "#ff9f45"
COLOR_ARM = "#3ec9d6"
COLOR_WHEEL = "#ffd166"
COLOR_TRACER = "#ff5c8a"
COLOR_PATH = "#7cf29c"
COLOR_RESULT = "#7cf29c"
COLOR_WARN = "#ff6b6b"


# ---------------------------------------------------------------------------
# 启动窗口
# ---------------------------------------------------------------------------

class ReadyWindow(QWidget):
    def __init__(self, controller: "PlanimeterApp"):
        super().__init__()
        self.controller = controller
        self.setWindowTitle("极式面积仪 · 屏幕测量")
        self.setFixedSize(500, 360)
        self.setStyleSheet(
            f"""
            QWidget {{
                background: {COLOR_BG};
                color: {COLOR_TEXT};
                font-family: "{FONT_UI}";
            }}
            QLabel#title {{
                color: {COLOR_ACCENT};
                font-size: 26px;
                font-weight: 700;
            }}
            QLabel#subtitle {{
                color: {COLOR_DIM};
                font-size: 12px;
            }}
            QLabel#hint {{
                color: {COLOR_DIM};
                font-size: 11px;
            }}
            QPushButton#start {{
                background: #17324a;
                color: #e6f6ff;
                border: 1px solid #2b5a7a;
                border-radius: 8px;
                padding: 12px;
                font-size: 15px;
                font-weight: 700;
            }}
            QPushButton#start:hover {{
                background: #204866;
            }}
            QPushButton#quit {{
                background: transparent;
                color: {COLOR_DIM};
                border: none;
                padding: 4px;
                font-size: 11px;
            }}
            QPushButton#quit:hover {{
                color: #ffffff;
            }}
            QLabel#copyright {{
                color: #6b7f91;
                font-size: 11px;
            }}
            """
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(30, 26, 30, 22)
        lay.setSpacing(10)

        title = QLabel("极式测面仪")
        title.setObjectName("title")
        lay.addWidget(title)

        subtitle = QLabel("用两根杆和一个测轮，机械地量出任意闭合图形的面积")
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        lay.addWidget(subtitle)

        lay.addSpacing(8)

        self.start_btn = QPushButton("开始测量    Ctrl+Alt+P")
        self.start_btn.setObjectName("start")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(controller.open_overlay)
        lay.addWidget(self.start_btn)

        hint = QLabel(
            "打开后按住左键沿边界拖动，松开自动闭合。\n"
            "拖动橙色极点可移动仪器；W 查看测轮分解；Esc 退出。"
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.hotkey_label = QLabel("正在注册全局快捷键…")
        self.hotkey_label.setObjectName("hint")
        lay.addWidget(self.hotkey_label)

        lay.addStretch(1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        self.copyright_label = QLabel(
            '© <a href="https://github.com/NGC13009" '
            'style="color:#8be9fd; text-decoration:none;">NGC13009</a>'
        )
        self.copyright_label.setObjectName("copyright")
        self.copyright_label.setTextFormat(Qt.RichText)
        self.copyright_label.setOpenExternalLinks(True)
        self.copyright_label.setCursor(Qt.PointingHandCursor)
        self.copyright_label.setToolTip("访问作者主页")
        footer.addWidget(
            self.copyright_label, alignment=Qt.AlignLeft | Qt.AlignVCenter
        )
        footer.addStretch(1)

        self.quit_btn = QPushButton("退出程序")
        self.quit_btn.setObjectName("quit")
        self.quit_btn.setCursor(Qt.PointingHandCursor)
        self.quit_btn.clicked.connect(controller.quit)
        footer.addWidget(self.quit_btn, alignment=Qt.AlignRight | Qt.AlignVCenter)
        lay.addLayout(footer)

    def center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(
            geo.x() + (geo.width() - self.width()) // 2,
            geo.y() + (geo.height() - self.height()) // 2,
        )

    def set_hotkey_status(self, text: str, ok: bool) -> None:
        self.hotkey_label.setText(text)
        self.hotkey_label.setStyleSheet(
            f"color: {'#6fcf97' if ok else '#e8a33d'}; font-size: 11px;"
        )


# ---------------------------------------------------------------------------
# 全屏测量层
# ---------------------------------------------------------------------------

class OverlayWindow(QWidget):
    closed = Signal()

    def __init__(self, controller: "PlanimeterApp"):
        super().__init__()
        self.controller = controller
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_DeleteOnClose, False)

        self.plan: Planimeter | None = None
        self.bg: QPixmap | None = None
        self.result = None
        self.pole_drag = False
        self.drag_offset = (0.0, 0.0)

        self.show_bounds = False
        self.show_zero = False
        self.show_wheel = True
        self.show_hud = True

        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.update)

    # ---- 生命周期 ---------------------------------------------------

    def open(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.close()
            return
        self.screen_geo = screen.geometry()
        self.setGeometry(self.screen_geo)

        # 先截图，再显示窗口，避免把自己拍进去
        self.bg = screen.grabWindow(0)

        w = self.screen_geo.width()
        h = self.screen_geo.height()
        diag = math.hypot(w, h)
        pole = (0.30 * w, 0.68 * h)
        cfg = PlanimeterConfig.with_wheel_ratio(
            pole=pole,
            pole_arm=0.42 * diag,
            tracer_arm=0.38 * diag,
            ratio=0.5,  # 测轮在中点，此时零圆半径 = 极臂长
        )
        self.plan = Planimeter(cfg, tracer=(0.55 * w, 0.45 * h))

        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.timer.start()

    def closeEvent(self, event) -> None:
        self.timer.stop()
        self.closed.emit()
        event.accept()

    # ---- 鼠标交互 ---------------------------------------------------

    def _pos(self, event) -> tuple[float, float]:
        p = event.position()
        return (p.x(), p.y())

    def mousePressEvent(self, event) -> None:
        if self.plan is None or event.button() != Qt.LeftButton:
            return
        self.setFocus()
        p = self.plan
        x, y = self._pos(event)
        if not p.recording and dist((x, y), p.cfg.pole) <= 26:
            self._discard()
            self.pole_drag = True
            self.drag_offset = (p.cfg.pole[0] - x, p.cfg.pole[1] - y)
            return
        if p.recording:
            return
        self._discard()
        p.begin((x, y))

    def mouseMoveEvent(self, event) -> None:
        if self.plan is None:
            return
        p = self.plan
        x, y = self._pos(event)
        if self.pole_drag:
            target = (x + self.drag_offset[0], y + self.drag_offset[1])
            # 保证当前描迹针仍在可达圆环内
            tracer = p.tracer
            d = dist(target, tracer)
            if d < 1e-9:
                target = (tracer[0] + 1.0, tracer[1])
                d = 1.0
            ux = (target[0] - tracer[0]) / d
            uy = (target[1] - tracer[1]) / d
            if d > p.cfg.reach:
                target = (tracer[0] + ux * p.cfg.reach, tracer[1] + uy * p.cfg.reach)
            elif d < p.cfg.min_reach:
                target = (
                    tracer[0] + ux * p.cfg.min_reach,
                    tracer[1] + uy * p.cfg.min_reach,
                )
            p.set_pole(target)
            p.preview(tracer)
        elif p.recording:
            p.set_tracer((x, y), record=True)
        elif not p.closed:
            if dist((x, y), p.cfg.pole) > 26:
                p.preview((x, y))

    def mouseReleaseEvent(self, event) -> None:
        if self.plan is None or event.button() != Qt.LeftButton:
            return
        if self.pole_drag:
            self.pole_drag = False
            return
        if self.plan.recording:
            self.result = self.plan.finalize()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key_Escape:
            self.close()
        elif key == Qt.Key_R:
            self._discard()
            if self.plan is not None:
                self.plan.preview(self.plan.tracer)
        elif key == Qt.Key_B:
            self.show_bounds = not self.show_bounds
        elif key == Qt.Key_Z:
            self.show_zero = not self.show_zero
        elif key == Qt.Key_W:
            self.show_wheel = not self.show_wheel
        elif key == Qt.Key_H:
            self.show_hud = not self.show_hud
        else:
            super().keyPressEvent(event)

    def _discard(self) -> None:
        self.result = None
        if self.plan is not None:
            self.plan.reset()

    # ---- 绘制 -------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self.bg is not None and not self.bg.isNull():
            painter.drawPixmap(self.rect(), self.bg)
        else:
            self._paint_fallback(painter)

        if self.plan is None:
            return
        plan = self.plan

        # 闭合区域填充
        if self.result is not None and len(self.result.points) >= 3:
            poly = QPolygonF([QPointF(x, y) for x, y in self.result.points])
            painter.setBrush(QColor(47, 111, 79, 120))
            painter.setPen(QPen(QColor(COLOR_RESULT), 2))
            painter.drawPolygon(poly)

        # 描迹轨迹
        if len(plan.points) >= 2:
            poly = QPolygonF([QPointF(x, y) for x, y in plan.points])
            painter.setBrush(Qt.NoBrush)
            painter.setPen(
                QPen(
                    QColor(COLOR_PATH),
                    3,
                    Qt.SolidLine,
                    Qt.RoundCap,
                    Qt.RoundJoin,
                )
            )
            painter.drawPolyline(poly)

        self._paint_wheel_trails(painter, plan)
        self._paint_mechanism(painter, plan)
        if self.show_hud:
            self._paint_hud(painter, plan)
            self._paint_wheel_legend(painter)

    def _paint_fallback(self, painter: QPainter) -> None:
        painter.fillRect(self.rect(), QColor("#111a22"))
        painter.setPen(QPen(QColor("#17222c"), 1))
        w, h = self.width(), self.height()
        for x in range(0, w, 80):
            painter.drawLine(x, 0, x, h)
        for y in range(0, h, 80):
            painter.drawLine(0, y, w, y)

    def _label(
        self, painter: QPainter, cx: float, cy: float, text: str, color: str
    ) -> None:
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(text) + 8
        th = fm.height()
        painter.setPen(QColor(color))
        painter.drawText(
            QRectF(cx - tw / 2, cy - th / 2, tw, th),
            Qt.AlignCenter,
            text,
        )

    def _label_bg(
        self, painter: QPainter, cx: float, cy: float, text: str, color: str
    ) -> None:
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(text) + 12
        th = fm.height() + 4
        rect = QRectF(cx - tw / 2, cy - th / 2, tw, th)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(8, 12, 16, 215))
        painter.drawRoundedRect(rect, 4, 4)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QColor(color))
        painter.drawText(rect, Qt.AlignCenter, text)

    def _paint_wheel_trails(self, painter: QPainter, p: Planimeter) -> None:
        """画出测轮位移的三条历史路径与分量平行四边形。"""
        if not self.show_wheel or len(p.roll_points) < 2:
            return

        painter.setBrush(Qt.NoBrush)

        # 测轮接触点的实际轨迹
        painter.setPen(QPen(QColor(232, 217, 168, 135), 1.3, Qt.DotLine))
        painter.drawPolyline(
            QPolygonF([QPointF(x, y) for x, y in p.wheel_points])
        )

        # 沿杆滑移分量路径（不参与测轮计数）
        painter.setPen(QPen(QColor(143, 163, 181, 140), 1.5, Qt.DashLine))
        painter.drawPolyline(
            QPolygonF([QPointF(x, y) for x, y in p.slide_points])
        )

        # 垂直杆的滚动分量路径（就是 Δs）
        painter.setPen(
            QPen(
                QColor(255, 209, 102, 235),
                2.6,
                Qt.SolidLine,
                Qt.RoundCap,
                Qt.RoundJoin,
            )
        )
        painter.drawPolyline(
            QPolygonF([QPointF(x, y) for x, y in p.roll_points])
        )

        O = p.roll_points[0]
        R = p.roll_points[-1]
        S = p.slide_points[-1]
        W = p.wheel_points[-1]

        # 起点
        painter.setPen(QPen(QColor(COLOR_WHEEL), 1.5))
        painter.drawEllipse(QPointF(*O), 5, 5)

        # 平行四边形：O->R 是滚动分量，O->S 是滑移分量，R/S 再连到实际终点
        painter.setPen(QPen(QColor(255, 209, 102, 110), 1, Qt.DotLine))
        painter.drawLine(QPointF(*R), QPointF(*W))
        painter.setPen(QPen(QColor(143, 163, 181, 130), 1, Qt.DotLine))
        painter.drawLine(QPointF(*S), QPointF(*W))

        painter.setFont(QFont(FONT_UI, 9, QFont.Bold))
        if dist(O, R) > 30:
            self._label(painter, R[0], R[1] - 14, "滚动路径", COLOR_WHEEL)
        if dist(O, S) > 30:
            self._label(painter, S[0], S[1] - 14, "滑动", COLOR_DIM)

        # 净读数标尺：始终垂直于当前描迹臂，跟随杆子一起转动
        s = p.wheel_roll
        if abs(s) > 0.5:
            ux = p.tracer[0] - p.elbow[0]
            uy = p.tracer[1] - p.elbow[1]
            ul = math.hypot(ux, uy)
            if ul > 1e-9:
                ux /= ul
                uy /= ul
                nx, ny = -uy, ux
                sign = 1.0 if s >= 0 else -1.0
                bar = min(180.0, abs(s) * 0.45)
                bx = W[0] + sign * nx * bar
                by = W[1] + sign * ny * bar
                painter.setPen(
                    QPen(
                        QColor(255, 209, 102, 230),
                        5,
                        Qt.SolidLine,
                        Qt.RoundCap,
                    )
                )
                painter.drawLine(QPointF(*W), QPointF(bx, by))
                tick = 24.0
                for i in range(1, int(bar // tick) + 1):
                    d = i * tick
                    tx = W[0] + sign * nx * d
                    ty = W[1] + sign * ny * d
                    painter.setPen(QPen(QColor(20, 16, 6, 220), 1))
                    painter.drawLine(
                        QPointF(tx - ux * 5, ty - uy * 5),
                        QPointF(tx + ux * 5, ty + uy * 5),
                    )
                painter.setBrush(QColor(COLOR_WHEEL))
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(QPointF(bx, by), 3.5, 3.5)
                painter.setBrush(Qt.NoBrush)
                painter.setFont(QFont(FONT_UI, 9, QFont.Bold))
                self._label_bg(
                    painter,
                    bx + sign * nx * 20,
                    by + sign * ny * 20,
                    f"读数 Δs={s:.0f}",
                    COLOR_WHEEL,
                )

    def _paint_wheel_legend(self, painter: QPainter) -> None:
        if not self.show_wheel:
            return
        x, y, w, h = 16, 518, 340, 96
        painter.setBrush(QColor(13, 21, 29, 238))
        painter.setPen(QPen(QColor(COLOR_BORDER), 1))
        painter.drawRoundedRect(QRectF(x, y, w, h), 8, 8)

        painter.setFont(QFont(FONT_UI, 9, QFont.Bold))
        painter.setPen(QColor(COLOR_ACCENT))
        painter.drawText(
            QRectF(x + 14, y + 8, w - 28, 18),
            Qt.AlignLeft | Qt.AlignVCenter,
            "测轮分解（W 开关）",
        )

        rows = [
            (
                QColor(255, 209, 102, 235),
                Qt.SolidLine,
                2.6,
                "Δs 滚动路径 / 读数（计数）",
                COLOR_WHEEL,
            ),
            (
                QColor(143, 163, 181, 190),
                Qt.DashLine,
                1.6,
                "沿杆滑动（不计数）",
                COLOR_DIM,
            ),
            (
                QColor(232, 217, 168, 170),
                Qt.DotLine,
                1.4,
                "测轮实际轨迹",
                "#e8d9a8",
            ),
        ]
        painter.setFont(QFont(FONT_UI, 9))
        for i, (color, style, width, text, text_color) in enumerate(rows):
            yy = y + 32 + i * 20
            painter.setPen(QPen(color, width, style))
            painter.drawLine(QPointF(x + 16, yy), QPointF(x + 50, yy))
            painter.setPen(QColor(text_color))
            painter.drawText(
                QRectF(x + 58, yy - 9, w - 70, 18),
                Qt.AlignLeft | Qt.AlignVCenter,
                text,
            )

    def _paint_mechanism(self, painter: QPainter, p: Planimeter) -> None:
        P = p.cfg.pole
        E = p.elbow
        T = p.tracer
        W = p.wheel_point

        # 可达圆环 / 零圆
        painter.setBrush(Qt.NoBrush)
        if self.show_bounds:
            pen = QPen(QColor("#2f7f86"), 1, Qt.DashLine)
            painter.setPen(pen)
            painter.drawEllipse(QPointF(*P), p.cfg.reach, p.cfg.reach)
            painter.drawEllipse(QPointF(*P), p.cfg.min_reach, p.cfg.min_reach)
        if self.show_zero:
            painter.setPen(QPen(QColor("#b48ead"), 1, Qt.DashLine))
            painter.drawEllipse(QPointF(*P), p.cfg.zero_radius, p.cfg.zero_radius)

        # 极点到描迹针的半径矢量
        painter.setPen(QPen(QColor("#6b7f92"), 1, Qt.DashLine))
        painter.drawLine(QPointF(*P), QPointF(*T))

        # 两臂：深色描边 + 亮色主体
        painter.setPen(
            QPen(QColor("#24180c"), 10, Qt.SolidLine, Qt.RoundCap)
        )
        painter.drawLine(QPointF(*P), QPointF(*E))
        painter.setPen(
            QPen(QColor("#07272b"), 10, Qt.SolidLine, Qt.RoundCap)
        )
        painter.drawLine(QPointF(*E), QPointF(*T))

        painter.setPen(
            QPen(QColor(COLOR_POLE), 6, Qt.SolidLine, Qt.RoundCap)
        )
        painter.drawLine(QPointF(*P), QPointF(*E))
        painter.setPen(
            QPen(QColor(COLOR_ARM), 6, Qt.SolidLine, Qt.RoundCap)
        )
        painter.drawLine(QPointF(*E), QPointF(*T))

        # 肘关节
        painter.setBrush(QColor("#10202b"))
        painter.setPen(QPen(QColor("#e8f4ff"), 2))
        painter.drawEllipse(QPointF(*E), 7, 7)
        painter.setBrush(Qt.NoBrush)

        # 两臂夹角圆弧
        a1 = -math.degrees(math.atan2(P[1] - E[1], P[0] - E[0]))
        a2 = -math.degrees(math.atan2(T[1] - E[1], T[0] - E[0]))
        delta = (a2 - a1 + 180.0) % 360.0 - 180.0
        r_arc = 28
        painter.setPen(QPen(QColor("#9ae6b4"), 2))
        painter.drawArc(
            QRectF(E[0] - r_arc, E[1] - r_arc, 2 * r_arc, 2 * r_arc),
            int(a1 * 16),
            int(delta * 16),
        )
        bis = (
            (P[0] - E[0]) / max(1e-9, dist(P, E))
            + (T[0] - E[0]) / max(1e-9, dist(T, E)),
            (P[1] - E[1]) / max(1e-9, dist(P, E))
            + (T[1] - E[1]) / max(1e-9, dist(T, E)),
        )
        n = math.hypot(*bis)
        if n < 1e-3:
            bis = (-(T[1] - E[1]), T[0] - E[0])
            n = max(1e-9, math.hypot(*bis))
        painter.setFont(QFont(FONT_UI, 9, QFont.Bold))
        self._label(
            painter,
            E[0] + bis[0] / n * 54,
            E[1] + bis[1] / n * 54,
            f"{math.degrees(p.elbow_angle):.0f}°",
            "#9ae6b4",
        )

        # 测轮
        spin = p.wheel_roll / max(1e-6, p.wheel_radius)
        wr = 15
        painter.setBrush(QColor("#201b0a"))
        painter.setPen(QPen(QColor(COLOR_WHEEL), 2))
        painter.drawEllipse(QPointF(*W), wr, wr)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(COLOR_WHEEL), 2))
        painter.drawLine(
            QPointF(
                W[0] - wr * math.cos(spin),
                W[1] - wr * math.sin(spin),
            ),
            QPointF(
                W[0] + wr * math.cos(spin),
                W[1] + wr * math.sin(spin),
            ),
        )
        painter.setPen(QPen(QColor("#8a6f1e"), 1))
        painter.drawLine(
            QPointF(
                W[0] - wr * math.cos(spin + math.pi / 2),
                W[1] - wr * math.sin(spin + math.pi / 2),
            ),
            QPointF(
                W[0] + wr * math.cos(spin + math.pi / 2),
                W[1] + wr * math.sin(spin + math.pi / 2),
            ),
        )
        painter.setFont(QFont(FONT_UI, 8))
        self._label(painter, W[0], W[1] + wr + 13, "测轮", COLOR_WHEEL)

        # 极点
        painter.setBrush(QColor("#3a2410"))
        painter.setPen(QPen(QColor(COLOR_POLE), 2))
        painter.drawEllipse(QPointF(*P), 10, 10)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(COLOR_POLE), 1))
        painter.drawLine(QPointF(P[0] - 16, P[1]), QPointF(P[0] + 16, P[1]))
        painter.drawLine(QPointF(P[0], P[1] - 16), QPointF(P[0], P[1] + 16))
        painter.setFont(QFont(FONT_UI, 9, QFont.Bold))
        self._label(painter, P[0], P[1] + 26, "极点", COLOR_POLE)

        # 描迹针
        tracer_color = COLOR_WARN if p.clamped else COLOR_TRACER
        painter.setPen(QPen(QColor(tracer_color), 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(*T), 11, 11)
        painter.drawLine(QPointF(T[0] - 18, T[1]), QPointF(T[0] + 18, T[1]))
        painter.drawLine(QPointF(T[0], T[1] - 18), QPointF(T[0], T[1] + 18))
        self._label(painter, T[0], T[1] - 30, "描迹针", tracer_color)
        if p.clamped:
            self._label(painter, T[0], T[1] + 30, "超出量程", COLOR_WARN)

        # 起点标记
        if p.points and (p.recording or p.closed):
            s = p.points[0]
            painter.setPen(QPen(QColor("#ffffff"), 2))
            painter.drawEllipse(QPointF(*s), 6, 6)

    def _hud_string(self, p: Planimeter) -> str:
        cfg = p.cfg
        if p.recording:
            status = "● 记录中"
        elif p.closed:
            status = "✓ 已闭合"
        else:
            status = "○ 待测量"

        def deg(a: float) -> float:
            return math.degrees(a) % 360.0

        turns = p.wheel_roll / (2.0 * math.pi * p.wheel_radius)
        lines = [
            f"状态              {status}",
            "",
            f"极臂 R            {cfg.pole_arm:>10,.1f} px",
            f"描迹臂 L          {cfg.tracer_arm:>10,.1f} px",
            f"测轮位置          {cfg.wheel_offset / cfg.tracer_arm:>10.2f} L",
            "",
            f"极臂角 φ          {deg(p.pole_angle):>10.1f} °",
            f"描迹臂角 θ        {deg(p.arm_angle):>10.1f} °",
            f"两臂夹角 α        {deg(p.elbow_angle):>10.1f} °",
            f"绕极点累计        {p.tracer_turn / (2 * math.pi):>10.2f} 圈",
            "",
            f"测轮滚动 Δs      {p.wheel_roll:>10,.1f} px",
            f"沿杆滑动 ΔL      {p.slide_total:>10,.1f} px",
            f"轮轨迹长度        {p.wheel_path_length:>10,.1f} px",
            f"测轮转数          {turns:>10.2f} 圈",
            f"仪器面积 L·s      {cfg.tracer_arm * p.wheel_roll:>10,.0f} px²",
            f"扫过面积          {p.swept_area:>10,.0f} px²",
            f"描迹长度          {p.path_length:>10,.1f} px",
            f"采样点            {len(p.points):>10d}",
            "",
            "按住左键拖动 · 松开闭合 · R 重测",
            "拖动极点移动仪器 · W 测轮分解",
            "B 圆环 · Z 零圆 · H 面板 · Esc 退出",
        ]
        return "\n".join(lines)

    def _paint_hud(self, painter: QPainter, p: Planimeter) -> None:
        # 左上信息面板
        panel = QRectF(16, 16, 376, 470)
        painter.setBrush(QColor(13, 21, 29, 238))
        painter.setPen(QPen(QColor(COLOR_BORDER), 1))
        painter.drawRoundedRect(panel, 8, 8)

        painter.setPen(QColor(COLOR_ACCENT))
        painter.setFont(QFont(FONT_UI, 13, QFont.Bold))
        painter.drawText(QRectF(32, 28, 344, 24), Qt.AlignLeft | Qt.AlignVCenter,
                         "极式测面仪 · 机械仿真")

        painter.setPen(QColor(COLOR_TEXT))
        painter.setFont(QFont(FONT_UI, 10))
        painter.drawText(
            QRectF(32, 60, 344, 410),
            Qt.AlignLeft | Qt.AlignTop,
            self._hud_string(p),
        )

        if self.result is None:
            return

        # 右上结果面板
        rx1 = max(16, self.width() - 458)
        rx2 = self.width() - 16
        rp = QRectF(rx1, 16, rx2 - rx1, 198)
        painter.setBrush(QColor(13, 21, 29, 238))
        painter.setPen(QPen(QColor("#3f7a52"), 1))
        painter.drawRoundedRect(rp, 8, 8)

        painter.setPen(QColor(COLOR_RESULT))
        painter.setFont(QFont(FONT_UI, 13, QFont.Bold))
        painter.drawText(
            QRectF(rx1 + 16, 28, rp.width() - 32, 24),
            Qt.AlignLeft | Qt.AlignVCenter,
            "测量结果",
        )

        r = self.result
        area = abs(r.polygon_area)
        wheel = abs(r.wheel_area)
        err = r.relative_error * 100.0
        lines = [
            f"几何面积        {area:>12,.0f} px²",
            f"仪器面积        {wheel:>12,.0f} px²",
            f"测轮转数        {r.wheel_turns:>12,.2f} 圈",
            f"极点位置        {'图形内' if r.pole_inside else '图形外':>12s}",
        ]
        if r.pole_inside:
            lines.append(f"零圆修正        {r.correction:>+12,.0f} px²")
        lines.append(f"相对误差        {err:>+12.3f} %")
        painter.setPen(QColor(COLOR_TEXT))
        painter.setFont(QFont(FONT_UI, 10))
        painter.drawText(
            QRectF(rx1 + 16, 58, rp.width() - 32, rp.height() - 70),
            Qt.AlignLeft | Qt.AlignTop,
            "\n".join(lines),
        )


# ---------------------------------------------------------------------------
# 应用控制器
# ---------------------------------------------------------------------------

class PlanimeterApp(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.ready = ReadyWindow(self)
        self.overlay: OverlayWindow | None = None
        self.opening = False

        self.events: "queue.Queue[str]" = queue.Queue()
        self.hotkey = GlobalHotkey(self.events)
        self.hotkey.start()

        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self._poll)
        self.poll_timer.start(80)

        QTimer.singleShot(250, self._update_hotkey_status)

    def _update_hotkey_status(self) -> None:
        if not self.hotkey.ready.is_set():
            QTimer.singleShot(150, self._update_hotkey_status)
            return
        if self.hotkey.error:
            self.ready.set_hotkey_status(self.hotkey.error, False)
        else:
            self.ready.set_hotkey_status("全局快捷键已就绪：Ctrl+Alt+P", True)

    def _poll(self) -> None:
        try:
            while True:
                ev = self.events.get_nowait()
                if ev == "toggle":
                    self.toggle()
        except queue.Empty:
            pass

    def toggle(self) -> None:
        if self.overlay is not None:
            self.close_overlay()
        else:
            self.open_overlay()

    def open_overlay(self) -> None:
        if self.overlay is not None or self.opening:
            return
        self.opening = True
        self.ready.hide()
        # 等启动窗口从屏幕上消失后再截图
        QTimer.singleShot(180, self._open_now)

    def _open_now(self) -> None:
        self.opening = False
        if self.overlay is not None:
            return
        try:
            self.overlay = OverlayWindow(self)
            self.overlay.closed.connect(self._overlay_closed)
            self.overlay.open()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            print(f"[错误] 打开测量层失败：{exc}")
            self.overlay = None
            self.ready.show()

    def close_overlay(self) -> None:
        if self.overlay is not None:
            self.overlay.close()
        else:
            self.ready.show()

    def _overlay_closed(self) -> None:
        if self.overlay is not None:
            self.overlay.deleteLater()
            self.overlay = None
        self.ready.show()
        self.ready.raise_()
        self.ready.activateWindow()

    def quit(self) -> None:
        self.hotkey.stop()
        if self.overlay is not None:
            self.overlay.close()
        self.app.quit()


def _error_log_path():
    import pathlib
    import tempfile

    if getattr(sys, "frozen", False):
        base = pathlib.Path(sys.executable).parent
    else:
        base = pathlib.Path(__file__).resolve().parent
    path = base / "planimeter_error.log"
    try:
        with open(path, "a", encoding="utf-8"):
            pass
        return path
    except Exception:
        return pathlib.Path(tempfile.gettempdir()) / "planimeter_error.log"


def _log_exception(exc: BaseException) -> None:
    import datetime
    import traceback

    path = _error_log_path()
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}]\n")
            f.write(
                "".join(
                    traceback.format_exception(type(exc), exc, exc.__traceback__)
                )
            )
    except Exception:
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None,
            f"程序出错：\n{exc}\n\n日志：{path}",
            "极式面积仪",
            0x10,
        )
    except Exception:
        pass


def _excepthook(exc_type, exc_value, exc_tb) -> None:
    _log_exception(exc_value)


def main() -> None:
    enable_dpi_awareness()
    sys.excepthook = _excepthook
    try:
        app = QApplication(sys.argv)
        app.setApplicationName("极式面积仪")
        icon_file = resource_path("assets/planimeter.ico")
        if icon_file.exists():
            app.setWindowIcon(QIcon(str(icon_file)))

        controller = PlanimeterApp(app)
        controller.ready.center_on_screen()
        controller.ready.show()

        code = app.exec()
    except SystemExit:
        raise
    except BaseException as exc:
        _log_exception(exc)
        raise
    sys.exit(code)


if __name__ == "__main__":
    main()
