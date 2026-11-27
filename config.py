# -*- coding: utf-8 -*-
"""配置读写：%APPDATA%\\FloatTrans\\config.json"""
import copy
import json
import os
from pathlib import Path

APP_NAME = "浮译 FloatTrans"
APP_ID = "FloatTrans"

CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_ID
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULTS = {
    # 翻译源: youdao(免费无需Key) | mymemory(免费) | llm(OpenAI兼容大模型)
    "provider": "youdao",
    # OCR 引擎: auto(精准优先) | fast(系统内置,极快) | accurate(RapidOCR)
    "ocr_engine": "auto",
    # 目标语言: zh | en | ja | ko
    "target_lang": "zh",
    # 大模型（OpenAI 兼容）
    "llm_base_url": "https://api.deepseek.com/v1",
    "llm_api_key": "",
    "llm_model": "deepseek-chat",
    # 交互
    "hotkey_enabled": True,
    "hotkey": "alt+shift+a",
    "always_on_top": True,
    "auto_ocr_lang": True,      # 自动使用系统中文OCR（可识别中英混排）
    # 外观
    "font_size": 15,
    "source_font_size": 11,
    "window": {"x": None, "y": None, "w": 440, "h": 360},
}

TARGET_LANGS = [
    ("zh", "中文"),
    ("en", "English"),
    ("ja", "日本語"),
    ("ko", "한국어"),
]


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    try:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = _deep_merge(cfg, json.load(f))
    except Exception:
        pass
    return cfg


def save(cfg: dict) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_PATH.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_PATH)
    except Exception:
        pass


def target_lang_name(code: str) -> str:
    for k, v in TARGET_LANGS:
        if k == code:
            return v
    return "中文"
