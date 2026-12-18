"""Logs page — everything Jarvis prints to the console, as a coloured, filterable list.

Lines come from core.console (every print / traceback is recorded there). Filter by level (OK / Info / Warning / Error), by
source ([JARVIS], [Blender], [Memory] ...) and by text. A line that contains the path of an image (for example the Blender
preview render) gets a thumbnail under it; click the thumbnail to open the picture.
"""
from __future__ import annotations

import html
import os
import re
import time
from collections import deque

from PyQt6.QtCore import QTimer, QUrl, Qt
from PyQt6.QtGui import QDesktopServices, QFont, QGuiApplication
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QTextBrowser, QVBoxLayout, QWidget

from core import console
from ui.fx import GlassCard, GlowButton
from ui.pages import PageHeader
from ui.theme import C

_IMG = re.compile(r"""([A-Za-z]:[\\/].*?|/[^\s"'<>|*?]+?)\.(png|jpe?g|webp)(?![\w])""", re.I)
_LEVELS = (("ok", "OK"), ("info", "Info"), ("warn", "Warning"), ("err", "Error"))
_MAX_SHOWN = 700


def _color(level: str) -> str:
    return {"ok": C.GREEN, "warn": C.AMBER, "err": C.RED}.get(level, C.TEXT_MED)


def _image_of(text: str) -> str:
    m = _IMG.search(text)
    if not m:
        return ""
    path = (m.group(1) + "." + m.group(2)).strip()
    return path if os.path.isfile(path) else ""


class LogPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._pending: deque = deque()
        self._level_on = {k: True for k, _ in _LEVELS}
        self._counts = {k: 0 for k, _ in _LEVELS}
        self._sources: set[str] = set()
        self._shown = 0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(PageHeader("Logs", "Everything Jarvis does, live. Blender previews show up right under their line."))

        card = GlassCard(radius=22, tint=140)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(8)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self._chips = {}
        for key, label in _LEVELS:
            b = GlowButton(label, "ghost", pill=True)
            b.setCheckable(True)
            b.setChecked(True)
            b.setMinimumHeight(30)
            b.toggled.connect(lambda on, k=key: self._set_level(k, on))
            self._chips[key] = b
            bar.addWidget(b)
        self.source = QComboBox()
        self.source.addItem("All sources")
        self.source.setMinimumWidth(130)
        self.source.currentIndexChanged.connect(lambda _i: self._rerender())
        bar.addWidget(self.source)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the log")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self._rerender())
        bar.addWidget(self.search, 1)
        copy = GlowButton("Copy", "ghost")
        copy.setMinimumHeight(30)
        copy.clicked.connect(self._copy)
        clear = GlowButton("Clear", "ghost")
        clear.setMinimumHeight(30)
        clear.clicked.connect(self._clear)
        bar.addWidget(copy)
        bar.addWidget(clear)
        cl.addLayout(bar)

        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.view.setFont(QFont("Consolas", 10))
        self.view.setStyleSheet("QTextBrowser { background: transparent; border: none; }")
        self.view.document().setDefaultStyleSheet("a { text-decoration: none; }")
        self.view.anchorClicked.connect(lambda u: QDesktopServices.openUrl(u))
        cl.addWidget(self.view, 1)
        lay.addWidget(card, 1)

        console.subscribe(self._pending.append)          # called from any thread; the timer below moves it to the screen
        self._timer = QTimer(self)
        self._timer.setInterval(160)
        self._timer.timeout.connect(self._flush)
        self._timer.start()
        self._rerender()

    # ── filtering ───────────────────────────────────────────────────────────────
    def _set_level(self, key: str, on: bool):
        self._level_on[key] = bool(on)
        self._rerender()

    def _passes(self, entry) -> bool:
        _ts, level, tag, text = entry
        if not self._level_on.get(level, True):
            return False
        src = self.source.currentText()
        if self.source.currentIndex() > 0 and tag != src:
            return False
        q = self.search.text().strip().lower()
        return not q or q in text.lower() or q in tag.lower()

    # ── drawing ─────────────────────────────────────────────────────────────────
    def _row(self, entry) -> str:
        ts, level, tag, text = entry
        clock = time.strftime("%H:%M:%S", time.localtime(ts))
        shown = text.replace(f"[{tag}] ", "", 1) if f"[{tag}] " in text[:20] else text     # the tag has its own column
        body = html.escape(shown).replace("\n", "<br>")
        out = (f'<div style="margin:1px 0;"><span style="color:{C.TEXT_DIM};">{clock}</span> '
               f'<span style="color:{C.PRI_DIM};">[{html.escape(tag)}]</span> '
               f'<span style="color:{_color(level)};">{body}</span></div>')
        img = _image_of(text)
        if img:
            url = QUrl.fromLocalFile(img).toString()
            out += f'<div style="margin:2px 0 8px 64px;"><a href="{url}"><img src="{url}" width="340"></a></div>'
        return out

    def _count(self, entry):
        _ts, level, tag, _t = entry
        self._counts[level] = self._counts.get(level, 0) + 1
        if tag not in self._sources:
            self._sources.add(tag)
            names = sorted(self._sources)
            keep = self.source.currentText()
            self.source.blockSignals(True)
            self.source.clear()
            self.source.addItems(["All sources"] + names)
            self.source.setCurrentText(keep if keep in names else "All sources")
            self.source.blockSignals(False)

    def _refresh_chips(self):
        for key, label in _LEVELS:
            n = self._counts.get(key, 0)
            self._chips[key].setText(f"{label}  {n}" if n else label)

    def _rerender(self):
        entries = console.snapshot()
        self._counts = {k: 0 for k, _ in _LEVELS}
        for e in entries:
            self._count(e)
        self._refresh_chips()
        rows = [e for e in entries if self._passes(e)][-_MAX_SHOWN:]
        self._shown = len(rows)
        self.view.setHtml("".join(self._row(e) for e in rows))
        self._to_end()

    def _flush(self):
        if not self._pending:
            return
        new = []
        while self._pending:
            new.append(self._pending.popleft())
        for e in new:
            self._count(e)
        self._refresh_chips()
        if not self.isVisible():
            return
        show = [e for e in new if self._passes(e)]
        if not show:
            return
        bar = self.view.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 24
        if self._shown + len(show) > _MAX_SHOWN * 1.5:
            return self._rerender()
        for e in show:
            self.view.append(self._row(e))
        self._shown += len(show)
        if at_end:
            self._to_end()

    def _to_end(self):
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def showEvent(self, e):
        super().showEvent(e)
        self._rerender()

    def _copy(self):
        lines = [f"{time.strftime('%H:%M:%S', time.localtime(ts))} {text}" for ts, lv, tag, text in console.snapshot()
                 if self._passes((ts, lv, tag, text))]
        QGuiApplication.clipboard().setText("\n".join(lines))

    def _clear(self):
        console._LOG.clear()
        self._rerender()
