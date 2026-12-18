"""Soft UI sounds: tiny synthesised blips (no audio files), played with a click on buttons and toggles.

Quiet on purpose (about 8 % volume by default) and Windows-only at the moment (winsound); elsewhere it stays silent.
Config: "ui_sounds": false turns it off, "ui_sound_volume": 0.0 - 1.0 changes the loudness. The palette also has a switch.
"""
from __future__ import annotations

import io
import math
import struct
import sys
import threading
import time
import wave

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtWidgets import QAbstractButton

from ui.theme import patch_cfg, read_cfg

_RATE = 22050
_CACHE: dict[str, bytes] = {}
_STATE = {"on": None, "vol": 0.08, "last": 0.0, "filter": None}

# name -> [(frequency Hz, seconds), ...]
_TONES = {
    "click": [(1180, 0.022), (820, 0.030)],
    "toggle": [(660, 0.030), (990, 0.040)],
    "open": [(520, 0.035), (780, 0.045), (1040, 0.050)],
    "error": [(330, 0.060), (240, 0.090)],
}


def _wav(name: str) -> bytes:
    if name in _CACHE:
        return _CACHE[name]
    frames = bytearray()
    for freq, dur in _TONES.get(name, _TONES["click"]):
        n = int(_RATE * dur)
        for i in range(n):
            env = math.sin(math.pi * i / n) ** 1.5                 # soft attack and release, no clicks
            frames += struct.pack("<h", int(32767 * _STATE["vol"] * env * math.sin(2 * math.pi * freq * i / _RATE)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(_RATE)
        f.writeframes(bytes(frames))
    _CACHE[name] = buf.getvalue()
    return _CACHE[name]


def enabled() -> bool:
    if _STATE["on"] is None:
        cfg = read_cfg()
        _STATE["on"] = bool(cfg.get("ui_sounds", True))
        try:
            _STATE["vol"] = max(0.0, min(0.5, float(cfg.get("ui_sound_volume", 0.08))))
        except (TypeError, ValueError):
            pass
    return bool(_STATE["on"]) and sys.platform == "win32"


def set_enabled(on: bool) -> None:
    _STATE["on"] = bool(on)
    patch_cfg(ui_sounds=bool(on))


def play(name: str = "click") -> None:
    now = time.monotonic()
    if not enabled() or now - _STATE["last"] < 0.045:
        return
    _STATE["last"] = now
    try:
        data = _wav(name)
        import winsound
        threading.Thread(target=winsound.PlaySound, args=(data, winsound.SND_MEMORY), daemon=True).start()
    except Exception:                                                  # noqa: BLE001 - a missing sound must never matter
        pass


class _SoundFilter(QObject):
    def eventFilter(self, o, ev):
        t = ev.type()
        if t == QEvent.Type.MouseButtonRelease:
            if isinstance(o, QAbstractButton) and o.isEnabled() and o.rect().contains(ev.position().toPoint()):
                play("toggle" if o.isCheckable() else "click")
        elif t == QEvent.Type.MouseButtonPress and type(o).__name__ == "Toggle":
            play("toggle")
        return False


def install(app) -> None:
    if _STATE["filter"] is None:
        _STATE["filter"] = _SoundFilter(app)
        app.installEventFilter(_STATE["filter"])

# by ASDcuber521
