"""Finger scrolling for lists and settings pages.

Works for real touch events and for touch screens that the desktop turns into mouse events
(the default on Raspberry Pi OS), so it does not rely on QScroller. A press is held back until
it is clear what the finger does: a vertical drag scrolls, anything else goes to the widget.
"""
import time

from PyQt5.QtCore import QEvent, QObject, QPointF, Qt, QTimer
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtWidgets import QApplication, QScrollBar, QWidget

from .theme import px

HOLD_MS = 180       # press and hold (for example the + button) reaches the widget after this time


class TouchScroll(QObject):
    def __init__(self, area):
        super().__init__(area)
        self.area = area
        self.state = None       # None | wait | scroll | widget
        self.replaying = False
        self.target = None
        self.v = 0.0
        self.hold = QTimer(self, singleShot=True, interval=HOLD_MS, timeout=self._give_to_widget)
        self.glide = QTimer(self, interval=16, timeout=self._glide)
        vp = area.viewport()
        for w in [vp] + vp.findChildren(QWidget):
            if not isinstance(w, QScrollBar):
                w.installEventFilter(self)

    def _send(self, kind, gpos, button, buttons):
        w = self.target
        if w is None:
            return
        p = QPointF(w.mapFromGlobal(gpos))
        self.replaying = True
        try:
            QApplication.sendEvent(w, QMouseEvent(kind, p, QPointF(w.window().mapFromGlobal(gpos)), QPointF(gpos),
                                                  button, buttons, Qt.NoModifier))
        except RuntimeError:
            self.target = None      # the page was rebuilt meanwhile
        finally:
            self.replaying = False

    def _give_to_widget(self):
        if self.state == "wait":
            self.state = "widget"
            self._send(QEvent.MouseButtonPress, self.start, Qt.LeftButton, Qt.LeftButton)

    def _glide(self):
        self.v *= 0.93
        bar = self.area.verticalScrollBar()
        old = bar.value()
        bar.setValue(int(round(old - self.v * 0.016)))
        if abs(self.v) < 40 or bar.value() == old:
            self.glide.stop()

    def eventFilter(self, obj, e):
        if self.replaying:
            return False
        t = e.type()
        if t == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            if self.glide.isActive():       # a touch stops the gliding list and does nothing else
                self.glide.stop()
                self.target, self.state = None, "scroll"
            else:
                self.target, self.state = obj, "wait"
                self.hold.start()
            self.start = self.last = e.globalPos()
            self.origin = self.area.verticalScrollBar().value()
            self.t, self.v = time.monotonic(), 0.0
            return True
        if t == QEvent.MouseMove and self.state and e.buttons() & Qt.LeftButton:
            g = e.globalPos()
            dx, dy = g.x() - self.start.x(), g.y() - self.start.y()
            if self.state == "wait" and max(abs(dx), abs(dy)) > px(8):
                self.hold.stop()
                if abs(dy) >= abs(dx):
                    self.state = "scroll"
                else:
                    self.hold.stop()
                    self._give_to_widget()
            if self.state == "scroll":
                now = time.monotonic()
                dt = max(0.004, now - self.t)
                self.v = 0.6 * self.v + 0.4 * (g.y() - self.last.y()) / dt
                self.last, self.t = g, now
                self.area.verticalScrollBar().setValue(self.origin - dy)
                return True
            return self.state != "widget"
        if t == QEvent.MouseButtonRelease and e.button() == Qt.LeftButton and self.state:
            self.hold.stop()
            state, self.state = self.state, None
            if state == "widget":
                return False
            if state == "wait":             # a plain tap
                self._send(QEvent.MouseButtonPress, self.start, Qt.LeftButton, Qt.LeftButton)
                self._send(QEvent.MouseButtonRelease, e.globalPos(), Qt.LeftButton, Qt.NoButton)
            elif time.monotonic() - self.t < 0.08 and abs(self.v) > 150:
                self.v = max(-4000.0, min(4000.0, self.v))
                self.glide.start()
            return True
        return False
