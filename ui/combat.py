import io
import math
import struct
import sys
import threading
import time
import wave

from PyQt6 import sip
from PyQt6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QPolygon, QRegion
from PyQt6.QtWidgets import QStackedWidget, QWidget

from core import dev_tools
from ui import hs_jarvis
from ui.dev_overlay import _frame_box
from ui.theme import C, THEMES, apply_theme, current_theme

THEMES["combat"] = {**THEMES["jarvis"], "label": "Combat", "accent": "#ff2035"}
_STATE = {"prev": None, "panel": None}


def _shape(w, h, n):
    return QRegion(QPolygon([QPoint(n, 0), QPoint(w, 0), QPoint(w, h - n), QPoint(w - n, h), QPoint(0, h), QPoint(0, n)]))


def blur(widget, tint=0x66140A08):
    if sys.platform != "win32":
        return
    try:
        import ctypes

        class Accent(ctypes.Structure):
            _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int), ("color", ctypes.c_uint), ("anim", ctypes.c_int)]

        class Data(ctypes.Structure):
            _fields_ = [("attr", ctypes.c_int), ("data", ctypes.c_void_p), ("size", ctypes.c_size_t)]

        a = Accent(4, 0, tint, 0)
        d = Data(19, ctypes.cast(ctypes.pointer(a), ctypes.c_void_p), ctypes.sizeof(a))
        ctypes.windll.user32.SetWindowCompositionAttribute(ctypes.c_void_p(int(widget.winId())), ctypes.byref(d))
    except Exception:
        pass


class _Curtain(QWidget):
    """A picture of the new page that unfolds from a glowing line, then removes itself."""

    def __init__(self, page, ms):
        super().__init__(page)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.shot, self.k = page.grab(), 0.0
        self.setGeometry(page.rect())
        an = QVariantAnimation(self)
        an.setStartValue(0.0)
        an.setEndValue(1.0)
        an.setDuration(ms)
        an.valueChanged.connect(self.step)
        an.finished.connect(self.hide)
        an.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        an.start()

    def step(self, k):
        self.k = k
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        w, h, k = self.width(), self.height(), self.k
        e = 1 - (1 - k) ** 4
        p.fillRect(self.rect(), QColor(C.BG))
        half = max(1.0, h / 2 * e)
        p.save()
        p.setClipRect(QRectF(0, h / 2 - half, w, 2 * half))
        p.setOpacity(min(1.0, k * 1.8))
        p.drawPixmap(QPointF(0, (1 - e) * 18), self.shot)
        p.restore()
        for y in (h / 2 - half, h / 2 + half):
            for thick, alpha in ((12, 30), (5, 80), (2, 255)):
                col = QColor(C.PRI)
                col.setAlpha(int(alpha * (1 - k)))
                p.fillRect(QRectF(0, y - thick / 2, w, thick), col)


def reveal(widget, cut=0, ms=320):
    if widget is None:
        return
    if not widget.isWindow():
        old = getattr(widget, "_curtain", None)
        if old is not None and not sip.isdeleted(old):
            old.hide()
        widget._curtain = _Curtain(widget, ms)
        return
    if cut:
        widget.setMask(_shape(widget.width(), widget.height(), cut))
    end = widget.pos()
    an = QVariantAnimation(widget)
    an.setStartValue(0.0)
    an.setEndValue(1.0)
    an.setDuration(ms)
    an.setEasingCurve(QEasingCurve.Type.OutCubic)

    def step(k):
        widget.setWindowOpacity(k)
        widget.move(end.x(), end.y() + int((1 - k) * 28))

    an.valueChanged.connect(step)
    step(0.0)
    an.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)


def hook_pages(win):
    for stack in win.findChildren(QStackedWidget):
        stack.currentChanged.connect(lambda i, s=stack: reveal(s.widget(i)))


def siren(seconds=1.4, rate=22050):
    if sys.platform != "win32":
        return
    buf, phase, frames = io.BytesIO(), 0.0, bytearray()
    for i in range(int(seconds * rate)):
        t = i / rate
        phase += math.tau * (650 + 350 * math.sin(math.tau * 1.5 * t)) / rate
        frames += struct.pack("<h", int(7000 * math.sin(phase) * min(1.0, t * 20, (seconds - t) * 8)))
    with wave.open(buf, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(bytes(frames))
    import winsound
    threading.Thread(target=winsound.PlaySound, args=(buf.getvalue(), winsound.SND_MEMORY), daemon=True).start()


class CombatPanel(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(330, 320)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.stats, self._drag, self._reading = {}, None, False
        self.since = self._read_t = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    def tick(self):
        if not self._reading and time.time() - self._read_t > 1.5 or not self.stats:
            self._reading, self._read_t = True, time.time()
            threading.Thread(target=self._read, daemon=True).start()
        self.update()

    def _read(self):
        try:
            self.stats = dev_tools.system_stats()
        finally:
            self._reading = False

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _):
        self._drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _frame_box(p, self.width(), self.height(), 0.62)
        t, red = time.time(), QColor("#ff3448")
        p.setFont(QFont("Consolas", 13, QFont.Weight.Bold))
        p.setPen(red if int(t * 2) % 2 else QColor("#ffb432"))
        p.drawText(20, 34, "⚠ COMBAT MODE")
        p.setPen(QColor("#ffffff"))
        secs = int(t - self.since)
        p.drawText(236, 34, f"{secs // 60:02d}:{secs % 60:02d}")
        c = QPointF(165, 112)                        # radar
        p.setPen(QPen(QColor(255, 52, 72, 110), 1))
        for r in (20, 40, 60):
            p.drawEllipse(c, r, r)
        p.drawLine(QPointF(105, 112), QPointF(225, 112))
        p.drawLine(QPointF(165, 52), QPointF(165, 172))
        for i in range(14):
            a = t * 3 - i * 0.07
            p.setPen(QPen(QColor(255, 52, 72, 230 - i * 16), 2.5))
            p.drawLine(c, c + QPointF(60 * math.cos(a), 60 * math.sin(a)))
        p.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
        for i, (name, key) in enumerate((("CPU", "cpu"), ("RAM", "ram"), ("GPU", "gpu"))):
            v, y = self.stats.get(key), 204 + i * 36
            p.setPen(QColor("#ffffff"))
            p.drawText(20, y, f"{name}  {'n/a' if v is None else f'{v:.0f}%'}")
            for k in range(29):
                p.fillRect(20 + k * 10, y + 7, 7, 8, QColor(255, 52, 72, 240 if v is not None and k < v * 0.29 else 45))


class _Flash(QWidget):
    """A one-second red alert border around the screen."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setGeometry(QGuiApplication.primaryScreen().geometry())
        self.t0 = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.close() if time.time() - self.t0 > 1.5 else self.update())
        self.timer.start(33)
        self.show()

    def paintEvent(self, _):
        p = QPainter(self)
        a = abs(math.sin((time.time() - self.t0) * math.tau))
        for i in range(8):
            p.setPen(QPen(QColor(255, 30, 50, int(a * (200 - i * 24))), 6))
            p.drawRect(self.rect().adjusted(i * 6, i * 6, -i * 6, -i * 6))


def set_combat(win, on):
    if on == (_STATE["prev"] is not None):
        return
    if on:
        _STATE["prev"] = current_theme() or "jarvis"
        apply_theme("combat")
    else:
        apply_theme(_STATE["prev"])
        _STATE["prev"] = None
    hs_jarvis.set_combat(on)
    space = win._modules.get("hand_space")
    if space is not None:
        space._bg = None
    win._repaint_theme()
    panel = _STATE["panel"] = _STATE["panel"] or CombatPanel()
    if on:
        g = QGuiApplication.primaryScreen().availableGeometry()
        panel.move(g.left() + 24, g.top() + 80)
        panel.since = time.time()
        panel.tick()
        panel.show()
        _STATE["flash"] = _Flash()
        blur(panel)
        reveal(panel, 18)
        panel.timer.start(50)
        siren()
    else:
        panel.timer.stop()
        panel.hide()


#by ASDcuber
