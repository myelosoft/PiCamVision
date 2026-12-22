#!/usr/bin/env python3
"""Layout at many screen sizes + keyboard / mouse control, with the demo camera.

  xvfb-run -s "-screen 0 1920x1280x24" python3 tests/screens_test.py OUTDIR
"""
import os
import sys
import tempfile
import time

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "/tmp/pcv_screens")
os.makedirs(OUT, exist_ok=True)
HOME = tempfile.mkdtemp(prefix="pcvhome_")
os.environ["HOME"] = HOME
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PyQt5.QtGui import QMouseEvent, QWheelEvent  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import (QApplication, QCheckBox, QLabel, QPushButton, QScrollArea,  # noqa: E402
                             QToolButton)

from pcv import config as cfgmod  # noqa: E402
from pcv.main_window import MainWindow  # noqa: E402
from pcv.theme import auto_scale  # noqa: E402

SIZES = [(800, 480, "touch_800x480"), (1024, 600, "touch_1024x600"), (1280, 720, "hd_1280x720"),
         (1366, 768, "laptop_1366x768"), (1920, 1080, "fullhd_1920x1080"), (600, 1024, "portrait_600x1024"),
         (720, 1280, "portrait_720x1280")]

app = QApplication([])
cfg = cfgmod.load()
cfg["save_dir"] = os.path.join(HOME, "data")
w = MainWindow(cfg, demo=True, log=lambda m: None)
w.show()
problems = []


def pump(secs):
    t0 = time.time()
    while time.time() - t0 < secs:
        app.processEvents()
        time.sleep(0.02)


def wait(cond, timeout=10):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def check(ok, what):
    print(("OK   " if ok else "FAIL ") + what)
    if not ok:
        problems.append(what)


def audit():
    bad = []
    for wd in w.findChildren((QLabel, QPushButton, QCheckBox, QToolButton)):
        if not wd.isVisible() or not wd.text() or wd.text().startswith("<"):
            continue
        if isinstance(wd, QLabel) and wd.wordWrap():
            continue
        need = wd.fontMetrics().horizontalAdvance(wd.text().split("\n")[0]) + (0 if isinstance(wd, QLabel) else 8)
        if need > wd.width() + 1:
            bad.append(f"'{wd.text()[:30]}' {need}>{wd.width()}")
    for sa in w.findChildren(QScrollArea):
        if sa.isVisible() and sa.widget() and sa.widget().minimumSizeHint().width() > sa.viewport().width() + 1:
            bad.append(f"settings page too wide: {sa.widget().minimumSizeHint().width()} > {sa.viewport().width()}")
    pv = w.preview
    if pv.width() < 240 or pv.height() < 150:
        bad.append(f"live view too small {pv.width()}x{pv.height()}")
    return bad


def run():
    check(wait(lambda: w.caps is not None and w.preview.img is not None), "demo camera running")
    for W, H, name in SIZES:
        w.on_ui_scale(str(auto_scale(W, H)))
        w.showNormal()
        w.resize(W, H)
        pump(0.6)
        for i, tab in enumerate(["camera", "save"]):
            w.tabs.setCurrentIndex(i * 2)
            pump(0.3)
            bad = audit()
            check(not bad, f"{name} (scale {auto_scale(W, H)}) tab {tab}: fits" + ("" if not bad else " – " + "; ".join(bad[:3])))
        w.tabs.setCurrentIndex(0)
        pump(0.2)
        w.grab().save(os.path.join(OUT, f"{name}.png"))
    w.on_ui_scale("auto")
    w.resize(1280, 720)
    pump(0.5)

    # keyboard (no window manager under xvfb: make the window active by hand)
    w.activateWindow()
    QApplication.setActiveWindow(w)
    pump(0.3)
    w.preview.setFocus()
    QTest.keyClick(w, Qt.Key_2)
    pump(0.6)
    check(cfg["mode"] == "video", "key 2 -> video mode")
    QTest.keyClick(w, Qt.Key_Space)
    check(wait(lambda: w.recording, 5), "Space starts recording")
    pump(1.0)
    QTest.keyClick(w, Qt.Key_Space)
    check(wait(lambda: not w.recording, 5), "Space stops recording")
    QTest.keyClick(w, Qt.Key_1)
    pump(0.5)
    check(cfg["mode"] == "photo", "key 1 -> photo mode")
    QTest.keyClick(w, Qt.Key_Plus)
    pump(0.3)
    check(cfg["zoom"] > 1.0, f"+ zooms in ({cfg['zoom']})")
    QTest.keyClick(w, Qt.Key_0)
    pump(0.3)
    check(cfg["zoom"] == 1.0, "0 resets zoom")
    QTest.keyClick(w, Qt.Key_A)
    pump(0.3)
    check(cfg["auto"] is False, "A toggles auto off")
    QTest.keyClick(w, Qt.Key_A)
    pump(0.3)
    check(cfg["auto"] is True, "A toggles auto on")
    QTest.keyClick(w, Qt.Key_H)
    pump(0.3)
    check(not w.panel_holder.isVisible() and w.topbar.isVisible(), "H hides settings, keeps top bar")
    w.grab().save(os.path.join(OUT, "picture_only_H.png"))
    QTest.keyClick(w, Qt.Key_Escape)
    pump(0.3)
    check(w.panel_holder.isVisible(), "Esc brings settings back")
    # typing in a text box must not trigger shortcuts
    w.tabs.setCurrentIndex(2)
    pump(0.3)
    le = w.rows["sample"]
    le.setFocus()
    QTest.keyClicks(le, "A2 1")
    pump(0.3)
    check(le.text() == "A2 1" and cfg["mode"] == "photo" and cfg["auto"] is True,
          f"typing 'A2 1' in Sample does not trigger shortcuts (text='{le.text()}', mode={cfg['mode']})")
    # mouse wheel on the live view zooms; on the settings list it scrolls but never moves a slider
    pos = QPointF(w.preview.width() / 2, w.preview.height() / 2)
    ev = QWheelEvent(pos, w.preview.mapToGlobal(pos.toPoint()), QPoint(0, 0), QPoint(0, 120), Qt.NoButton,
                     Qt.NoModifier, Qt.NoScrollPhase, False)
    app.sendEvent(w.preview, ev)
    pump(0.3)
    check(cfg["zoom"] > 1.0, f"wheel on picture zooms ({cfg['zoom']})")
    w.zoom_set(1.0)
    w.tabs.setCurrentIndex(1)
    pump(0.3)
    sl = w.rows["contrast"].slider
    before = cfg["contrast"]
    sp = QPointF(sl.width() / 2, sl.height() / 2)
    app.sendEvent(sl, QWheelEvent(sp, sl.mapToGlobal(sp.toPoint()), QPoint(0, 0), QPoint(0, -120), Qt.NoButton,
                                  Qt.NoModifier, Qt.NoScrollPhase, False))
    pump(0.3)
    check(cfg["contrast"] == before, "wheel over an unfocused slider does not change it")
    sl.setFocus()
    QTest.keyClick(sl, Qt.Key_Right)
    pump(0.3)
    check(cfg["contrast"] > before, "arrow key changes a focused slider")
    # finger scrolling (touch arrives as mouse events on Raspberry Pi OS)
    w.tabs.setCurrentIndex(0)
    w.on_ui_scale("1.0")
    w.resize(1024, 600)
    w.tabs.setCurrentIndex(1)
    pump(0.5)
    bar = w.tabs.widget(1).verticalScrollBar()

    def drag(wd, dx, dy, steps=8):
        c = wd.rect().center()
        QTest.mousePress(wd, Qt.LeftButton, Qt.NoModifier, c)
        for i in range(1, steps + 1):
            q = wd.mapFromGlobal(g0 + QPoint(dx * i // steps, dy * i // steps))
            QApplication.sendEvent(wd, QMouseEvent(QEvent.MouseMove, QPointF(q), QPointF(wd.mapToGlobal(q)),
                                                   Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
            pump(0.02)
        QTest.mouseRelease(wd, Qt.LeftButton, Qt.NoModifier, wd.mapFromGlobal(g0 + QPoint(dx, dy)))
    sl = w.rows["contrast"].slider
    before = cfg["contrast"]
    g0 = sl.mapToGlobal(sl.rect().center())
    drag(sl, 3, -120)
    v1 = bar.value()
    pump(0.8)
    check(v1 >= 110 and cfg["contrast"] == before, f"vertical finger drag on a slider scrolls ({v1}) and keeps its value")
    check(bar.value() > v1, f"the list glides after a fast swipe ({v1} -> {bar.value()})")
    pump(1.5)      # let the glide finish
    bar.setValue(0)
    pump(0.3)
    g0 = sl.mapToGlobal(sl.rect().center())
    drag(sl, 60, 2)
    pump(0.2)
    check(cfg["contrast"] != before and bar.value() == 0, f"horizontal finger drag moves the slider ({before} -> {cfg['contrast']}, scroll {bar.value()})")
    v = cfg["contrast"]
    QTest.mouseClick(w.rows["contrast"].plus, Qt.LeftButton)
    pump(0.2)
    check(cfg["contrast"] > v, "a tap on + still works")
    QTest.mousePress(w.rows["contrast"].plus, Qt.LeftButton)
    v = cfg["contrast"]
    pump(1.2)
    QTest.mouseRelease(w.rows["contrast"].plus, Qt.LeftButton)
    check(cfg["contrast"] > v + 0.15, "press and hold on + repeats")
    w.tabs.setCurrentIndex(0)
    pump(0.3)
    a = w.sw_auto.isChecked()
    QTest.mouseClick(w.sw_auto.box, Qt.LeftButton, Qt.NoModifier, QPoint(10, w.sw_auto.box.height() // 2))
    QTest.mouseClick(w.sw_auto.label, Qt.LeftButton)
    pump(0.2)
    check(w.sw_auto.isChecked() == a, "taps on a switch and its label both toggle")
    print("RESULT:", "PASS" if not problems else f"{len(problems)} problem(s)")
    w.close()
    app.quit()


QTimer.singleShot(100, run)
app.exec_()
sys.exit(1 if problems else 0)
