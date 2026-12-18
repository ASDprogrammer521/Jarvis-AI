from PyQt6.QtCore import QEasingCurve, QPointF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor

TILT = [0.0]


def _snapshot(w):
    """A picture of the widget as it looks now (taken when the press starts, outside any paint event)."""
    from PyQt6.QtGui import QPixmap
    dpr = w.devicePixelRatioF()
    pm = QPixmap(max(1, int(w.width() * dpr)), max(1, int(w.height() * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(QColor(0, 0, 0, 0))
    w._in_scale = True
    try:
        w.render(pm, flags=w.RenderFlag.DrawChildren)
    finally:
        w._in_scale = False
    return pm


def _draw_scaled(w, pm, k: float):
    from PyQt6.QtGui import QPainter
    p = QPainter(w)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    c = QPointF(w.width() / 2, w.height() / 2)
    p.translate(c)
    p.scale(k, k)
    p.translate(-c)
    p.drawPixmap(0, 0, pm)
    p.end()


class HoverAnimationMixin:
    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        pe = cls.__dict__.get("paintEvent")
        if pe is not None and not getattr(pe, "_tilted", False):
            def paint(self, ev, _pe=pe):
                k = getattr(self, "_press", 0.0)
                snap = getattr(self, "_snap", None)
                if snap is not None and k > 0.004 and not getattr(self, "_in_scale", False):
                    return _draw_scaled(self, snap, 1.0 - 0.07 * k)
                prev = TILT[0]
                TILT[0] = 2.0 * getattr(self, "_h", 0.0)
                try:
                    return _pe(self, ev)
                finally:
                    TILT[0] = prev
            paint._tilted = True
            cls.paintEvent = paint

    def _press_go(self, target: float):
        pa = getattr(self, "_press_an", None)
        if pa is None:
            pa = self._press_an = QVariantAnimation(self)
            pa.valueChanged.connect(self._press_set)
            self._press = 0.0
        pa.stop()
        if target and getattr(self, "_snap", None) is None:
            self._snap = _snapshot(self)
        pa.setDuration(70 if target else 260)
        pa.setEasingCurve(QEasingCurve.Type.OutCubic if target else QEasingCurve.Type.OutBack)
        pa.setStartValue(float(self._press))
        pa.setEndValue(float(target))
        pa.start()

    def _press_set(self, v):
        self._press = float(v)
        if self._press <= 0.004 and getattr(self, "_snap", None) is not None and self._press_an.endValue() == 0.0:
            self._snap = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            try:
                from ui.polish import is_lite
                if not is_lite():
                    self._press_go(1.0)
            except Exception:                                          # noqa: BLE001
                pass
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if getattr(self, "_press_an", None) is not None:
            self._press_go(0.0)
        super().mouseReleaseEvent(event)

    def _set_h(self, value):
        self._h = float(value)
        self.update()

    def _go(self, target):
        self._an.stop()
        self._an.setStartValue(self._h)
        self._an.setEndValue(target)
        self._an.start()

    def enterEvent(self, event):
        self._go(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._go(0.0)
        super().leaveEvent(event)

#by ASDcuber
