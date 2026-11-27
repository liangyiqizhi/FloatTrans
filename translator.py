# -*- coding: utf-8 -*-
"""翻译服务：有道免费接口 / MyMemory / OpenAI 兼容大模型"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)

PROVIDER_NAMES = {
    "youdao": "有道翻译",
    "mymemory": "MyMemory",
    "llm": "AI 大模型",
}

LANG_NAME = {"zh": "简体中文", "en": "英文", "ja": "日文", "ko": "韩文"}

_LANG_LABEL = {"zh": "中文", "en": "英语", "ja": "日语", "ko": "韩语"}

_cache = {}


class TranslateError(Exception):
    pass


def _post(url, data: dict, timeout=15):
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": UA,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def detect_lang(text: str) -> str:
    for ch in text:
        o = ord(ch)
        if 0x3040 <= o <= 0x30FF:
            return "ja"
        if 0xAC00 <= o <= 0xD7AF:
            return "ko"
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh"
    return "en"


# ---------------- 有道（免费 AIDEMO 接口） ----------------
_YD_TO = {"zh": "zh-CHS", "en": "en", "ja": "ja", "ko": "ko"}


def _youdao(text: str, target: str) -> str:
    d = _post(
        "https://aidemo.youdao.com/trans",
        {"q": text, "from": "Auto", "to": _YD_TO.get(target, "zh-CHS")},
    )
    if str(d.get("errorCode", "0")) != "0":
        raise TranslateError(f"有道返回错误码 {d.get('errorCode')}")
    parts = d.get("translation") or []
    if isinstance(parts, list):
        out = "\n".join(str(p) for p in parts if str(p).strip())
    else:
        out = str(parts)
    if not out.strip():
        raise TranslateError("有道未返回译文")
    return out


# ---------------- MyMemory（免费） ----------------
_MM_SRC = {"zh": "zh-CN", "en": "en-GB", "ja": "ja-JP", "ko": "ko-KR"}
_MM_TGT = {"zh": "zh-CN", "en": "en-GB", "ja": "ja-JP", "ko": "ko-KR"}


def _mymemory(text: str, target: str) -> str:
    src = detect_lang(text)
    if src == target:
        src = "en" if target != "en" else "zh"
    pair = f"{_MM_SRC.get(src, 'en')}|{_MM_TGT.get(target, 'zh-CN')}"
    url = (
        "https://api.mymemory.translated.net/get?q="
        + urllib.parse.quote(text)
        + "&langpair="
        + urllib.parse.quote(pair)
    )
    d = _get(url)
    out = str((d.get("responseData") or {}).get("translatedText") or "")
    if not out.strip() or "MYMEMORY WARNING" in out.upper():
        raise TranslateError("MyMemory 额度用尽或未返回译文")
    return out


# ---------------- OpenAI 兼容大模型 ----------------
def _llm(text: str, target: str, cfg: dict) -> str:
    key = (cfg.get("llm_api_key") or "").strip()
    if not key:
        raise TranslateError("请先在设置里填写大模型 API Key")
    base = (cfg.get("llm_base_url") or "https://api.deepseek.com/v1").strip().rstrip("/")
    url = base + "/chat/completions"
    tname = LANG_NAME.get(target, "简体中文")
    payload = {
        "model": (cfg.get("llm_model") or "deepseek-chat").strip(),
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是一个精准的屏幕文字翻译引擎。把用户提供的文本翻译成"
                    f"{tname}。要求：只输出译文本身，不要解释、不要加引号、"
                    "不要输出原文，保留原文的换行与条目结构；专有名词保持通用译法。"
                ),
            },
            {"role": "user", "content": text},
        ],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": UA,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            pass
        raise TranslateError(f"大模型接口 {e.code}：{detail or e.reason}")
    try:
        out = d["choices"][0]["message"]["content"]
    except Exception:
        raise TranslateError("大模型返回格式异常")
    return str(out).strip()


# ---------------- 单块翻译（带服务商回退） ----------------
def _translate_block(text: str, target: str, cfg: dict):
    provider = cfg.get("provider") or "youdao"
    key = (provider, target, text)
    if key in _cache:
        return _cache[key], PROVIDER_NAMES.get(provider, provider), True

    order = [provider] + [p for p in ("youdao", "mymemory") if p != provider]
    if provider == "llm" and not (cfg.get("llm_api_key") or "").strip():
        order = ["youdao", "mymemory"]

    errors = []
    for p in order:
        try:
            if p == "youdao":
                out = _youdao(text, target)
            elif p == "mymemory":
                out = _mymemory(text, target)
            elif p == "llm":
                out = _llm(text, target, cfg)
            else:
                continue
            if not out.strip():
                raise TranslateError("译文为空")
            _cache[key] = out
            if len(_cache) > 300:
                _cache.pop(next(iter(_cache)))
            return out, PROVIDER_NAMES.get(p, p), False
        except Exception as e:
            errors.append(f"{PROVIDER_NAMES.get(p, p)}：{e}")

    raise TranslateError("翻译失败 · " + " / ".join(errors))


# ---------------- 对外接口 ----------------
def translate(text: str, target: str, cfg: dict):
    """按行判断语种，只翻译与目标语言不同的连续片段。
    返回 (译文, 服务商说明, 是否命中缓存)"""
    text = (text or "").strip()
    if not text:
        raise TranslateError("没有可翻译的文字")

    lines = text.split("\n")
    need = [bool(l.strip()) and detect_lang(l) != target for l in lines]

    if not any(need):
        return text, "原文已是目标语言", False

    # 单语种文本：整段送翻译，保留上下文
    if all(need[i] or not lines[i].strip() for i in range(len(lines))):
        return _translate_block(text, target, cfg)

    # 混排文本：连续需要翻译的行合并成一块
    parts, who, cached = [], "翻译", True
    i = 0
    while i < len(lines):
        if need[i]:
            j = i
            while j + 1 < len(lines) and need[j + 1]:
                j += 1
            block = "\n".join(lines[i : j + 1])
            out, w, c = _translate_block(block, target, cfg)
            parts.append(out)
            if not c:
                cached = False
            who = w
            i = j + 1
        else:
            parts.append(lines[i])
            i += 1
    return "\n".join(p for p in parts if p is not None), who, cached
