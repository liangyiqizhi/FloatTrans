# -*- coding: utf-8 -*-
"""把 launcher.py 打包成 浮译.exe（双击即启动，无控制台）。

用法：python build_exe.py
产物：同目录下的 浮译.exe
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "浮译"


def main() -> int:
    os.chdir(HERE)
    icon = os.path.join(HERE, "assets", "icon.ico")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",  # 不留控制台窗口
        "--name",
        NAME,
        "--distpath",
        os.path.join(HERE, "build_out"),
        "--workpath",
        os.path.join(HERE, "build_tmp"),
        "--specpath",
        os.path.join(HERE, "build_tmp"),
    ]
    if os.path.isfile(icon):
        cmd += ["--icon", icon]
    cmd.append(os.path.join(HERE, "launcher.py"))

    print("正在打包……")
    rc = subprocess.call(cmd)
    if rc != 0:
        print("打包失败，退出码", rc)
        return rc

    built = os.path.join(HERE, "build_out", NAME + ".exe")
    target = os.path.join(HERE, NAME + ".exe")
    shutil.copyfile(built, target)
    shutil.rmtree(os.path.join(HERE, "build_out"), ignore_errors=True)
    shutil.rmtree(os.path.join(HERE, "build_tmp"), ignore_errors=True)
    print("已生成：", target, "%.1f MB" % (os.path.getsize(target) / 1024 / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
