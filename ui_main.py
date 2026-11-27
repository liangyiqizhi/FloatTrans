# -*- coding: utf-8 -*-
"""悬浮窗主界面"""
import os
import threading
import time

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
    QTextBlockFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizeGrip,
    QSystemTrayIcon,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QCheckBox,
    QSpinBox,
    QDialogButtonBox,
)

import config as cfgmod
import capture as capmod
import hotkey as hkmod
import ocr_engine
import translator

ACCENT = "#2F6BFF"
PLACEHOLDER = (
    "等待框选…\n\n"
    "把鼠标框在任意屏幕内容上，识别出的文字会自动翻译成目标语言。"
)

QSS = f"""
* {{ font-family: "Microsoft YaHei UI", "Segoe UI"; }}
#card {{
    background: #FFFFFF;
    border: 1px solid #E4E9F2;
    border-radius: 16px;
}}
#header {{ background: transparent; }}
#title {{ color: #16203A; font-size: 13px; font-weight: 600; }}
#subtitle {{ color: #98A2B3; font-size: 11px; }}
QToolButton {{
    border: none; border-radius: 7px; padding: 3px 6px; color: #6B7688; font-size: 13px;
}}
QToolButton:hover {{ background: #EFF3FB; color: #16203A; }}
QToolButton:checked {{ background: #E8EFFF; color: {ACCENT}; }}
#pin:checked {{ background: {ACCENT}; color: #FFFFFF; font-weight: 600; }}
#pin:checked:hover {{ background: #235BE0; color: #FFFFFF; }}
#src {{
    color: #8892A4; font-size: 11px; background: #F6F8FC;
    border: 1px solid #EEF2F8; border-radius: 8px; padding: 7px 9px;
}}
#dst {{
    background: transparent; border: none; color: #16203A;
}}
#status {{ color: #98A2B3; font-size: 11px; }}
#status[level="error"] {{ color: #E5484D; }}
#status[level="ok"] {{ color: #12A150; }}
#capture {{
    background: {ACCENT}; color: white; border: none; border-radius: 9px;
    padding: 7px 14px; font-size: 12px; font-weight: 600;
}}
#capture:hover {{ background: #235BE0; }}
#capture:pressed {{ background: #1C4BC4; }}
#capture:disabled {{ background: #B9C6DE; }}
QComboBox {{
    border: 1px solid #E4E9F2; border-radius: 9px; padding: 4px 8px;
    background: #FFFFFF; color: #3A4557; font-size: 12px; min-width: 64px;
}}
QComboBox:hover {{ border-color: #C9D6F0; }}
QComboBox::drop-down {{ border: none; width: 16px; }}
QComboBox QAbstractItemView {{
    border: 1px solid #E4E9F2; border-radius: 8px; background: white;
    selection-background-color: #E8EFFF; selection-color: #16203A; outline: none;
}}
#ghost {{
    border: 1px solid #E4E9F2; border-radius: 9px; padding: 6px 10px;
    background: #FFFFFF; color: #3A4557; font-size: 12px;
}}
#ghost:hover {{ background: #F6F8FC; border-color: #C9D6F0; }}
#ghost:checked {{ background: #E8EFFF; border-color: {ACCENT}; color: {ACCENT}; }}
#ghost:checked:hover {{ background: #DDE8FF; }}
#input {{
    background: #F8FAFE; border: 1px solid #E4E9F2; border-radius: 10px;
    color: #16203A; padding: 6px 8px; font-size: 13px;
}}
#input:focus {{ background: #FFFFFF; border-color: {ACCENT}; }}
#hint {{ color: #98A2B3; font-size: 11px; }}
#go {{
    background: {ACCENT}; color: white; border: none; border-radius: 8px;
    padding: 5px 14px; font-size: 12px; font-weight: 600;
}}
#go:hover {{ background: #235BE0; }}
#go:pressed {{ background: #1C4BC4; }}
#go:disabled {{ background: #B9C6DE; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #D8DFEC; border-radius: 4px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: #C2CCDE; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


# ---------------- 后台任务 ----------------
class Worker(QThread):
    done = Signal(str, str, str)   # 原文, 译文, 状态描述
    failed = Signal(str)

    def __init__(self, pil_img, target: str, cfg: dict):
        super().__init__()
        self._img = pil_img
        self._target = target
        self._cfg = dict(cfg)

    def run(self):
        t0 = time.time()
        try:
            text, engine = ocr_engine.recognize(
                self._img, self._cfg.get("ocr_engine", "auto")
            )
        except Exception as e:
            self.failed.emit(f"识别失败：{e}")
            return
        if not (text or "").strip():
            self.failed.emit("没有识别到文字，试着框大一点")
            return
        try:
            out, who, cached = translator.translate(text, self._target, self._cfg)
        except Exception as e:
            self.failed.emit(f"{e}｜已识别原文：{text[:40]}…")
            return
        dt = time.time() - t0
        extra = " · 缓存" if cached else ""
        meta = f"{engine} + {who}{extra} · {len(text)} 字 · {dt:.1f}s"
        self.done.emit(text, out, meta)


class ReTranslateWorker(QThread):
    done = Signal(str, str)
    failed = Signal(str)

    def __init__(self, text: str, target: str, cfg: dict):
        super().__init__()
        self._text = text
        self._target = target
        self._cfg = dict(cfg)

    def run(self):
        try:
            out, who, cached = translator.translate(self._text, self._target, self._cfg)
            self.done.emit(out, f"{who} · {len(self._text)} 字")
        except Exception as e:
            self.failed.emit(str(e))


# ---------------- 可拖动标题栏 ----------------
class HeaderBar(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self._win = parent
        self._press = None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = e.globalPosition().toPoint() - self._win.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._press is not None and e.buttons() & Qt.LeftButton:
            self._win.move(e.globalPosition().toPoint() - self._press)

    def mouseReleaseEvent(self, e):
        self._press = None
        self._win.persist_geometry()


# ---------------- 设置 ----------------
class SettingsDialog(QDialog):
    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("浮译 · 设置")
        self.setMinimumWidth(430)
        self.setStyleSheet(
            QSS
            + """
            QDialog { background: #FFFFFF; }
            QLabel { color: #3A4557; font-size: 12px; }
            QLineEdit { border: 1px solid #E4E9F2; border-radius: 8px; padding: 6px 8px;
                        font-size: 12px; color: #16203A; }
            QLineEdit:focus { border-color: """ + ACCENT + """; }
            QSpinBox { border: 1px solid #E4E9F2; border-radius: 8px; padding: 4px 6px; }
            QCheckBox { color: #3A4557; font-size: 12px; }
            QCheckBox::indicator { width: 15px; height: 15px; border-radius: 4px;
                                   border: 1px solid #C9D6F0; background: #FFFFFF; }
            QCheckBox::indicator:checked { background: """ + ACCENT + """; border-color: """ + ACCENT + """; }
            QLineEdit:disabled { background: #F6F8FC; color: #B0B8C7; border-color: #EEF2F8; }
            """
        )

        self.provider = QComboBox()
        for key, label in (
            ("youdao", "有道翻译（免费，推荐）"),
            ("mymemory", "MyMemory（免费备用）"),
            ("llm", "AI 大模型（需 API Key）"),
        ):
            self.provider.addItem(label, key)
        self.provider.setCurrentIndex(
            max(0, self.provider.findData(cfg.get("provider", "youdao")))
        )

        self.base_url = QLineEdit(cfg.get("llm_base_url", ""))
        self.base_url.setPlaceholderText("https://api.deepseek.com/v1")
        self.api_key = QLineEdit(cfg.get("llm_api_key", ""))
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("sk-...")
        self.model = QLineEdit(cfg.get("llm_model", ""))
        self.model.setPlaceholderText("deepseek-chat")
        self.llm_hint = QLabel("兼容 OpenAI 接口的服务都行：DeepSeek、Kimi、通义、本地 Ollama 等。")
        self.llm_hint.setStyleSheet("color:#98A2B3; font-size:11px;")

        self.lang = QComboBox()
        for code, name in cfgmod.TARGET_LANGS:
            self.lang.addItem(name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(cfg.get("target_lang", "zh"))))

        self.ocr_engine = QComboBox()
        self.ocr_engine.addItem("自动（精准优先）", "auto")
        self.ocr_engine.addItem("RapidOCR 精准（离线模型，稍慢）", "accurate")
        self.ocr_engine.addItem("系统 OCR 极速（毫秒级）", "fast")
        if not ocr_engine.HAS_RAPID:
            item = self.ocr_engine.model().item(1)
            if item is not None:
                item.setEnabled(False)
        self.ocr_engine.setCurrentIndex(
            max(0, self.ocr_engine.findData(cfg.get("ocr_engine", "auto")))
        )

        self.hotkey_enabled = QCheckBox("启用全局热键")
        self.hotkey_enabled.setChecked(bool(cfg.get("hotkey_enabled", True)))
        self.hotkey = QComboBox()
        for combo, label in hkmod.PRESETS:
            self.hotkey.addItem(label, combo)
        idx = self.hotkey.findData(cfg.get("hotkey", "ctrl+alt+a"))
        self.hotkey.setCurrentIndex(max(0, idx))

        self.font_size = QSpinBox()
        self.font_size.setRange(10, 28)
        self.font_size.setValue(int(cfg.get("font_size", 15)))

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        form.addRow("翻译源", self.provider)
        form.addRow("接口地址", self.base_url)
        form.addRow("API Key", self.api_key)
        form.addRow("模型名", self.model)
        form.addRow("", self.llm_hint)
        form.addRow("目标语言", self.lang)
        form.addRow("识别引擎", self.ocr_engine)
        form.addRow("全局热键", self.hotkey)
        form.addRow("", self.hotkey_enabled)
        form.addRow("译文字号", self.font_size)

        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setText("保存")
        btns.button(QDialogButtonBox.Cancel).setText("取消")
        btns.button(QDialogButtonBox.Save).setObjectName("capture")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.setSpacing(6)
        title = QLabel("设置")
        title.setStyleSheet("font-size:15px; font-weight:600; color:#16203A;")
        lay.addWidget(title)
        lay.addSpacing(8)
        lay.addLayout(form)
        lay.addSpacing(10)
        lay.addWidget(btns)

        self.provider.currentIndexChanged.connect(self._sync_enabled)
        self._sync_enabled()

    def _sync_enabled(self):
        is_llm = self.provider.currentData() == "llm"
        for w in (self.base_url, self.api_key, self.model):
            w.setEnabled(is_llm)
        self.llm_hint.setVisible(is_llm)

    def apply_to_cfg(self):
        self.cfg["provider"] = self.provider.currentData()
        self.cfg["llm_base_url"] = self.base_url.text().strip()
        self.cfg["llm_api_key"] = self.api_key.text().strip()
        self.cfg["llm_model"] = self.model.text().strip()
        self.cfg["target_lang"] = self.lang.currentData()
        self.cfg["ocr_engine"] = self.ocr_engine.currentData()
        self.cfg["hotkey_enabled"] = self.hotkey_enabled.isChecked()
        self.cfg["hotkey"] = self.hotkey.currentData()
        self.cfg["font_size"] = int(self.font_size.value())


# ---------------- 主悬浮窗 ----------------
class FloatingWindow(QWidget):
    def __init__(self, cfg: dict, app, hotkey_mgr=None):
        super().__init__(
            None,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint,
        )
        self.cfg = cfg
        self.app = app
        self.hk = hotkey_mgr
        self._worker = None
        self._retrans = None
        self._overlay = None
        self._last_src = ""
        self._busy = False
        self._capturing = False
        self._pending_src = ""
        self._pending_from_input = False
        self._hotkey_note = ""
        self._sync_hotkey_err = None
        self._quitting = False
        self._settings_dlg = None
        self._settings_retried = False

        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(cfgmod.APP_NAME)
        self.setStyleSheet(QSS)
        self.setMinimumSize(360, 240)

        if self.hk is not None:
            self.hk.triggered.connect(self.start_capture)

        self._build_ui()
        # 窗口聚焦时的备选快捷键（先创建，_apply_cfg 里会更新按键）
        self._shortcut = QShortcut(QKeySequence(hkmod.combo_label(self.cfg["hotkey"])), self)
        self._shortcut.activated.connect(self.start_capture)
        self._apply_cfg()
        self._restore_geometry()

        self._tray = self._build_tray()
        self._sync_hotkey()
        self.show()

    # ---------- 界面 ----------
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)

        card = QFrame(self)
        card.setObjectName("card")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(26)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(20, 32, 60, 55))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 标题栏
        header = HeaderBar(self)
        header.setObjectName("header")
        header.setFixedHeight(46)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 0, 10, 0)
        hl.setSpacing(8)

        dot = QLabel("●")
        dot.setStyleSheet(f"color:{ACCENT}; font-size:11px;")
        self.title_lbl = QLabel("浮译")
        self.title_lbl.setObjectName("title")
        self.sub_lbl = QLabel("屏幕取词翻译")
        self.sub_lbl.setObjectName("subtitle")

        self.btn_pin = self._tool_btn("顶", "始终置顶", checkable=True)
        self.btn_pin.setObjectName("pin")
        self.btn_pin.toggled.connect(self._on_pin)
        self.btn_set = self._tool_btn("⚙", "设置")
        self.btn_set.clicked.connect(self.open_settings)
        self.btn_min = self._tool_btn("—", "最小化到托盘")
        self.btn_min.clicked.connect(self.hide)
        self.btn_close = self._tool_btn("✕", "退出")
        self.btn_close.clicked.connect(self.quit_app)

        hl.addWidget(dot)
        hl.addWidget(self.title_lbl)
        hl.addWidget(self.sub_lbl)
        hl.addStretch(1)
        hl.addWidget(self.btn_pin)
        hl.addWidget(self.btn_set)
        hl.addWidget(self.btn_min)
        hl.addWidget(self.btn_close)
        root.addWidget(header)

        # 内容区
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(16, 0, 16, 0)
        bl.setSpacing(8)

        # 手动输入区（默认收起）
        self.inp_wrap = QWidget()
        il = QVBoxLayout(self.inp_wrap)
        il.setContentsMargins(0, 2, 0, 0)
        il.setSpacing(6)

        self.inp = QTextEdit()
        self.inp.setObjectName("input")
        self.inp.setAcceptRichText(False)
        self.inp.setFrameShape(QFrame.NoFrame)
        self.inp.setPlaceholderText("输入或粘贴要翻译的文字…")
        self.inp.setMaximumHeight(88)
        self.inp.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        irow = QHBoxLayout()
        irow.setContentsMargins(2, 0, 0, 0)
        irow.setSpacing(8)
        ihint = QLabel("Ctrl + Enter 翻译")
        ihint.setObjectName("hint")
        self.btn_go = QPushButton("翻译")
        self.btn_go.setObjectName("go")
        self.btn_go.setCursor(Qt.PointingHandCursor)
        self.btn_go.clicked.connect(self._translate_input)
        irow.addWidget(ihint)
        irow.addStretch(1)
        irow.addWidget(self.btn_go)

        il.addWidget(self.inp)
        il.addLayout(irow)
        self.inp_wrap.hide()

        # Ctrl+Enter 直接翻译（用事件过滤器，不依赖窗口激活状态）
        self.inp.installEventFilter(self)

        self.src_lbl = QLabel("")
        self.src_lbl.setObjectName("src")
        self.src_lbl.setWordWrap(True)
        self.src_lbl.setMaximumHeight(76)
        self.src_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.src_lbl.hide()

        self.dst = QTextEdit()
        self.dst.setObjectName("dst")
        self.dst.setReadOnly(True)
        self.dst.setFrameShape(QFrame.NoFrame)
        self.dst.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.dst.setPlaceholderText(PLACEHOLDER)

        self.status = QLabel("")
        self.status.setObjectName("status")

        bl.addWidget(self.inp_wrap)
        bl.addWidget(self.src_lbl)
        bl.addWidget(self.dst, 1)
        bl.addWidget(self.status)
        root.addWidget(body, 1)

        # 底部操作
        footer = QWidget()
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(16, 8, 12, 12)
        fl.setSpacing(8)

        self.btn_capture = QPushButton("框选翻译")
        self.btn_capture.setObjectName("capture")
        self.btn_capture.setCursor(Qt.PointingHandCursor)
        self.btn_capture.clicked.connect(self.start_capture)

        self.btn_input = QPushButton("输入翻译")
        self.btn_input.setObjectName("ghost")
        self.btn_input.setCheckable(True)
        self.btn_input.setCursor(Qt.PointingHandCursor)
        self.btn_input.setToolTip("手动输入或粘贴文字进行翻译")
        self.btn_input.toggled.connect(self._toggle_input)

        self.lang_box = QComboBox()
        for code, name in cfgmod.TARGET_LANGS:
            self.lang_box.addItem(name, code)
        self.lang_box.currentIndexChanged.connect(self._on_lang_changed)

        self.btn_copy = QPushButton("复制")
        self.btn_copy.setObjectName("ghost")
        self.btn_copy.setCursor(Qt.PointingHandCursor)
        self.btn_copy.clicked.connect(self.copy_result)

        self.btn_clear = QPushButton("清空")
        self.btn_clear.setObjectName("ghost")
        self.btn_clear.setCursor(Qt.PointingHandCursor)
        self.btn_clear.clicked.connect(self.clear_result)

        fl.addWidget(self.btn_capture)
        fl.addWidget(self.btn_input)
        fl.addWidget(self.lang_box)
        fl.addStretch(1)
        fl.addWidget(self.btn_clear)
        fl.addWidget(self.btn_copy)
        grip = QSizeGrip(footer)
        grip.setFixedSize(14, 14)
        fl.addWidget(grip, 0, Qt.AlignBottom | Qt.AlignRight)
        root.addWidget(footer)

    def _tool_btn(self, text, tip, checkable=False):
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setCursor(Qt.PointingHandCursor)
        b.setCheckable(checkable)
        b.setFixedSize(26, 26)
        return b

    def _build_tray(self):
        icon = make_icon()
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip(cfgmod.APP_NAME)
        menu = QMenu()
        act_show = QAction("显示 / 隐藏悬浮窗", menu)
        act_show.triggered.connect(self._toggle_show)
        act_cap = QAction(f"框选翻译（{hkmod.combo_label(self.cfg['hotkey'])}）", menu)
        act_cap.triggered.connect(self.start_capture)
        act_input = QAction("输入翻译", menu)
        act_input.triggered.connect(self.open_input_mode)
        act_set = QAction("设置", menu)
        act_set.triggered.connect(self.open_settings)
        act_quit = QAction("退出", menu)
        act_quit.triggered.connect(self.quit_app)
        menu.addAction(act_show)
        menu.addAction(act_cap)
        menu.addAction(act_input)
        menu.addSeparator()
        menu.addAction(act_set)
        menu.addAction(act_quit)
        tray.setContextMenu(menu)
        tray.activated.connect(
            lambda r: self._toggle_show() if r == QSystemTrayIcon.Trigger else None
        )
        tray.show()
        self._tray_menu = menu
        return tray

    # ---------- 配置应用 ----------
    def _apply_cfg(self):
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(self.cfg.get("always_on_top", True)))
        self.btn_pin.blockSignals(True)
        self.btn_pin.setChecked(bool(self.cfg.get("always_on_top", True)))
        self.btn_pin.blockSignals(False)

        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(int(self.cfg.get("font_size", 15)))
        self.dst.setFont(f)
        fs = QFont("Microsoft YaHei UI")
        fs.setPixelSize(int(self.cfg.get("source_font_size", 11)))
        self.src_lbl.setFont(fs)

        idx = self.lang_box.findData(self.cfg.get("target_lang", "zh"))
        self.lang_box.blockSignals(True)
        self.lang_box.setCurrentIndex(max(0, idx))
        self.lang_box.blockSignals(False)

        self._sync_hotkey_err = self._sync_hotkey()
        if not self._last_src:
            if self._sync_hotkey_err:
                self._set_status(
                    f"快捷键未生效（{self._sync_hotkey_err}），可点按钮使用", "error"
                )
            elif getattr(self, "_hotkey_note", ""):
                self._set_status(self._hotkey_note, "ok")
            else:
                self._set_status(
                    f"按 {hkmod.combo_label(self.cfg['hotkey'])} 或点击左侧按钮开始", "info"
                )
        if was_visible:
            self.show()

    def _sync_hotkey(self):
        """返回错误描述；成功返回 None。冲突时自动换一个空闲组合。"""
        if getattr(self, "_shortcut", None) is not None:
            self._shortcut.setKey(QKeySequence(hkmod.combo_label(self.cfg["hotkey"])))
        if self.hk is None:
            return None
        if not self.cfg.get("hotkey_enabled", True):
            self.hk.unregister()
            return None

        wanted = self.cfg.get("hotkey", "alt+shift+a")
        if self.hk.register(int(self.winId()), wanted):
            self._hotkey_note = ""
            self._refresh_hotkey_labels()
            return None

        # 被占用：按预设顺序找一个可用的
        for combo, _label in hkmod.PRESETS:
            if combo == wanted:
                continue
            if self.hk.register(int(self.winId()), combo):
                self.cfg["hotkey"] = combo
                cfgmod.save(self.cfg)
                self._hotkey_note = (
                    f"{hkmod.combo_label(wanted)} 已被其它程序占用，已自动改用 "
                    f"{hkmod.combo_label(combo)}"
                )
                if getattr(self, "_shortcut", None) is not None:
                    self._shortcut.setKey(QKeySequence(hkmod.combo_label(combo)))
                self._refresh_hotkey_labels()
                return None

        self._hotkey_note = ""
        return "没有可用快捷键"

    def _refresh_hotkey_labels(self):
        label = hkmod.combo_label(self.cfg["hotkey"])
        self.btn_capture.setToolTip(f"框选屏幕区域并翻译（{label}）")
        menu = getattr(self, "_tray_menu", None)
        if menu is not None and len(menu.actions()) > 1:
            menu.actions()[1].setText(f"框选翻译（{label}）")
        if getattr(self, "_shortcut", None) is not None:
            self._shortcut.setKey(QKeySequence(label))

    def _restore_geometry(self):
        w = self.cfg.get("window") or {}
        width = int(w.get("w") or 440) + 28
        height = int(w.get("h") or 360) + 28
        self.resize(width, height)
        if w.get("x") is None or w.get("y") is None:
            scr = QGuiApplication.primaryScreen().availableGeometry()
            self.move(scr.right() - width - 40, scr.bottom() - height - 80)
        else:
            self.move(int(w["x"]), int(w["y"]))

    def persist_geometry(self):
        self.cfg["window"] = {
            "x": self.x(),
            "y": self.y(),
            "w": max(300, self.width() - 28),
            "h": max(200, self.height() - 28),
        }
        cfgmod.save(self.cfg)

    # ---------- 动作 ----------
    def _on_pin(self, checked):
        self.cfg["always_on_top"] = bool(checked)
        cfgmod.save(self.cfg)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(checked))
        self.show()

    def _toggle_show(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def _set_status(self, text, level="info"):
        self.status.setText(text)
        self.status.setProperty("level", level)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def eventFilter(self, obj, event):
        """输入框内 Ctrl+Enter 触发翻译，Esc 收起输入区"""
        if obj is getattr(self, "inp", None) and event.type() == QEvent.KeyPress:
            key = event.key()
            mods = event.modifiers()
            if key in (Qt.Key_Return, Qt.Key_Enter) and mods & Qt.ControlModifier:
                self._translate_input()
                return True
            if key == Qt.Key_Escape:
                self.btn_input.setChecked(False)
                return True
        return super().eventFilter(obj, event)

    def _toggle_input(self, on):
        """展开/收起手动输入区"""
        self.inp_wrap.setVisible(bool(on))
        self.btn_input.setText("收起输入" if on else "输入翻译")
        self.dst.setPlaceholderText(
            "译文会显示在这里…" if on else PLACEHOLDER
        )
        if not on:
            return
        # 展开后如果窗口太矮，撑到能放下输入框的高度
        self.layout().activate()
        need = self.minimumSizeHint().height()
        if self.height() < need:
            self.resize(self.width(), need)
        self.inp.setFocus()
        cur = self.inp.textCursor()
        cur.movePosition(QTextCursor.End)
        self.inp.setTextCursor(cur)

    def open_input_mode(self):
        """托盘菜单用：显示窗口、展开输入区并聚焦"""
        if not self.isVisible():
            self.show()
        self.raise_()
        self.activateWindow()
        if not self.btn_input.isChecked():
            self.btn_input.setChecked(True)
        else:
            self.inp.setFocus()

    def start_capture(self):
        if self._busy or self._capturing or self._overlay is not None:
            return
        self._capturing = True
        self.persist_geometry()
        self.hide()
        QTimer.singleShot(140, self._do_capture)

    def _do_capture(self):
        try:
            img, vr = capmod.grab_desktop()
        except Exception as e:
            self._capturing = False
            self.show()
            self._set_status(f"截图失败：{e}", "error")
            return
        ov = capmod.CaptureOverlay(img, vr)
        ov.captured.connect(self._on_captured)
        ov.cancelled.connect(self._on_cancel)
        self._overlay = ov
        ov.show()
        ov.raise_()
        # 强制把遮罩拉到前台并拿到键盘焦点，保证 Esc 能取消
        try:
            import ctypes

            ctypes.windll.user32.SetForegroundWindow(int(ov.winId()))
        except Exception:
            pass
        ov.activateWindow()
        ov.setFocus(Qt.OtherFocusReason)

    def _on_cancel(self):
        self._overlay = None
        self._capturing = False
        self.show()
        self.raise_()

    def _on_captured(self, crop, rect):
        self._overlay = None
        self._capturing = False
        self.show()
        self.raise_()
        self._place_near(rect)
        self._run_worker(crop)

    def _place_near(self, sel: QRect):
        scr = QGuiApplication.screenAt(sel.center()) or self.screen()
        avail = scr.availableGeometry()
        g = self.frameGeometry()
        if not g.intersects(sel):
            return
        gap = 14
        candidates = [
            QPoint(sel.right() + gap, sel.top()),
            QPoint(sel.left(), sel.bottom() + gap),
            QPoint(sel.left(), sel.top() - gap - g.height()),
            QPoint(sel.right() + gap, sel.bottom() - g.height()),
        ]
        for p in candidates:
            r = QRect(p, g.size())
            if avail.contains(r):
                self.move(p)
                self.persist_geometry()
                return
        self.move(
            max(avail.left(), min(avail.right() - g.width(), sel.right() + gap)),
            max(avail.top(), min(avail.bottom() - g.height(), sel.bottom() + gap)),
        )
        self.persist_geometry()

    def run_demo(self):
        """自检：用内置样张走完整的识别 + 翻译流程"""
        from PIL import Image, ImageDraw, ImageFont

        img = Image.new("RGB", (860, 300), (255, 255, 255))
        d = ImageDraw.Draw(img)
        try:
            f = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 25)
        except Exception:
            f = ImageFont.load_default()
        lines = [
            "A floating translator that stays on top of every window.",
            "Drag a box over any text on screen and read the meaning",
            "immediately, without switching apps or uploading files.",
        ]
        for i, line in enumerate(lines):
            d.text((24, 28 + i * 44), line, font=f, fill=(22, 28, 40))
        self._run_worker(img)

    def _run_worker(self, crop):
        self._busy = True
        self.btn_capture.setEnabled(False)
        self.btn_capture.setText("识别中…")
        self._set_status("正在识别并翻译…", "info")
        target = self.lang_box.currentData()
        self._worker = Worker(crop, target, self.cfg)
        self._worker.done.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._reset_busy)
        self._worker.start()

    def _reset_busy(self):
        self._busy = False
        self.btn_capture.setEnabled(True)
        self.btn_capture.setText("框选翻译")
        self.btn_go.setEnabled(True)
        self.btn_go.setText("翻译")

    # ---------- 输入翻译 ----------
    def _translate_input(self):
        if self._busy or self._capturing:
            return
        text = self.inp.toPlainText().strip()
        if not text:
            self._set_status("先输入或粘贴要翻译的文字", "error")
            self.inp.setFocus()
            return
        self._start_translate(text, from_input=True)

    def _start_translate(self, text, from_input=False):
        """纯文本翻译：复用语种切换、复制、清空等既有逻辑"""
        self._busy = True
        self._pending_src = text
        self._pending_from_input = bool(from_input)
        self.btn_capture.setEnabled(False)
        self.btn_go.setEnabled(False)
        self.btn_go.setText("翻译中…")
        self._set_status(f"正在翻译 {len(text)} 字…", "info")
        w = ReTranslateWorker(text, self.lang_box.currentData(), self.cfg)
        self._retrans = w
        w.done.connect(self._on_text_done)
        w.failed.connect(self._on_failed)
        w.finished.connect(self._reset_busy)
        w.start()

    def _on_text_done(self, dst, meta):
        self._last_src = self._pending_src
        if self._pending_from_input:
            # 原文就在输入框里，不必再回显
            self.src_lbl.hide()
        else:
            src = self._pending_src
            preview = src if len(src) <= 108 else src[:108].rstrip() + "…"
            self.src_lbl.setText(preview)
            self.src_lbl.show()
        self._set_result_text(dst)
        self._set_status("✓ " + meta, "ok")

    def _on_done(self, src, dst, meta):
        self._last_src = src
        same = dst.strip() == src.strip() or "原文已是目标语言" in meta
        if same:
            self.src_lbl.hide()
        else:
            preview = src if len(src) <= 108 else src[:108].rstrip() + "…"
            self.src_lbl.setText(preview)
            self.src_lbl.show()
        self._set_result_text(dst)
        self._set_status("✓ " + meta.replace("原文已是目标语言", "原文即目标语言，无需翻译"), "ok")
        _debug_shot(self)

    def _set_result_text(self, text):
        self.dst.setPlainText(text)
        try:
            cur = QTextCursor(self.dst.document())
            cur.select(QTextCursor.Document)
            bf = QTextBlockFormat()
            bf.setLineHeight(150.0, QTextBlockFormat.ProportionalHeight)
            cur.mergeBlockFormat(bf)
        except Exception:
            pass

    def _on_failed(self, msg):
        self._set_status(msg, "error")

    def _on_lang_changed(self, _idx):
        target = self.lang_box.currentData()
        self.cfg["target_lang"] = target
        cfgmod.save(self.cfg)
        if self._busy or self._capturing:
            return
        # 输入区开着且有内容时，优先重译输入框里的文字
        typed = self.inp.toPlainText().strip() if self.inp_wrap.isVisible() else ""
        if typed:
            self._start_translate(typed, from_input=True)
            return
        if not self._last_src:
            return
        self._start_translate(self._last_src, from_input=False)

    def copy_result(self):
        text = self.dst.toPlainText().strip()
        if not text:
            self._set_status("还没有可复制的译文", "error")
            return
        self.app.clipboard().setText(text)
        self._set_status("✓ 已复制到剪贴板", "ok")

    def clear_result(self):
        self._last_src = ""
        self._pending_src = ""
        self.src_lbl.clear()
        self.src_lbl.hide()
        self.dst.clear()
        self.inp.clear()
        self._set_status(
            f"按 {hkmod.combo_label(self.cfg['hotkey'])} 或点击左侧按钮开始", "info"
        )

    def open_settings(self):
        """打开设置面板（独立顶层窗口，不用 exec()，也不做模态）。

        这里要防历史踩过的两类坑：
        1) exec() + 子窗口：主窗一隐藏面板跟着消失，嵌套循环还在跑 → 表现为卡死。
        2) Qt 认为面板已可见、Windows 实际把原生窗口藏了 → 之后的 show() 全是空操作，
           点设置看起来「毫无反应」。所以每次点击都用原生接口复核一次可见性，
           不可见就强制显示，必要时丢掉旧面板重建。
        """
        dlg = getattr(self, "_settings_dlg", None)
        if dlg is not None and not self._settings_alive(dlg):
            # C++ 对象已被销毁，丢掉这个失效引用，走下面的新建流程
            self._settings_dlg = None
            dlg = None

        if dlg is None:
            dlg = SettingsDialog(self.cfg, None)
            dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
            dlg.adjustSize()
            dlg.accepted.connect(lambda: self._apply_settings(dlg))
            dlg.finished.connect(lambda _r: self._close_settings(dlg))
            self._settings_dlg = dlg
            # 居中到主窗
            geo = self.frameGeometry()
            dlg.move(geo.center() - dlg.rect().center())

        dlg.show()
        dlg.setVisible(True)
        dlg.raise_()
        dlg.activateWindow()

        # 原生兜底：Qt 侧「已可见」但 Windows 侧是隐藏的，此时 show() 不会做任何事
        if not self._win_visible(dlg):
            try:
                import ctypes

                u = ctypes.windll.user32
                hwnd = int(dlg.winId())
                u.ShowWindow(hwnd, 5)  # SW_SHOW
                u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # 保持置顶
                u.SetForegroundWindow(hwnd)
            except Exception:
                pass
        # 极端情况：重建一次，避免带着坏状态的面板一直「点不动」
        if not self._win_visible(dlg) and not self._settings_retried:
            self._settings_retried = True
            self._close_settings(dlg)
            self._settings_dlg = None
            QTimer.singleShot(0, self.open_settings)
            return
        self._settings_retried = False

    @staticmethod
    def _settings_alive(dlg) -> bool:
        """面板的 C++ 对象是否还在（已 deleteLater 的包装对象访问会抛 RuntimeError）"""
        try:
            dlg.isVisible()
            return True
        except RuntimeError:
            return False

    @staticmethod
    def _win_visible(dlg) -> bool:
        """用 Win32 复核原生窗口是否真的可见（Qt 的 isVisible 会和它失配）"""
        try:
            import ctypes

            wid = dlg.internalWinId()
            if not wid:
                return False
            return bool(ctypes.windll.user32.IsWindowVisible(int(wid)))
        except Exception:
            return True

    def _apply_settings(self, dlg):
        dlg.apply_to_cfg()
        cfgmod.save(self.cfg)
        self._apply_cfg()
        if self._last_src:
            self._on_lang_changed(0)

    def _close_settings(self, dlg):
        if getattr(self, "_settings_dlg", None) is dlg:
            self._settings_dlg = None
        dlg.deleteLater()

    def quit_app(self):
        """退出：先收尾，再请求退出，最后有独立线程兜底强杀，保证点了就退"""
        if self._quitting:
            return
        self._quitting = True

        try:
            self.persist_geometry()
        except Exception:
            pass
        try:
            if self.hk is not None:
                self.hk.unregister()
        except Exception:
            pass
        try:
            tray = getattr(self, "_tray", None)
            if tray is not None:
                tray.hide()
        except Exception:
            pass
        try:
            dlg = getattr(self, "_settings_dlg", None)
            if dlg is not None:
                dlg.close()
        except Exception:
            pass

        self.hide()
        try:
            self.app.quit()
        except Exception:
            pass

        # 兜底：事件循环被阻塞（模态框/工作线程）时也能在 1.5s 内真正结束进程
        timer = threading.Timer(1.5, lambda: os._exit(0))
        timer.daemon = True
        timer.start()

    def closeEvent(self, e):
        e.accept()
        self.quit_app()


def _debug_shot(widget):
    """调试用：把窗口自身渲染成 PNG（FLT_SHOT 指定路径）"""
    import os
    import sys

    path = os.environ.get("FLT_SHOT")
    if not path:
        return
    try:
        widget.grab().save(path)
        scr = QGuiApplication.primaryScreen()
        print(
            f"[dbg] geometry={widget.geometry()} frame={widget.frameGeometry()} "
            f"screen={scr.geometry()} avail={scr.availableGeometry()} "
            f"dpr={scr.devicePixelRatio()} visible={widget.isVisible()}",
            file=sys.stderr,
            flush=True,
        )
    except Exception:
        pass


def make_icon() -> QIcon:
    import os

    ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.ico")
    if os.path.exists(ico):
        return QIcon(ico)
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(ACCENT))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 15, 15)
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(34)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor(255, 255, 255))
    p.drawText(QRect(2, 2, 60, 60), Qt.AlignCenter, "译")
    p.end()
    return QIcon(pm)
