from __future__ import annotations
import builtins
import re
import sys
import threading
import time
from collections import deque
_PREFIXES=("✅","❌","⚠️","✨","🤖","🔔","📱","🌐","⚙️","🔒","🧹","🟢","🔴","⏳")
def style_terminal_text(message):
    text=str(message); trimmed=text.lstrip()
    if not trimmed or any(trimmed.startswith(p) for p in _PREFIXES):return text
    lowered=trimmed.lower()
    if any(w in lowered for w in ("traceback","exception","error","failed","failure","unauthorized","offline","not connected","disconnected","not linked","no phone","refused","timeout")):prefix="❌"
    elif any(w in lowered for w in ("warning","warn:","deprecated","retrying")):prefix="⚠️"
    elif any(w in lowered for w in ("connected","ready","success","completed","complete","saved","started","online","listening")):prefix="✅"
    else:prefix="✨"
    return f"{text[:len(text)-len(trimmed)]}{prefix} {trimmed}"
def install_terminal_styling():
    original=builtins.print
    if getattr(original,"_jarvis_terminal_styled",False):return
    def styled_print(*args,**kwargs):
        if set(kwargs)-{"sep","end","file","flush"}:return original(*args,**kwargs)
        sep=kwargs.get("sep"," ");end=kwargs.get("end","\n");file=kwargs.get("file",None);stream=sys.stdout if file is None else file
        if not args or stream not in (sys.stdout,sys.stderr) or end not in (None,"\n") or (sep is not None and not isinstance(sep,str)):
            return original(*args,**kwargs)
        message=(" " if sep is None else sep).join(str(arg) for arg in args)
        try:return original(style_terminal_text(message),end=end,file=file,flush=kwargs.get("flush",False))
        except UnicodeEncodeError:return original(*args,**kwargs)
    styled_print._jarvis_terminal_styled=True;styled_print._jarvis_original_print=original;builtins.print=styled_print



# ── log bus: every console line is also kept here, so the UI "Logs" page can show it coloured and filterable ───────────
_LOG: deque = deque(maxlen=2000)                 # (time, level, tag, text)
_LISTENERS: list = []
_TAG = re.compile(r"\[([A-Za-z0-9 _.\-]{2,18})\]")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def level_of(text: str) -> str:
    t = text.lstrip()
    low = t.lower()
    head = t[:14]                                      # the console styling puts its icon (✨ ❌ ✅ …) at the start
    if any(x in head for x in ("❌", "🔴")) or "traceback" in low or "error" in low[:60] or "failed" in low[:80]:
        return "err"
    if any(x in head for x in ("⚠", "⏳")) or "warning" in low[:40]:
        return "warn"
    if any(x in head for x in ("✅", "🟢", "💾")):
        return "ok"
    return "info"


def record(text: str, tag: str = "") -> None:
    """Add a line to the log (from any thread) and tell the listeners."""
    text = _ANSI.sub("", str(text)).rstrip()
    if not text.strip():
        return
    if not tag:
        m = _TAG.search(text)
        tag = m.group(1).strip() if m else "System"
    entry = (time.time(), level_of(text), tag, text)
    _LOG.append(entry)
    for fn in list(_LISTENERS):
        try:
            fn(entry)
        except Exception:                                                  # noqa: BLE001
            pass


def snapshot() -> list:
    return list(_LOG)


def subscribe(fn) -> None:
    if fn not in _LISTENERS:
        _LISTENERS.append(fn)


class _Tee:
    """Wraps sys.stdout / sys.stderr: everything still goes where it went, and every finished line is recorded too."""

    def __init__(self, stream, force_err=False):
        self._s, self._buf, self._lock, self._err = stream, "", threading.Lock(), force_err

    def write(self, data):
        try:
            n = self._s.write(data) if self._s is not None else len(data)
        except Exception:                                                  # noqa: BLE001
            n = len(data)
        with self._lock:
            self._buf += str(data)
            *lines, self._buf = self._buf.split("\n")
            self._buf = self._buf[-4000:]
        for ln in lines:
            if ln.strip():
                record(("❌ " + ln) if self._err and level_of(ln) == "info" and ln.lstrip().startswith(("File ", "Traceback")) else ln)
        return n

    def flush(self):
        try:
            if self._s is not None:
                self._s.flush()
        except Exception:                                                  # noqa: BLE001
            pass

    def __getattr__(self, name):
        if self._s is None:
            raise AttributeError(name)
        return getattr(self._s, name)


def install_log_capture():
    if not isinstance(sys.stdout, _Tee):
        sys.stdout = _Tee(sys.stdout)
    if not isinstance(sys.stderr, _Tee):
        sys.stderr = _Tee(sys.stderr, force_err=True)

#by ASDcuber
