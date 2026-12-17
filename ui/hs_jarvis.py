import math
import random
import shutil
import string
import time

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QPolygonF

BOOT = 2.4
CYAN = (80, 220, 255)
RED = (255, 52, 72)
GOLD = (255, 180, 50)
LEFT = Qt.AlignmentFlag.AlignLeft
_CACHE = {}
_COMBAT = [False]
MID = Qt.AlignmentFlag.AlignCenter


def drives():
    out = []
    for d in string.ascii_uppercase[2:]:
        try:
            u = shutil.disk_usage(d + ":\\")
            out.append((d, u.used / u.total, u.free / 2**30))
        except (OSError, ZeroDivisionError):
            pass
    return out[:4]


def set_combat(on):
    _COMBAT[:] = [on]
    _CACHE.clear()


def _col(c, a):
    if _COMBAT[0] and c == CYAN:
        c = (255, 70, 80)
    return QColor(*c, int(max(0, min(255, a))))


def _pen(p, c, a, w=1.0):
    p.setPen(QPen(_col(c, a), w))
    p.setBrush(Qt.BrushStyle.NoBrush)


def _line(p, x1, y1, x2, y2, c, a, w=1.0):
    _pen(p, c, a, w)
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _ring(p, x, y, r, start, span, c, a, w=1.0):
    _pen(p, c, a, w)
    p.drawArc(QRectF(x - r, y - r, 2 * r, 2 * r), int((start % 360) * 16), int(span * 16))


def _text(p, x, y, w, h, s, size, c, a, align=MID, gap=2.0):
    f = QFont("Consolas", size, QFont.Weight.Bold)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, gap)
    p.setFont(f)
    _pen(p, c, a)
    p.drawText(QRectF(x, y, w, h), align, s)


def _poly(x, y, r, n, turn=0.0):
    return QPolygonF([QPointF(x + r * math.cos(turn + i * math.tau / n), y + r * math.sin(turn + i * math.tau / n)) for i in range(n)])


def _corners(p, l, t, r, b, n, c, a, w):
    for x, y, sx, sy in ((l, t, 1, 1), (r, t, -1, 1), (l, b, 1, -1), (r, b, -1, -1)):
        _line(p, x, y, x + n * sx, y, c, a, w)
        _line(p, x, y, x, y + n * sy, c, a, w)


def static(p, W, H):
    cx, cy, u = W / 2, H * 0.53, H / 2
    s = 34
    for row in range(int(H / (s * 1.5)) + 2):
        for colm in range(int(W / (s * 1.732)) + 2):
            x, y = colm * s * 1.732 + (row % 2) * s * 0.866, row * s * 1.5
            edge = min(1.0, math.hypot(x - cx, y - cy) / (W * 0.55))
            _pen(p, CYAN, 4 + 30 * edge * edge)
            p.drawPolygon(_poly(x, y, s - 2, 6, math.pi / 6))
    for k, c, a in ((0.46, CYAN, 34), (0.64, RED, 34), (0.84, CYAN, 18)):
        for i in range(3):
            _ring(p, cx, cy, u * k, i * 120 + k * 90, 82, c, a, 2)
    for i in range(0, 360, 4):
        _ring(p, cx, cy, u * 0.72, i, 1, CYAN, 46, 9 if i % 20 == 0 else 4)
    for x, sx in ((18, 1), (W - 18, -1)):
        for i in range(31):
            y = H * 0.2 + i * H * 0.02
            _line(p, x, y, x + sx * (20 if i % 5 == 0 else 8), y, RED if i % 10 == 0 else CYAN, 110)
            if i % 5 == 0:
                _text(p, x + (24 if sx > 0 else -64), y - 7, 40, 14, f"{(30 - i) * 12:03d}", 7, CYAN, 110)
    _corners(p, 8, 8, W - 8, H - 8, 70, RED, 220, 3)
    _corners(p, 16, 16, W - 16, H - 16, 40, CYAN, 120, 1)


def _sprite(key, r, parts):
    pm = _CACHE.get(key)
    if pm is None:
        side = int(2 * r + 24)
        pm = QPixmap(side, side)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = side / 2
        for rad, n, span, color, width in parts:
            for i in range(n):
                for extra, alpha in ((7, 28), (3, 70), (0, 255)):
                    _ring(p, c, c, rad, i * 360 / n, span, color, alpha, width + extra)
        p.end()
        _CACHE[key] = pm
    return pm


def _spin(p, x, y, deg, pm, scale=1.0):
    p.save()
    p.translate(x, y)
    p.rotate(deg % 360)
    p.scale(scale, scale)
    p.drawPixmap(QPointF(-pm.width() / 2, -pm.height() / 2), pm)
    p.restore()


def lock(p, x, y, w, h, hot, held):
    l, t, r, b = x - w / 2, y - h / 2, x + w / 2, y + h / 2
    if not (hot or held):
        _corners(p, l - 3, t - 3, r + 3, b + 3, 14, CYAN, 140, 1.5)
        _line(p, x - 18, b + 4, x + 18, b + 4, CYAN, 120, 2)
        return
    now = time.time()
    c = RED if held else GOLD
    g = 7 + 3 * math.sin(now * 9)
    _corners(p, l - g - 3, t - g - 3, r + g + 3, b + g + 3, 30, c, 60, 9)
    _corners(p, l - g, t - g, r + g, b + g, 26, c, 255, 3)
    _spin(p, r + g, t - g, now * 180, _sprite(("lock", c), 16, ((16, 3, 70, c, 2), (8, 2, 120, CYAN, 1.5))))
    sy = t + (now * 1.2 % 1.0) * h
    _line(p, l, sy, r, sy, c, 130, 2)
    _text(p, l, b + g + 4, w + 80, 16, "◆ ENGAGED" if held else "◆ TARGET LOCK", 9, c, 255, LEFT)


def hud(p, W, H, hands, disks):
    t = time.time()
    x, y = W - 122, H - 132
    hot = bool(hands)
    main = RED if hot else CYAN
    _spin(p, x, y, t * 18, _sprite("o", 88, ((88, 2, 140, CYAN, 1), (81, 60, 2, CYAN, 4))))
    _spin(p, x, y, t * (80 if hot else 28), _sprite(("m", main), 70, ((70, 10, 24, main, 5),)))
    _spin(p, x, y, -t * 65, _sprite("g", 56, ((56, 3, 74, GOLD, 2.5), (48, 24, 6, CYAN, 2))))
    _spin(p, x, y, t * 150, _sprite("s", 40, ((40, 1, 90, CYAN, 2), (32, 1, 40, CYAN, 2))))
    _pen(p, main, 255, 2)
    p.drawPolygon(_poly(x, y, 23 + 2 * math.sin(t * 5), 3, -math.pi / 2))
    p.drawPolygon(_poly(x, y, 12, 3, math.pi / 2))
    for hx, hy in hands:
        _pen(p, GOLD, 255, 8)
        p.drawPoint(QPointF(x + (hx / W - 0.5) * 100, y + (hy / H - 0.5) * 100))
    _text(p, x - 100, y + 96, 200, 18, f"ARMED · {len(hands)} HAND" if hot else "STANDBY", 9, main, 255)
    for i, (name, used, free) in enumerate(reversed(disks)):
        by = y - 116 - i * 34
        c = RED if used > 0.85 else CYAN
        _text(p, x - 100, by - 18, 200, 14, f"{name}:// {free:.0f} GB FREE", 8, c, 230, LEFT)
        _text(p, x, by - 18, 100, 14, f"{used:.0%}", 8, GOLD, 230, Qt.AlignmentFlag.AlignRight)
        for k in range(20):
            p.fillRect(QRectF(x - 100 + k * 10, by, 7, 5), _col(c, 240 if k < used * 20 else 40))
    scan = (t * 90) % H
    for yy, x0 in ((scan, 24), (H - scan, W - 90)):
        p.fillRect(QRectF(x0, yy, 66, 2), _col(RED, 170))


def boot(p, W, H, t):
    k = t / BOOT
    cx, cy = W / 2, H / 2
    if k > 0.82:
        o = ((k - 0.82) / 0.18) ** 2
        for top, edge in ((-cy * o, cy - cy * o), (cy + cy * o, cy + cy * o)):
            p.fillRect(QRectF(0, top, W, cy + 1), _col((2, 4, 10), 255))
            _line(p, 0, edge, W, edge, RED, 90 * (1 - o), 16)
            _line(p, 0, edge, W, edge, (255, 210, 210), 255 * (1 - o), 3)
        return
    p.fillRect(QRectF(0, 0, W, H), _col((2, 4, 10), 255))
    g = 1 - (1 - min(1.0, k / 0.5)) ** 4
    ready = k > 0.62
    main = RED if ready else CYAN
    for i in range(70):
        a = i * 2.39996
        d = 270 + (1 - (t * (0.5 + i % 5 * 0.12) + i * 0.137) % 1.0) * W * 0.4
        _line(p, cx + d * math.cos(a), cy + d * math.sin(a), cx + (d + 26) * math.cos(a), cy + (d + 26) * math.sin(a), main, 110, 1.5)
    for i, (r, n, span, w) in enumerate(((96, 3, 80, 6), (132, 36, 4, 8), (172, 4, 55, 3), (214, 2, 130, 2), (250, 72, 1.5, 12))):
        c = GOLD if i == 2 else main
        _spin(p, cx, cy, t * (240 - 80 * i) * (1 if i % 2 else -1), _sprite(("b", i, c), r, ((r, n, span, c, w),)), g + (1 - g) * (2.5 + i * 0.3))
    for turn, c in ((t * 2, main), (-t * 2 + math.pi, GOLD)):
        _pen(p, c, 230, 2)
        p.drawPolygon(_poly(cx, cy, 80 * g, 3, turn - math.pi / 2))
    if ready:
        s = (k - 0.62) / 0.2
        _ring(p, cx, cy, 100 + s * W * 0.55, 0, 360, RED, 220 * (1 - s), 8 * (1 - s) + 1)
    name = "J.A.R.V.I.S"
    done = int(k / 0.55 * len(name))
    shown = "".join(ch if i < done or ch == "." else random.choice("#$%&01<>") for i, ch in enumerate(name))
    for dx, c, a in ((-4, RED, 150), (4, CYAN, 150), (0, (255, 255, 255), 255)):
        _text(p, dx, cy - 30, W, 60, shown, 36, c, a * g, gap=10)
    _text(p, 0, cy + 282, W, 26, "◢◤  SYSTEMS ARMED — WELCOME BACK, SIR  ◥◣" if ready else f"INITIALIZING  {int(k / 0.62 * 100):02d}%", 13, main, 255, gap=5)
    for i in range(40):
        p.fillRect(QRectF(cx - 240 + i * 12, cy + 316, 9, 6), _col(main, 255 if i < k / 0.62 * 40 else 40))
    logs = ("ARC REACTOR ........ STABLE", "NEURAL LINK ........ SYNCED", "OPTICS ............. CALIBRATED",
            "GESTURE CORE ....... ARMED", "FILE VAULT ......... UNLOCKED", "HAND SPACE ......... ONLINE")
    for i, line in enumerate(logs[: int(k / 0.1)]):
        _text(p, 40, H - 190 + i * 24, 480, 20, "> " + line, 10, CYAN, 220, LEFT)
    _corners(p, 24, 24, W - 24, H - 24, 110 * g, main, 255, 4)


#by ASDcuber
