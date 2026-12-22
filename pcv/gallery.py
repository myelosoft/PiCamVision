"""Simple gallery of the files in a folder: thumbnails, big preview, open, delete."""
import os
import subprocess

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QImageReader, QPainter, QPixmap
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                             QPushButton, QVBoxLayout)

from .brand import C
from .i18n import tr
from .touch import TouchScroll

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp")
VIDEO_EXT = (".mp4", ".mkv", ".avi", ".h264", ".mjpeg")
RAW_EXT = (".dng",)


def _badge(text, size=140):
    pm = QPixmap(size, int(size * 0.75))
    pm.fill(QColor(C["panel2"]))
    p = QPainter(pm)
    p.setPen(QColor(C["accent"]))
    f = QFont()
    f.setPointSize(16)
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, text)
    p.end()
    return pm


def _thumb(path, size=140):
    r = QImageReader(path)
    r.setAutoTransform(True)
    s = r.size()
    if s.isValid() and s.width() > 0:
        sc = min(size / s.width(), size / s.height())
        r.setScaledSize(QSize(max(1, int(s.width() * sc)), max(1, int(s.height() * sc))))
    img = r.read()
    if img.isNull():
        return _badge("?", size)
    return QPixmap.fromImage(img)


class GalleryDialog(QDialog):
    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.folder = folder
        self.setWindowTitle(f"{tr('menu_gallery')} – {folder}")
        self.resize(980, 560)
        lay = QHBoxLayout(self)
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(QSize(140, 105))
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setMovement(QListWidget.Static)
        self.list.setSpacing(6)
        self.list.setMinimumWidth(470)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        TouchScroll(self.list)
        self.list.currentItemChanged.connect(self._show)
        self.list.itemDoubleClicked.connect(lambda _i: self._open())
        lay.addWidget(self.list, 1)
        right = QVBoxLayout()
        self.big = QLabel(tr("gallery_empty"))
        self.big.setAlignment(Qt.AlignCenter)
        self.big.setMinimumSize(420, 320)
        self.big.setObjectName("bigpreview")
        right.addWidget(self.big, 1)
        self.name = QLabel("")
        self.name.setObjectName("hint")
        self.name.setWordWrap(True)
        right.addWidget(self.name)
        row = QHBoxLayout()
        for text, fn, obj in ((tr("open"), self._open, "secondary"), (tr("menu_open_folder"), self._folder, "secondary"),
                              (tr("delete"), self._delete, "danger"), (tr("close"), self.accept, "secondary")):
            b = QPushButton(text)
            b.setObjectName(obj)
            b.setMinimumHeight(40)
            b.clicked.connect(fn)
            row.addWidget(b)
        right.addLayout(row)
        lay.addLayout(right, 1)
        self._load()

    def _files(self):
        try:
            names = [f for f in os.listdir(self.folder)
                     if f.lower().endswith(IMAGE_EXT + VIDEO_EXT + RAW_EXT)]
        except OSError:
            return []
        paths = [os.path.join(self.folder, f) for f in names]
        # time-lapse sub-folders: show their video if present
        try:
            for d in os.listdir(self.folder):
                sub = os.path.join(self.folder, d)
                if os.path.isdir(sub) and d.startswith("timelapse_"):
                    vids = [os.path.join(sub, f) for f in os.listdir(sub) if f.lower().endswith(".mp4")]
                    paths += vids
        except OSError:
            pass
        paths.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        return paths[:400]

    def _load(self):
        self.list.clear()
        for p in self._files():
            ext = os.path.splitext(p)[1].lower()
            if ext in IMAGE_EXT:
                pm = _thumb(p)
            elif ext in RAW_EXT:
                pm = _badge("RAW\nDNG")
            else:
                pm = _badge("▶ " + ext[1:].upper())
            it = QListWidgetItem(QIcon(pm), os.path.basename(p)[-22:])
            it.setData(Qt.UserRole, p)
            it.setToolTip(p)
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _current(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _show(self, it, _prev=None):
        if it is None:
            self.big.setText(tr("gallery_empty"))
            self.name.setText("")
            return
        p = it.data(Qt.UserRole)
        try:
            size = os.path.getsize(p)
        except OSError:
            size = 0
        self.name.setText(f"{os.path.basename(p)}  ·  {size / 1e6:.1f} MB")
        if p.lower().endswith(IMAGE_EXT):
            pm = _thumb(p, max(self.big.width(), self.big.height()))
            self.big.setPixmap(pm.scaled(self.big.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.big.setText(tr("gallery_open_hint"))

    def _open(self):
        p = self._current()
        if p:
            try:
                subprocess.Popen(["xdg-open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception as e:
                QMessageBox.warning(self, "", str(e))

    def _folder(self):
        try:
            subprocess.Popen(["xdg-open", self.folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def _delete(self):
        p = self._current()
        if not p:
            return
        if QMessageBox.question(self, tr("delete"), f"{tr('delete_confirm')}\n{os.path.basename(p)}") != QMessageBox.Yes:
            return
        base = os.path.splitext(p)[0]
        try:
            os.remove(p)
            # the JSON sidecar goes too, unless a twin file (JPEG + DNG) still uses it
            twins = [base + e for e in IMAGE_EXT + VIDEO_EXT + RAW_EXT if os.path.exists(base + e)]
            if not twins and os.path.exists(base + ".json"):
                os.remove(base + ".json")
        except OSError as e:
            QMessageBox.warning(self, "", str(e))
            return
        row = self.list.currentRow()
        self.list.takeItem(row)
