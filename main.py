# -*- coding: utf-8 -*-
"""浮译 FloatTrans —— 屏幕框选翻译悬浮窗
入口：pythonw main.py
"""
import ctypes
import os
import sys
import tempfile
import threading
import traceback

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication, QMessageBox

import config
import hotkey
import ocr_engine
import ui_main

MUTEX_NAME = "Local\\FloatTrans_SingleInstance_v1"

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def _single_instance():
    """同名互斥量，避免重复启动抢占热键；返回句柄，已被占用时返回 None"""
    try:
        handle = _kernel32.CreateMutexW(None, False, MUTEX_NAME)
        err = ctypes.get_last_error()  # 必须紧跟调用读取
        if err == 183:  # ERROR_ALREADY_EXISTS
            return None
        return handle
    except Exception:
        return True


def _install_error_log():
    """把未捕获异常写入临时文件，便于排查（pythonw 无控制台）"""
    path = os.path.join(tempfile.gettempdir(), "FloatTrans_error.log")

    def hook(t, v, tb):
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write("\n===== %s =====\n" % __import__("time").ctime())
                traceback.print_exception(t, v, tb, file=f)
        except Exception:
            pass
        sys.__excepthook__(t, v, tb)

    sys.excepthook = hook
    return path


def main():
    cfg = config.load()
    err_log = _install_error_log()

    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_ID)
    app.setApplicationDisplayName(config.APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(ui_main.make_icon())

    # 加载 Qt 自带中文翻译（右键菜单、标准按钮等）
    try:
        QLocale.setDefault(QLocale(QLocale.Chinese, QLocale.China))
        tr = QTranslator(app)
        path = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
        if tr.load("qtbase_zh_CN", path) or tr.load("qt_zh_CN", path):
            app.installTranslator(tr)
    except Exception:
        pass

    hk = hotkey.HotkeyManager(app)
    win = ui_main.FloatingWindow(cfg, app, hk)  # 内部已连接 hk.triggered
    win.show()

    # 后台预热 OCR 引擎（RapidOCR 首次加载模型约 1~2 秒）
    def _warm():
        try:
            ocr_engine.warmup(cfg.get("ocr_engine", "auto"))
        except Exception:
            pass

    threading.Thread(target=_warm, daemon=True).start()

    if "--demo" in sys.argv:
        from PySide6.QtCore import QTimer

        QTimer.singleShot(1200, win.run_demo)

    code = app.exec()
    if os.environ.get("FLT_SHOT"):
        print("[dbg] app.exec returned", code, "errlog:", err_log, file=sys.stderr, flush=True)
    sys.exit(code)


if __name__ == "__main__":
    _mutex = _single_instance()
    if _mutex is None:
        app = QApplication([])
        QMessageBox.information(None, config.APP_NAME, "浮译已经在运行了，看右下角托盘图标。")
        sys.exit(0)
    main()
