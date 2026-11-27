# -*- coding: utf-8 -*-
"""全屏框选遮罩：冻结桌面截图，拖拽选择区域"""
from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import QWidget

ACCENT = QColor(47, 107, 255)


def grab_desktop():
    """抓取整个虚拟桌面（含多显示器），返回 (PIL.Image, 逻辑坐标 QRect)"""
    from PIL import ImageGrab

    vr = QRect()
    for s in QGuiApplication.screens():
        vr = vr.united(s.geometry())
    img = ImageGrab.grab(all_screens=True)
    return img, vr


def to_image_box(sel: QRect, vr: QRect, img_w: int, img_h: int):
    sx = img_w / float(max(1, vr.width()))
    sy = img_h / float(max(1, vr.height()))
    x0 = (sel.left() - vr.left()) * sx
    y0 = (sel.top() - vr.top()) * sy
    x1 = (sel.left() - vr.left() + sel.width()) * sx
    y1 = (sel.top() - vr.top() + sel.height()) * sy
    return (int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1)))


class CaptureOverlay(QWidget):
    captured = Signal(object, object)  # (PIL.Image 裁剪图, 逻辑 QRect)
    cancelled = Signal()

    def __init__(self, pil_img, vr: QRect):
        super().__init__(
            None,
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool,
        )
        self._img = pil_img
        self._vr = vr
        self._origin = None
        self._cur = QPoint(0, 0)
        self._sel = QRect()
        self._dragging = False

        self._pix = QPixmap()
        self._pix.loadFromData(_png_bytes(pil_img), "PNG")
        sx = self._pix.width() / float(max(1, vr.width()))
        if sx > 0:
            self._pix.setDevicePixelRatio(sx)

        self.setGeometry(vr)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        # 应用级 Esc 兜底（即使焦点短暂漂移也能取消）
        def _esc():
            self._cancel()

        self._esc_shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self._esc_shortcut.setContext(Qt.ApplicationShortcut)
        self._esc_shortcut.activated.connect(_esc)

    # ---------- 绘制 ----------
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(0, 0, self._pix)
        p.fillRect(self.rect(), QColor(10, 14, 22, 122))

        has_sel = self._sel.width() > 1 and self._sel.height() > 1
        if has_sel:
            p.save()
            p.setClipRect(self._sel)
            p.drawPixmap(0, 0, self._pix)
            p.restore()
        else:
            self._draw_crosshair(p)

        p.setPen(QPen(ACCENT, 2))
        if has_sel:
            p.drawRect(self._sel.adjusted(0, 0, -1, -1))
            self._draw_corners(p, self._sel)

        self._draw_badge(p, has_sel)

    def _draw_crosshair(self, p):
        pen = QPen(QColor(255, 255, 255, 90), 1, Qt.DashLine)
        p.setPen(pen)
        x, y = self._cur.x(), self._cur.y()
        p.drawLine(0, y, self.width(), y)
        p.drawLine(x, 0, x, self.height())

    def _draw_corners(self, p, r: QRect):
        L = 16
        p.setPen(QPen(ACCENT, 4, Qt.SolidLine, Qt.FlatCap))
        for (cx, cy, dx, dy) in (
            (r.left(), r.top(), 1, 1),
            (r.right(), r.top(), -1, 1),
            (r.left(), r.bottom(), 1, -1),
            (r.right(), r.bottom(), -1, -1),
        ):
            p.drawLine(cx, cy, cx + dx * L, cy)
            p.drawLine(cx, cy, cx, cy + dy * L)

    def _draw_badge(self, p, has_sel: bool):
        if has_sel:
            w = self._sel.width()
            h = self._sel.height()
            if w < 10 or h < 10:
                return
            text = f"{w} × {h}"
            lx = self._sel.left()
            ly = self._sel.top() - 30
            if ly < 6:
                ly = self._sel.top() + 8
            lx = max(6, min(lx, self.width() - 100))
        else:
            text = "拖动鼠标框选要翻译的区域      Esc 取消"
            lx = (self.width() - 300) // 2
            ly = 40
            lx = max(10, lx)

        f = QFont("Microsoft YaHei UI", 9)
        p.setFont(f)
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(text) + 22
        th = fm.height() + 12
        box = QRect(int(lx), int(ly), tw, th)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 24, 32, 215))
        p.drawRoundedRect(box, 8, 8)
        p.setPen(QColor(235, 240, 250))
        p.drawText(box, Qt.AlignCenter, text)

    # ---------- 鼠标 ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self._cancel()
            return
        if e.button() == Qt.LeftButton:
            self._origin = e.position().toPoint()
            self._cur = self._origin
            self._sel = QRect(self._origin, self._origin)
            self._dragging = True
            self.update()

    def mouseMoveEvent(self, e):
        self._cur = e.position().toPoint()
        if self._dragging and self._origin is not None:
            self._sel = QRect(self._origin, self._cur).normalized().intersected(self.rect())
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self._dragging:
            return
        self._dragging = False
        r = self._sel
        if r.width() < 5 or r.height() < 5:
            self._cancel()
            return
        box = to_image_box(r, self._vr, self._img.width, self._img.height)
        crop = self._img.crop(box)
        self.hide()
        self.captured.emit(crop, r)
        self.close()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._cancel()
        else:
            super().keyPressEvent(e)

    def _cancel(self):
        self.hide()
        self.cancelled.emit()
        self.close()


def _png_bytes(img) -> bytes:
    import io

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
