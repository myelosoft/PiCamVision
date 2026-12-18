"""Touch-friendly widgets and the live view."""
import time

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton,
                             QSizePolicy, QSlider, QToolButton, QVBoxLayout, QWidget)

from .brand import C
from .controls import shutter_label
from .i18n import tr
from .theme import UI, px


class GuardSlider(QSlider):
    """Mouse wheel changes the value only after the slider was clicked/focused,
    so scrolling the settings list never moves a slider by accident."""
    def __init__(self, *a):
        super().__init__(*a)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()


class GuardCombo(QComboBox):
    def __init__(self, *a):
        super().__init__(*a)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()


def rgb_to_qimage(rgb):
    rgb = np.ascontiguousarray(rgb)
    h, w = rgb.shape[:2]
    img = QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888)
    img._keep = rgb  # keep the buffer alive with the image
    return img


def rgb_to_pixmap(rgb, size=None):
    pm = QPixmap.fromImage(rgb_to_qimage(rgb).copy())
    if size:
        pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return pm


class SliderRow(QWidget):
    """Label + value on one line, [-] slider [+] below. Maps ints to floats or to a value list."""
    changed = pyqtSignal(float)

    def __init__(self, text, vmin=0.0, vmax=1.0, step=0.1, value=0.0, fmt=None, values=None, parent=None):
        super().__init__(parent)
        self.values = list(values) if values else None
        self.vmin, self.vmax, self.step = float(vmin), float(vmax), float(step)
        self.fmt = fmt or (lambda v: f"{v:.2f}")
        self.setObjectName("row")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(2)
        top = QHBoxLayout()
        self.lbl = QLabel(text)
        self.lbl.setObjectName("rowlabel")
        self.lbl.setMinimumWidth(40)
        self.lbl.setWordWrap(True)   # long labels wrap on small screens instead of pushing the value out
        self.val = QLabel("")
        self.val.setObjectName("rowvalue")
        self.val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top.addWidget(self.lbl, 1)
        top.addWidget(self.val)
        lay.addLayout(top)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.minus = QToolButton()
        self.minus.setText("−")
        self.plus = QToolButton()
        self.plus.setText("+")
        for b in (self.minus, self.plus):
            b.setObjectName("step")
            b.setFocusPolicy(Qt.NoFocus)
            b.setAutoRepeat(True)
            b.setAutoRepeatDelay(350)
            b.setAutoRepeatInterval(90)
        self.slider = GuardSlider(Qt.Horizontal)
        n = (len(self.values) - 1) if self.values else int(round((self.vmax - self.vmin) / self.step))
        self.slider.setRange(0, max(1, n))
        self.slider.setPageStep(max(1, n // 10))
        row.addWidget(self.minus)
        row.addWidget(self.slider, 1)
        row.addWidget(self.plus)
        lay.addLayout(row)
        self.minus.clicked.connect(lambda: self.slider.setValue(self.slider.value() - 1))
        self.plus.clicked.connect(lambda: self.slider.setValue(self.slider.value() + 1))
        self.slider.valueChanged.connect(self._moved)
        self.set_value(value, emit=False)

    def _to_value(self, i):
        if self.values:
            return float(self.values[max(0, min(len(self.values) - 1, i))])
        return round(self.vmin + i * self.step, 6)

    def _to_index(self, v):
        if self.values:
            return int(np.argmin([abs(float(x) - float(v)) for x in self.values]))
        return int(round((float(v) - self.vmin) / self.step))

    def value(self):
        return self._to_value(self.slider.value())

    def set_value(self, v, emit=False):
        self.slider.blockSignals(True)
        self.slider.setValue(self._to_index(v))
        self.slider.blockSignals(False)
        self.val.setText(self.fmt(float(v)))
        if emit:
            self.changed.emit(self.value())

    def show_live(self, v):
        """Follow a live value (auto mode) without emitting."""
        self.slider.blockSignals(True)
        self.slider.setValue(self._to_index(v))
        self.slider.blockSignals(False)
        self.val.setText(self.fmt(float(v)))

    def _moved(self, i):
        v = self._to_value(i)
        self.val.setText(self.fmt(v))
        self.changed.emit(v)

    def setEnabled(self, on):
        super().setEnabled(on)
        self.lbl.setEnabled(True)


class ComboRow(QWidget):
    changed = pyqtSignal(object)

    def __init__(self, text, items, current=None, parent=None):
        """items: list of (data, label)."""
        super().__init__(parent)
        self.setObjectName("row")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(2)
        self.lbl = QLabel(text)
        self.lbl.setObjectName("rowlabel")
        self.lbl.setWordWrap(True)
        self.combo = GuardCombo()
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMinimumContentsLength(8)
        lay.addWidget(self.lbl)
        lay.addWidget(self.combo)
        self.set_items(items, current)
        self.combo.currentIndexChanged.connect(self._changed)

    def set_items(self, items, current=None):
        self.combo.blockSignals(True)
        self.combo.clear()
        for data, label in items:
            self.combo.addItem(label, data)
        self.set_current(current)
        self.combo.blockSignals(False)

    def set_current(self, data):
        for i in range(self.combo.count()):
            if self.combo.itemData(i) == data:
                self.combo.blockSignals(True)
                self.combo.setCurrentIndex(i)
                self.combo.blockSignals(False)
                return True
        return False

    def current(self):
        return self.combo.currentData()

    def _changed(self, _i):
        self.changed.emit(self.combo.currentData())


class _ClickLabel(QLabel):
    clicked = pyqtSignal()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.isEnabled():
            self.clicked.emit()


class Switch(QWidget):
    """Toggle (styled QCheckBox indicator) + a label that wraps; tapping the label toggles too."""
    toggled = pyqtSignal(bool)

    def __init__(self, text, checked=False, parent=None):
        super().__init__(parent)
        self.setObjectName("row")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(10)
        self.box = QCheckBox()
        self.box.setChecked(bool(checked))
        self.label = _ClickLabel(text)
        self.label.setWordWrap(True)
        self.label.setMinimumHeight(30)
        lay.addWidget(self.box, 0, Qt.AlignVCenter)
        lay.addWidget(self.label, 1)
        self.box.toggled.connect(self.toggled.emit)
        self.label.clicked.connect(self.box.toggle)

    def setObjectName(self, name):
        if name == "bigswitch":
            self.label.setObjectName("bigswitch")
            return
        super().setObjectName(name)

    def isChecked(self):
        return self.box.isChecked()

    def setChecked(self, on):
        self.box.setChecked(bool(on))

    def text(self):
        return self.label.text()


class Section(QFrame):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName("section")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(10, 8, 10, 10)
        self.lay.setSpacing(6)
        self.title = QLabel(title)
        self.title.setObjectName("sectiontitle")
        self.title.setWordWrap(True)
        self.lay.addWidget(self.title)

    def add(self, w):
        self.lay.addWidget(w)
        return w

    def hint(self, text):
        lb = QLabel(text)
        lb.setObjectName("hint")
        lb.setWordWrap(True)
        self.lay.addWidget(lb)
        return lb


def big_button(text, obj="primary", h=40):
    b = QPushButton(text)
    b.setObjectName(obj)
    b.setMinimumHeight(h)
    return b


class ShutterButton(QPushButton):
    """Round shutter: white ring; red inside for video; shows a stop square while active."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(px(78), px(78))
        self.kind = "photo"
        self.active = False
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName("shutter")

    def set_state(self, kind, active):
        self.kind, self.active = kind, active
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(3, 3, self.width() - 6, self.height() - 6)
        down = self.isDown()
        ring = QColor("#ffffff" if self.isEnabled() else "#666")
        if self.underMouse() and self.isEnabled():
            ring = QColor(C["accent"])
        if self.hasFocus():
            ring = QColor("#9fd8ff")
        p.setPen(QPen(ring, max(3, px(4))))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(r)
        inner = r.adjusted(px(9), px(9), -px(9), -px(9))
        if down:
            inner = inner.adjusted(3, 3, -3, -3)
        if not self.isEnabled():
            col = QColor("#555")
        elif self.kind == "photo":
            col = QColor("#f4f7fa")
        elif self.kind == "video":
            col = QColor(C["danger_fill"])
        else:
            col = QColor(C["accent"])
        p.setPen(Qt.NoPen)
        if self.active:
            p.setBrush(QColor(C["danger_fill"]) if self.kind == "video" else col)
            s = inner.width() * 0.46
            sq = QRectF(inner.center().x() - s / 2, inner.center().y() - s / 2, s, s)
            p.drawRoundedRect(sq, 5, 5)
        else:
            p.setBrush(col)
            p.drawEllipse(inner)
            if self.kind == "timelapse":
                p.setPen(QPen(QColor("#0f1419"), 3))
                c = inner.center()
                p.drawLine(c, QPointF(c.x(), c.y() - inner.height() * 0.3))
                p.drawLine(c, QPointF(c.x() + inner.width() * 0.22, c.y()))
        p.end()


class PreviewView(QWidget):
    """Live picture + overlays (grid, histogram, focus meter, info line, REC, toasts)."""
    double_clicked = pyqtSignal()
    wheel_zoom = pyqtSignal(int)          # +1 / -1 steps
    context_menu = pyqtSignal(object)     # global QPoint

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.context_menu.emit(self.mapToGlobal(pos)))
        self.setMinimumSize(320, 240)
        self.img = None
        self.md = {}
        self.info = {}
        self.cfg = {}
        self.caps = None
        self.toast_text = ""
        self.toast_level = "info"
        self.toast_until = 0
        self.busy_text = ""
        self.flash_until = 0
        self.placeholder = ""
        self.focus_peak = 0.0
        self._t = QTimer(self)
        self._t.timeout.connect(self.update)
        self._t.start(250)

    def set_frame(self, rgb, md, info):
        self.img = rgb_to_qimage(rgb)
        self.md = md or {}
        self.info = info or {}
        f = self.info.get("focus")
        if f is not None:
            self.focus_peak = max(self.focus_peak * 0.995, f)
        self.update()

    def toast(self, text, level="info", secs=2.5):
        self.toast_text, self.toast_level = text, level
        self.toast_until = time.time() + secs
        self.update()

    def flash(self):
        self.flash_until = time.time() + 0.12
        self.update()

    def mouseDoubleClickEvent(self, _e):
        self.double_clicked.emit()

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if d:
            self.wheel_zoom.emit(1 if d > 0 else -1)
        e.accept()

    def image_rect(self):
        if self.img is None:
            return QRectF(self.rect())
        w, h = self.width(), self.height()
        iw, ih = self.img.width(), self.img.height()
        s = min(w / iw, h / ih)
        dw, dh = iw * s, ih * s
        return QRectF((w - dw) / 2, (h - dh) / 2, dw, dh)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#05080b"))
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        if self.img is None:
            p.setPen(QColor(C["muted"]))
            f = p.font()
            f.setPointSizeF(13 * UI['s'])
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self.placeholder or tr("starting_camera"))
            self._draw_toast(p)
            p.end()
            return
        r = self.image_rect()
        p.drawImage(r, self.img)
        p.setRenderHint(QPainter.Antialiasing, True)
        self._draw_grid(p, r)
        if self.cfg.get("histogram") and "hist" in self.info:
            self._draw_hist(p, r)
        if self.cfg.get("focus_meter") and "focus" in self.info:
            self._draw_focus(p, r)
        if self.cfg.get("hud", True):
            self._draw_hud(p, r)
        self._draw_status(p, r)
        if self.busy_text:
            self._draw_busy(p, r)
        if time.time() < self.flash_until:
            p.fillRect(r, QColor(255, 255, 255, 150))
        self._draw_toast(p)
        p.end()

    def _draw_grid(self, p, r):
        g = self.cfg.get("grid", "off")
        if g == "off":
            return
        p.setPen(QPen(QColor(255, 255, 255, 110), 1))
        if g in ("thirds", "grid"):
            n = 3 if g == "thirds" else 6
            for i in range(1, n):
                x = r.left() + r.width() * i / n
                y = r.top() + r.height() * i / n
                p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
                p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        if g == "cross":
            c = r.center()
            p.setPen(QPen(QColor(255, 80, 80, 200), 1.5))
            L = min(r.width(), r.height()) * 0.06
            p.drawLine(QPointF(c.x() - L, c.y()), QPointF(c.x() + L, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - L), QPointF(c.x(), c.y() + L))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, L * 2.2, L * 2.2)

    def _draw_hist(self, p, r):
        hist = self.info["hist"]
        w, h = px(168), px(72)
        box = QRectF(r.left() + 10, r.bottom() - h - px(36), w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 140))
        p.drawRoundedRect(box, 6, 6)
        cols = {"r": QColor(255, 80, 80, 150), "g": QColor(80, 220, 120, 150), "b": QColor(90, 150, 255, 150),
                "y": QColor(240, 240, 240, 200)}
        for ch in ("r", "g", "b", "y"):
            v = hist.get(ch)
            if v is None:
                continue
            n = len(v)
            path = QPainterPath()
            path.moveTo(box.left() + 4, box.bottom() - 4)
            for i, val in enumerate(v):
                x = box.left() + 4 + (w - 8) * i / (n - 1)
                y = box.bottom() - 4 - (h - 8) * float(val)
                path.lineTo(x, y)
            path.lineTo(box.right() - 4, box.bottom() - 4)
            if ch == "y":
                p.setPen(QPen(cols[ch], 1.2))
                p.setBrush(Qt.NoBrush)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(cols[ch])
            p.drawPath(path)
        clip = self.info.get("clip", {})
        if clip.get("high", 0) > 0.02:
            p.setPen(QColor(C["warn"]))
            p.drawText(box.adjusted(0, 2, -6, 0), Qt.AlignRight | Qt.AlignTop, tr("overexposed"))

    def _draw_focus(self, p, r):
        f = float(self.info.get("focus", 0))
        peak = max(self.focus_peak, 1.0)
        frac = max(0.0, min(1.0, f / peak))
        fnt = p.font()
        fnt.setPointSizeF(10 * UI["s"])
        p.setFont(fnt)
        box = QRectF(r.left() + 10, r.top() + 10, px(190), px(34))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 140))
        p.drawRoundedRect(box, 6, 6)
        bar = QRectF(box.left() + 8, box.bottom() - px(12), (box.width() - 16) * frac, px(6))
        p.setBrush(QColor(C["ok"]) if frac > 0.9 else QColor(C["accent"]))
        p.drawRoundedRect(bar, 3, 3)
        p.setPen(QColor("#ffffff"))
        p.drawText(box.adjusted(8, 2, -8, -px(12)), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{tr('focus')}: {f:.0f}  ({frac * 100:.0f}%)")

    def _draw_hud(self, p, r):
        md = self.md
        parts = []
        if "ExposureTime" in md:
            parts.append(shutter_label(md["ExposureTime"]))
        if "AnalogueGain" in md:
            parts.append(f"ISO {int(round(md['AnalogueGain'] * 100))}")
        if "ColourTemperature" in md:
            parts.append(f"{md['ColourTemperature']} K")
        if "LensPosition" in md and self.caps is not None and self.caps.has_af:
            lp = float(md["LensPosition"])
            parts.append(f"{tr('focus_short')} {lp:.2f}")
        fps = self.info.get("fps")
        if fps:
            parts.append(f"{fps:.0f} fps")
        z = float(self.cfg.get("zoom", 1.0))
        if z > 1.01:
            parts.append(f"{z:.1f}×")
        if not parts:
            return
        txt = "   ".join(parts)
        f = p.font()
        f.setPointSizeF(10 * UI['s'])
        p.setFont(f)
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(txt) + 20
        box = QRectF(r.center().x() - tw / 2, r.bottom() - px(30), tw, px(24))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(box, 6, 6)
        p.setPen(QColor("#e8eef4"))
        p.drawText(box, Qt.AlignCenter, txt)

    def _draw_status(self, p, r):
        f = p.font()
        f.setPointSizeF(11 * UI['s'])
        f.setBold(True)
        p.setFont(f)
        rec = self.info.get("rec_s")
        tl = self.info.get("tl")
        if rec is not None:
            m, s = divmod(int(rec), 60)
            hh, m = divmod(m, 60)
            txt = f"REC  {hh:02d}:{m:02d}:{s:02d}" if hh else f"REC  {m:02d}:{s:02d}"
            tw = p.fontMetrics().horizontalAdvance(txt) + px(44)
            box = QRectF(r.right() - tw - 10, r.top() + 10, tw, px(30))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 160))
            p.drawRoundedRect(box, 6, 6)
            if int(time.time() * 2) % 2 == 0:
                p.setBrush(QColor(C["danger"]))
                p.drawEllipse(QPointF(box.left() + px(16), box.center().y()), px(6), px(6))
            p.setPen(QColor("#ffffff"))
            p.drawText(box.adjusted(px(28), 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, txt)
        elif tl and tl.get("running"):
            n = f"{tl['done']}/{tl['count']}" if tl.get("count") else f"{tl['done']}"
            txt = f"⏱ {n}   {tr('next_in')} {tl.get('next_in', 0):.0f} s"
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(txt) + 24
            box = QRectF(r.right() - tw - 10, r.top() + 10, tw, px(30))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 160))
            p.drawRoundedRect(box, 6, 6)
            p.setPen(QColor(C["accent"]))
            p.drawText(box, Qt.AlignCenter, txt)

    def _draw_busy(self, p, r):
        f = p.font()
        f.setPointSizeF(14 * UI['s'])
        f.setBold(True)
        p.setFont(f)
        bw = p.fontMetrics().horizontalAdvance(self.busy_text) + px(60)
        box = QRectF(r.center().x() - bw / 2, r.center().y() - px(30), bw, px(60))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 180))
        p.drawRoundedRect(box, 10, 10)
        p.setPen(QColor("#ffffff"))
        p.drawText(box, Qt.AlignCenter, self.busy_text)

    def _draw_toast(self, p):
        if not self.toast_text or time.time() > self.toast_until:
            return
        f = p.font()
        f.setPointSizeF(11 * UI['s'])
        f.setBold(False)
        p.setFont(f)
        fm = p.fontMetrics()
        maxw = self.width() - 40
        br = fm.boundingRect(0, 0, int(maxw), 200, Qt.TextWordWrap | Qt.AlignCenter, self.toast_text)
        w, h = br.width() + 28, br.height() + 16
        box = QRectF((self.width() - w) / 2, px(16), w, h)
        col = {"error": QColor(C["danger_fill"]), "warn": QColor("#8a5a00"),
               "ok": QColor("#1d6b40")}.get(self.toast_level, QColor(20, 32, 44, 235))
        col.setAlpha(235)
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(box, 8, 8)
        p.setPen(QColor("#ffffff"))
        p.drawText(box, Qt.AlignCenter | Qt.TextWordWrap, self.toast_text)
