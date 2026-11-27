# -*- coding: utf-8 -*-
"""OCR 引擎：优先使用 Windows 系统自带 OCR（Windows.Media.Ocr），
不可用时回退到 RapidOCR（需 pip install rapidocr-onnxruntime）。"""
import asyncio
import io
import re

from PIL import Image

# ---------------- Windows 内置 OCR ----------------
try:
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    from winrt.windows.globalization import Language

    HAS_WINOCR = True
except Exception:  # pragma: no cover
    HAS_WINOCR = False

HAS_RAPID = False
try:  # 可选回退引擎
    from rapidocr_onnxruntime import RapidOCR  # noqa: F401

    HAS_RAPID = True
except Exception:
    HAS_RAPID = False


class OcrError(Exception):
    pass


CJK_RANGE = r"\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\uf900-\ufaff"


def _is_cjk(ch: str) -> bool:
    return bool(re.match(rf"[{CJK_RANGE}]", ch))


_SENT_END = "。！？!?；;：:.,，、…"


# ---------------- 图像预处理 ----------------
def _prepare(img: Image.Image, min_width: int = 900) -> Image.Image:
    """小幅放大小字号文本，提升识别率。"""
    img = img.convert("RGB")
    w, h = img.size
    if w < min_width and w > 0:
        scale = min(2.6, max(1.0, min_width / float(w)))
        if scale > 1.05:
            img = img.resize((int(w * scale), int(h * scale)), Image.BICUBIC)
    return img


# ---------------- 文本重组 ----------------
def _clean_cjk_spaces(text: str) -> str:
    text = re.sub(rf"(?<=[{CJK_RANGE}])[ \t]+(?=[{CJK_RANGE}])", "", text)
    text = re.sub(rf"(?<=[{CJK_RANGE}])[ \t]+(?=[，。！？；：、）】》」』”’])", "", text)
    text = re.sub(rf"(?<=[（【《「『“‘])[ \t]+(?=[{CJK_RANGE}])", "", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _join_row(parts):
    out = ""
    for t in parts:
        t = t.strip()
        if not t:
            continue
        if not out:
            out = t
            continue
        if _is_cjk(out[-1]) and _is_cjk(t[0]):
            out += t
        else:
            out += " " + t
    return out


def _lines_to_text(lines, region_width: float):
    """lines: [(x0, y0, y1, x1, text, line_height)] -> 段落化文本"""
    if not lines:
        return ""
    lines.sort(key=lambda L: (L[1] + L[2]) / 2.0)
    heights = sorted(L[5] for L in lines) or [16]
    lh = heights[len(heights) // 2]

    rows = []
    for L in lines:
        cy = (L[1] + L[2]) / 2.0
        if rows and abs(cy - rows[-1]["cy"]) <= max(6.0, lh * 0.55):
            row = rows[-1]
            row["items"].append(L)
            row["cy"] = (row["cy"] * (len(row["items"]) - 1) + cy) / len(row["items"])
            row["y0"] = min(row["y0"], L[1])
            row["y1"] = max(row["y1"], L[2])
            row["x1"] = max(row["x1"], L[3])
        else:
            rows.append({"cy": cy, "y0": L[1], "y1": L[2], "x1": L[3], "items": [L]})

    out = []
    prev = None
    for row in rows:
        row["items"].sort(key=lambda L: L[0])
        text = _join_row([L[4] for L in row["items"]])
        if not text:
            continue
        if prev is not None:
            gap = row["y0"] - prev["y1"]
            wrapped = prev["x1"] >= region_width * 0.80
            prev_text = out[-1] if out else ""
            soft_end = not (prev_text and prev_text[-1] in _SENT_END)
            if gap <= lh * 0.85 and wrapped and soft_end:
                if prev_text and _is_cjk(prev_text[-1]) and _is_cjk(text[0]):
                    out[-1] = prev_text + text
                elif prev_text.endswith("-"):
                    out[-1] = prev_text[:-1] + text
                else:
                    out[-1] = prev_text + " " + text
            else:
                out.append(text)
        else:
            out.append(text)
        prev = row

    return _clean_cjk_spaces("\n".join(out))


# ---------------- Windows OCR 实现 ----------------
_win_engines = {}


def _get_win_engine():
    if not HAS_WINOCR:
        return None, None
    try:
        tags = [l.language_tag for l in OcrEngine.available_recognizer_languages]
    except Exception:
        tags = []
    order = ["zh-Hans-CN", "zh-Hans", "zh-CN"]
    if not tags:
        eng = OcrEngine.try_create_from_user_profile_languages()
        return eng, "system"
    tag = next((t for t in order if t in tags), tags[0])
    if tag not in _win_engines:
        try:
            _win_engines[tag] = OcrEngine.try_create_from_language(Language(tag))
        except Exception:
            _win_engines[tag] = None
    return _win_engines[tag], tag


async def _win_recognize(engine, img: Image.Image):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    data = buf.getvalue()

    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream.get_output_stream_at(0))
    writer.write_bytes(data)
    await writer.store_async()
    await writer.flush_async()
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    return await engine.recognize_async(bitmap)


def _win_ocr(img: Image.Image, region_width: float):
    engine, tag = _get_win_engine()
    if engine is None:
        raise OcrError("系统 OCR 引擎不可用")
    result = asyncio.run(_win_recognize(engine, img))
    lines = []
    for line in result.lines:
        words = list(line.words)
        if words:
            x0 = min(w.bounding_rect.x for w in words)
            y0 = min(w.bounding_rect.y for w in words)
            x1 = max(w.bounding_rect.x + w.bounding_rect.width for w in words)
            y1 = max(w.bounding_rect.y + w.bounding_rect.height for w in words)
            lh = max(1.0, max(w.bounding_rect.height for w in words))
        else:
            x0 = y0 = x1 = y1 = 0.0
            lh = 16.0
        text = line.text or ""
        if not text.strip():
            continue
        lines.append((x0, y0, y1, x1, text, lh))
    text = _lines_to_text(lines, region_width)
    if not text and getattr(result, "text", ""):
        text = _clean_cjk_spaces(result.text)
    return text, "系统OCR"


# ---------------- RapidOCR 回退 ----------------
_rapid = None


def _get_rapid():
    global _rapid
    if _rapid is None:
        from rapidocr_onnxruntime import RapidOCR

        _rapid = RapidOCR()
    return _rapid


def _rapid_ocr(img: Image.Image, region_width: float):
    if not HAS_RAPID:
        raise OcrError("RapidOCR 未安装")
    import numpy as np

    res, _ = _get_rapid()(np.array(img))
    if not res:
        return "", "RapidOCR"
    lines = []
    for box, txt, _score in res:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        lines.append((min(xs), min(ys), max(ys), max(xs), txt, max(ys) - min(ys)))
    return _lines_to_text(lines, region_width), "RapidOCR"


# ---------------- 对外接口 ----------------
def recognize(img: Image.Image, engine: str = "auto"):
    """识别文字，返回 (文本, 引擎标识)
    engine: auto(精准优先) | accurate(RapidOCR) | fast(Windows 内置)"""
    if img is None or img.width < 2 or img.height < 2:
        raise OcrError("选区太小")

    if engine == "fast":
        order = ["win", "rapid"]
    elif engine == "accurate":
        order = ["rapid", "win"]
    else:
        order = ["rapid", "win"] if HAS_RAPID else ["win", "rapid"]

    last_err = None
    for name in order:
        try:
            if name == "rapid" and HAS_RAPID:
                prepared = _prepare(img, min_width=700)
                return _rapid_ocr(prepared, float(prepared.width))
            if name == "win" and HAS_WINOCR:
                prepared = _prepare(img, min_width=900)
                return _win_ocr(prepared, float(prepared.width))
        except Exception as e:
            last_err = e

    if not HAS_WINOCR and not HAS_RAPID:
        raise OcrError("没有可用的 OCR 引擎")
    raise OcrError(f"文字识别失败：{last_err}")


def warmup(engine: str = "auto"):
    """预热引擎，避免首次识别过慢"""
    try:
        if engine in ("fast",):
            _get_win_engine()
            return
        if HAS_RAPID:
            _get_rapid()
        else:
            _get_win_engine()
    except Exception:
        pass


def engine_label(engine: str = "auto") -> str:
    if engine == "fast":
        return "系统 OCR" if HAS_WINOCR else ("RapidOCR" if HAS_RAPID else "不可用")
    if HAS_RAPID:
        return "RapidOCR 精准"
    if HAS_WINOCR:
        return "系统 OCR"
    return "不可用"
