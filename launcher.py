# -*- coding: utf-8 -*-
"""浮译 FloatTrans 的 exe 启动器。

只做三件事：
1. 已经有一个浮译在跑 -> 直接把那个窗口叫到前台，不再开第二个；
2. 找到 pythonw.exe，用它静默启动同目录的 main.py（不留控制台窗口）；
3. 找不到 Python / main.py 时，弹一个能看懂的错误框，而不是双击后毫无反应。

打包：python build_exe.py
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from ctypes import wintypes

APP_NAME = "浮译 FloatTrans"
MAIN_FILE = "main.py"
MUTEX_NAME = "Local\\FloatTrans_SingleInstance_v1"

# 本地覆盖文件（不进仓库）：可写 python=... / appdir=... 两行，
# 用于「exe 放在桌面、程序在别处」或「pythonw 不在 PATH」的场景
LOCAL_CONF = "launcher.local.txt"

DETACHED_PROCESS = 0x00000008
CREATE_NO_WINDOW = 0x08000000

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.FindWindowW.restype = wintypes.HWND


def _msgbox(text: str, title: str = APP_NAME, icon: int = 0x10) -> None:
    _user32.MessageBoxW(None, text, title, icon | 0x40000)


def _here() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _local_conf() -> dict[str, str]:
    """读 exe 旁边的 launcher.local.txt（key=value 形式，可有可无）"""
    out: dict[str, str] = {}
    path = os.path.join(_here(), LOCAL_CONF)
    if not os.path.isfile(path):
        return out
    try:
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if v:
                    out[k.strip().lower()] = v
    except OSError:
        pass
    return out


def app_dir() -> str | None:
    """程序目录：exe 所在目录优先，其次本地配置里指定的目录"""
    cands = [_here(), _local_conf().get("appdir", "")]
    for d in cands:
        if d and os.path.isfile(os.path.join(d, MAIN_FILE)):
            return d
    return None


def find_pythonw() -> str | None:
    """按可靠性从高到低找一个 pythonw.exe"""
    cands: list[str] = []

    # 1) 环境变量 / 本地配置里明确指定的
    cands.append(os.environ.get("FLOATTRANS_PYTHON", ""))
    cands.append(_local_conf().get("python", ""))

    # 2) 程序目录里自带的（便携版部署）
    cands.append(os.path.join(_here(), "pythonw.exe"))

    # 3) 当前解释器旁边（源码方式运行时）
    if not getattr(sys, "frozen", False):
        cands.append(os.path.join(os.path.dirname(sys.executable), "pythonw.exe"))

    # 4) PATH
    which = shutil.which("pythonw.exe") or shutil.which("pythonw")
    if which:
        cands.append(which)

    # 5) 常见安装位置
    for root in (
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python"),
        r"C:\Python313",
        r"C:\Python312",
        r"C:\Python311",
    ):
        try:
            for name in sorted(os.listdir(root), reverse=True):
                cands.append(os.path.join(root, name, "pythonw.exe"))
        except OSError:
            pass

    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def running_window() -> int | None:
    hwnd = _user32.FindWindowW(None, APP_NAME)
    return int(hwnd) if hwnd else None


def focus_window(hwnd: int) -> None:
    """把已有窗口抬到前台（SetForegroundWindow 常被系统拒绝，绕一下）"""
    h = wintypes.HWND(hwnd)
    if _user32.IsIconic(h):
        _user32.ShowWindow(h, 9)  # SW_RESTORE
    else:
        _user32.ShowWindow(h, 5)  # SW_SHOW
    _user32.SetWindowPos(h, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # 临时置顶
    _user32.SetWindowPos(h, -2, 0, 0, 0, 0, 0x0001 | 0x0002)  # 取消置顶
    _user32.SetForegroundWindow(h)


def main() -> int:
    hwnd = running_window()
    if hwnd:
        focus_window(hwnd)
        return 0

    d = app_dir()
    if not d:
        _msgbox(
            "找不到主程序 main.py。\n\n"
            "请把本 exe 放回 浮译 的程序目录（和 main.py 同一层）后再运行。\n"
            "如果 exe 必须放在别处，可以在它旁边建一个 launcher.local.txt，写一行：\n"
            "appdir=程序目录的完整路径"
        )
        return 1

    pyw = find_pythonw()
    if not pyw:
        _msgbox(
            "没有找到 pythonw.exe，无法启动浮译。\n\n"
            "请先安装 Python 3.10 或更高版本（安装时勾选 Add to PATH），\n"
            "然后在程序目录执行：pip install -r requirements.txt"
        )
        return 1

    try:
        subprocess.Popen(
            [pyw, os.path.join(d, MAIN_FILE)],
            cwd=d,
            creationflags=DETACHED_PROCESS | CREATE_NO_WINDOW,
            close_fds=True,
        )
    except OSError as e:
        _msgbox(f"启动失败：{e}\n\n可尝试双击「启动浮译.vbs」排查。")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
