"""Developer Productivity Overlay — Alt+Space pops up a holographic panel: live CPU/RAM/GPU, git, clipboard error explainer.

Big, well-spaced buttons so it can be driven with the hand cursor (pinch = click) as comfortably as with a mouse.
"""
from __future__ import annotations

import math
import threading

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPolygonF, QPen
from PyQt6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                             QVBoxLayout, QWidget)

from core import dev_tools
from ui.theme import C, rgba

W, H = 560, 640
_CUBE = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
_EDGES = [(i, j) for i in range(8) for j in range(i + 1, 8) if sum(a != b for a, b in zip(_CUBE[i], _CUBE[j])) == 1]


def _cut(x, y, w, h, n):
    return QPolygonF([QPointF(x + n, y), QPointF(x + w, y), QPointF(x + w, y + h - n), QPointF(x + w - n, y + h),
                      QPointF(x, y + h), QPointF(x, y + n)])


def _frame_box(p, w, h, op, n=18):
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, QColor(8, 18, 34, int(236 * op)))
    g.setColorAt(1, QColor(3, 6, 14, int(244 * op)))
    p.setBrush(g)
    p.setPen(QPen(QColor(80, 220, 255, int(150 * op)), 1.2))
    p.drawPolygon(_cut(2, 2, w - 4, h - 4, n))
    p.setPen(QPen(QColor(255, 52, 72, int(255 * op)), 3))
    for x, y, sx, sy in ((2, h - 2, 1, -1), (w - 2, 2, -1, 1)):
        p.drawLine(QPointF(x, y), QPointF(x + 34 * sx, y))
        p.drawLine(QPointF(x, y), QPointF(x, y + 22 * sy))


class DevOverlay(QWidget):
    _out_sig = pyqtSignal(str)

    def __init__(self, win):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.win = win
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(W, H)
        self.stats = {"cpu": 0.0, "ram": 0.0, "gpu": None, "ram_used_gb": 0.0, "ram_total_gb": 0.0}
        self.branch, self.dirty = "", 0
        self._phase = 0.0
        self._drag = None
        self._build()
        self._out_sig.connect(self._show_out)
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._frame)
        self._poll = QTimer(self)
        self._poll.timeout.connect(self._refresh)

    # ── layout ───────────────────────────────────────────────────────────────────
    def _btn(self, text: str, slot, accent: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setMinimumHeight(40)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        col = C.PRI if accent else C.BORDER_B
        col = "#ff3448" if accent else C.PRI
        b.setStyleSheet(
            f"QPushButton{{background:{rgba(col, .10)};color:{C.TEXT};border:1px solid {rgba(col, .45)};"
            f"border-left:3px solid {col};border-radius:3px;font-family:Consolas;font-weight:700;padding:0 8px;}}"
            f"QPushButton:hover{{background:{rgba(col, .30)};border-color:{col};}}"
            f"QPushButton:pressed{{background:{rgba(col, .55)};}}")
        b.clicked.connect(slot)
        return b

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.addSpacing(70)                       # room for the rotating hologram
        titles = QVBoxLayout()
        t = QLabel("J.A.R.V.I.S  //  DEV CORE")
        t.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        t.setStyleSheet(f"color:{C.PRI};letter-spacing:3px;background:transparent;")
        self.repo_lbl = QLabel("")
        self.repo_lbl.setStyleSheet(f"color:{C.TEXT_MED};background:transparent;")
        titles.addWidget(t)
        titles.addWidget(self.repo_lbl)
        head.addLayout(titles, 1)
        close = self._btn("✕", self.hide)
        close.setFixedSize(40, 40)
        head.addWidget(close)
        lay.addLayout(head)

        lay.addSpacing(86)                        # gauges are painted in this band

        row = QHBoxLayout()
        row.addWidget(self._btn("Repo…", self._pick_repo))
        row.addWidget(self._btn("Status", lambda: self._git("status"), True))
        row.addWidget(self._btn("Diff", lambda: self._git("diff")))
        row.addWidget(self._btn("Log", lambda: self._git("log")))
        lay.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self._btn("Fetch", lambda: self._git("fetch")))
        row.addWidget(self._btn("Pull", lambda: self._git("pull", confirm=True)))
        row.addWidget(self._btn("Push", lambda: self._git("push", confirm=True)))
        row.addWidget(self._btn("Stash", lambda: self._git("stash", confirm=True)))
        lay.addLayout(row)

        row = QHBoxLayout()
        self.msg = QLineEdit()
        self.msg.setPlaceholderText("commit message…")
        self.msg.setMinimumHeight(40)
        self.msg.setStyleSheet(f"QLineEdit{{background:{rgba(C.BG, .6)};color:{C.TEXT};border:1px solid {C.BORDER_B};"
                               f"border-radius:10px;padding:0 10px;}}")
        self.msg.returnPressed.connect(self._commit)
        row.addWidget(self.msg, 1)
        row.addWidget(self._btn("Commit all", self._commit))
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(self._btn("🧠 Explain clipboard error", lambda: self._ask("error"), True))
        row.addWidget(self._btn("🔍 Review clipboard code", lambda: self._ask("code")))
        row.addWidget(self._btn("⧉ Copy", lambda: QGuiApplication.clipboard().setText(self.out.toPlainText())))
        lay.addLayout(row)

        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setFont(QFont("Consolas", 9))
        self.out.setStyleSheet(f"QPlainTextEdit{{background:{rgba(C.BG, .72)};color:{C.GREEN};border:1px solid {C.BORDER};"
                               f"border-radius:10px;padding:8px;}}")
        self.out.setPlainText("Ready. Esc or ✕ closes · Alt+Space toggles.")
        lay.addWidget(self.out, 1)

    # ── lifecycle ────────────────────────────────────────────────────────────────
    def show_overlay(self):
        scr = (QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(scr.center().x() - W // 2, scr.center().y() - H // 2)
        self._refresh()
        self.show()
        self.raise_()
        self.activateWindow()
        from ui.combat import blur, reveal
        blur(self)
        reveal(self, 18)
        self._anim.start(40)
        self._poll.start(1000)

    def hide(self):                               # noqa: A003
        self._anim.stop()
        self._poll.stop()
        super().hide()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)

    # ── data ─────────────────────────────────────────────────────────────────────
    def _refresh(self):
        self.stats = dev_tools.system_stats()
        repo = dev_tools.get_repo()
        self.repo_lbl.setText(f"{repo.name}" if repo else "no repository — press Repo…")
        threading.Thread(target=self._branch_worker, daemon=True).start()

    def _branch_worker(self):
        try:
            self.branch, self.dirty = dev_tools.branch_info()
        except Exception:
            pass

    def _show_out(self, text: str):
        self.out.setPlainText(text)

    def _run_async(self, fn):
        def work():
            try:
                self._out_sig.emit(fn())
            except Exception as e:
                self._out_sig.emit(f"error: {e}")
        self.out.setPlainText("…")
        threading.Thread(target=work, daemon=True).start()

    def _pick_repo(self):
        start = str(dev_tools.get_repo() or "")
        path = QFileDialog.getExistingDirectory(self, "Choose a git repository", start)
        if path:
            self.out.setPlainText(dev_tools.set_repo(path))
            self._refresh()

    def _confirm(self, what: str) -> bool:
        return QMessageBox.question(self, "Confirm", f"Run “{what}” in {dev_tools.get_repo() or 'the repository'}?") \
            == QMessageBox.StandardButton.Yes

    def _git(self, cmd: str, confirm: bool = False):
        if confirm and not self._confirm("git " + cmd):
            return
        self._run_async(lambda: dev_tools.run_git(cmd))

    def _commit(self):
        msg = self.msg.text().strip()
        if not msg:
            self.out.setPlainText("Type a commit message first.")
            return
        if self._confirm(f"git add -A && git commit -m \"{msg[:40]}\""):
            self.msg.clear()
            self._run_async(lambda: dev_tools.run_git("commit", msg))

    def _ask(self, kind: str):
        text = dev_tools.clipboard_text()
        if not text.strip():
            self.out.setPlainText("The clipboard is empty — copy the error or code first.")
            return
        prompt = ("[DevOverlay] Explain this terminal/compiler error in plain words: the cause and the most likely fix, briefly:\n"
                  if kind == "error" else
                  "[DevOverlay] Review this code snippet: say what it does and name the top issues, briefly:\n") + text
        cb = getattr(self.win, "on_text_command", None)
        if cb is None:
            self.out.setPlainText("Jarvis isn't connected yet.")
            return
        cb(prompt)
        self.out.setPlainText("Sent to Jarvis — listen for the answer.\n\n" + text[:600])

    # ── hologram painting ────────────────────────────────────────────────────────
    def _frame(self):
        self._phase = (self._phase + 0.035) % math.tau
        self.update()

    def _gauge(self, p: QPainter, cx: float, cy: float, label: str, val, sub: str):
        r = 31
        rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
        col = QColor(C.GREEN if (val or 0) < 60 else C.AMBER if val < 85 else C.RED)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in range(24):                                   # segmented dial
            on = val is not None and k < val * 0.24
            p.setPen(QPen(col if on else QColor(80, 220, 255, 40), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawArc(rect, int((225 - k * 11.25) * 16), -8 * 16)
        p.setPen(QPen(QColor(80, 220, 255, 90), 1))
        p.drawEllipse(rect.adjusted(8, 8, -8, -8))
        p.setPen(QColor(C.TEXT))
        f = QFont("Segoe UI", 11, QFont.Weight.Bold)
        p.setFont(f)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "—" if val is None else f"{val:.0f}")
        f.setPointSize(8)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(C.PRI))
        p.drawText(QRectF(cx - 45, cy + r - 6, 90, 16), Qt.AlignmentFlag.AlignCenter, label)
        p.setPen(QColor(C.TEXT_DIM))
        p.drawText(QRectF(cx - 45, cy + r + 8, 90, 14), Qt.AlignmentFlag.AlignCenter, sub)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _frame_box(p, W, H, 0.62)
        p.setPen(QPen(QColor(80, 220, 255, 12), 1))
        for y in range(8, H, 4):
            p.drawLine(8, y, W - 8, y)
        cx, cy, a = 54.0, 50.0, self._phase                   # arc reactor
        p.setBrush(Qt.BrushStyle.NoBrush)
        for r, turn, n, span, col in ((31, 1, 3, 80, "#50dcff"), (24, -2, 8, 24, "#ff3448"), (16, 3, 2, 120, "#ffb432")):
            p.setPen(QPen(QColor(col), 3))
            for k in range(n):
                deg = math.degrees(a * turn) + k * 360 / n
                p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), int(deg % 360 * 16), span * 16)
        p.setPen(QPen(QColor("#ffffff"), 1.5))
        p.drawPolygon(QPolygonF([QPointF(cx + 9 * math.cos(a + i * math.tau / 3), cy + 9 * math.sin(a + i * math.tau / 3))
                                 for i in range(3)]))

        # gauges + branch line
        s_ = self.stats
        y0 = 148
        self._gauge(p, 90, y0, "CPU", s_["cpu"], "")
        self._gauge(p, 280, y0, "RAM", s_["ram"], f"{s_['ram_used_gb']:.1f}/{s_['ram_total_gb']:.0f} GB")
        self._gauge(p, 470, y0, "GPU", s_["gpu"], "" if s_["gpu"] is not None else "n/a")
        if self.branch:
            p.setPen(QColor(C.TEXT_MED))
            p.setFont(QFont("Consolas", 9))
            txt = f"⎇ {self.branch}   {'● ' + str(self.dirty) + ' changed' if self.dirty else '✔ clean'}"
            p.drawText(QRectF(110, 52, W - 180, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)

    # drag by the header
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < 100:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _):
        self._drag = None
