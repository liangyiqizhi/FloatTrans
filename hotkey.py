# -*- coding: utf-8 -*-
"""Windows 全局热键（RegisterHotKey + Qt 原生事件过滤）"""
import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

user32 = ctypes.WinDLL("user32", use_last_error=True)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312

_NAME2MOD = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
}

PRESETS = [
    ("alt+shift+a", "Alt + Shift + A"),
    ("ctrl+alt+q", "Ctrl + Alt + Q"),
    ("ctrl+shift+f", "Ctrl + Shift + F"),
    ("ctrl+alt+t", "Ctrl + Alt + T"),
    ("f9", "F9"),
]


def _vk(key: str) -> int:
    key = key.strip().lower()
    if len(key) == 1:
        ch = key.upper()
        if "A" <= ch <= "Z" or "0" <= ch <= "9":
            return ord(ch)
    if key.startswith("f") and key[1:].isdigit():
        n = int(key[1:])
        if 1 <= n <= 24:
            return 0x70 + n - 1
    special = {
        "space": 0x20,
        "enter": 0x0D,
        "tab": 0x09,
        "pause": 0x13,
        "insert": 0x2D,
        "home": 0x24,
        "end": 0x23,
        "printscreen": 0x2C,
    }
    return special.get(key, 0)


def parse_combo(combo: str):
    mods = MOD_NOREPEAT
    vk = 0
    for part in (combo or "").lower().replace(" ", "").split("+"):
        if part in _NAME2MOD:
            mods |= _NAME2MOD[part]
        elif part:
            vk = _vk(part)
    if not vk:
        return 0, 0
    return mods, vk


def combo_label(combo: str) -> str:
    for c, label in PRESETS:
        if c == combo:
            return label
    parts = [p.strip() for p in (combo or "").split("+") if p.strip()]
    pretty = []
    for p in parts:
        pl = p.lower()
        if pl in ("ctrl", "control"):
            pretty.append("Ctrl")
        elif pl == "alt":
            pretty.append("Alt")
        elif pl == "shift":
            pretty.append("Shift")
        elif pl == "win":
            pretty.append("Win")
        else:
            pretty.append(p.upper() if len(p) == 1 else p.capitalize())
    return " + ".join(pretty) or "未设置"


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, hk_id: int, cb):
        super().__init__()
        self._id = hk_id
        self._cb = cb

    def nativeEventFilter(self, eventType, message):
        try:
            if hasattr(eventType, "data"):  # QByteArray
                et = bytes(eventType.data()).decode("utf-8", "ignore")
            elif isinstance(eventType, (bytes, bytearray)):
                et = bytes(eventType).decode("utf-8", "ignore")
            else:
                et = str(eventType)
            if et == "windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and int(msg.wParam) == self._id:
                    self._cb()
                    return True, 0
        except Exception:
            pass
        return False, 0


class HotkeyManager(QObject):
    triggered = Signal()

    def __init__(self, app):
        super().__init__()
        self._app = app
        self._filter = None
        self._hwnd = 0
        self._combo = ""
        self.last_error = ""

    def register(self, hwnd: int, combo: str) -> bool:
        self.unregister()
        mods, vk = parse_combo(combo)
        if not mods or not vk:
            self.last_error = "热键格式无法识别"
            return False
        ok = user32.RegisterHotKey(wintypes.HWND(hwnd), 1, mods, vk)
        if not ok:
            err = ctypes.get_last_error()
            self.last_error = "热键已被其他程序占用" if err == 1409 else f"注册失败({err})"
            return False
        self._hwnd = hwnd
        self._combo = combo
        self._filter = _Filter(1, self.triggered.emit)
        self._app.installNativeEventFilter(self._filter)
        self.last_error = ""
        return True

    def unregister(self):
        if self._hwnd:
            try:
                user32.UnregisterHotKey(wintypes.HWND(self._hwnd), 1)
            except Exception:
                pass
        if self._filter is not None:
            try:
                self._app.removeNativeEventFilter(self._filter)
            except Exception:
                pass
        self._filter = None
        self._hwnd = 0
