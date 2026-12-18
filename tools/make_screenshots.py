#!/usr/bin/env python3
"""Make the screenshots used by the manual and the website (demo camera).

  xvfb-run -s "-screen 0 1920x1280x24" python3 tools/make_screenshots.py docs/assets/img
"""
import os
import sys
import tempfile
import time

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "docs/assets/img")
os.makedirs(OUT, exist_ok=True)
HOME = tempfile.mkdtemp(prefix="pcvshots_")
os.environ["HOME"] = HOME
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtCore import QTimer  # noqa: E402
from PyQt5.QtWidgets import QApplication, QMessageBox  # noqa: E402

from pcv import config as cfgmod  # noqa: E402
from pcv.gallery import GalleryDialog  # noqa: E402
from pcv.i18n import set_lang  # noqa: E402
from pcv.main_window import MainWindow  # noqa: E402

app = QApplication([])
cfg = cfgmod.load()
cfg["save_dir"] = os.path.join(HOME, "data")
cfg["ui_scale"] = "1.0"
w = MainWindow(cfg, demo=True, log=lambda m: None)
w.show()


def pump(s):
    t0 = time.time()
    while time.time() - t0 < s:
        app.processEvents()
        time.sleep(0.02)


def wait(cond, t=15):
    t0 = time.time()
    while time.time() - t0 < t and not cond():
        app.processEvents()
        time.sleep(0.02)


def shot(name, widget=None):
    pump(0.5)
    (widget or w).grab().save(os.path.join(OUT, name + ".png"))
    print("saved", name)


def size(W, H):
    w.showNormal()
    w.resize(W, H)
    pump(0.6)


def run():
    wait(lambda: w.caps is not None and w.preview.img is not None)
    pump(4.5)  # let the demo toast disappear
    for lang in ("en", "th"):
        if (lang == "th") != (cfg["lang"] == "th"):
            w.toggle_lang()
        size(1024, 600)
        cfg.update(histogram=True, focus_meter=False, peaking=False, grid="off")
        w._send_settings()
        w.set_mode("photo")
        w.tabs.setCurrentIndex(0)
        shot(f"main_{lang}")
        for i, t in enumerate(["camera", "image", "save", "tools"]):
            w.tabs.setCurrentIndex(i)
            shot(f"tab_{t}_{lang}")
        w.tabs.setCurrentIndex(0)
        # manual mode with live values
        w.sw_auto.setChecked(False)
        w.sw_ae.setChecked(False)
        pump(0.4)
        w.tabs.widget(0).verticalScrollBar().setValue(170)
        shot(f"manual_{lang}")
        w.tabs.widget(0).verticalScrollBar().setValue(0)
        w.sw_ae.setChecked(True)
        w.sw_auto.setChecked(True)
        # helpers
        cfg.update(histogram=True, focus_meter=True, peaking=True, grid="thirds")
        w._send_settings()
        pump(1.0)
        shot(f"helpers_{lang}")
        cfg.update(focus_meter=False, peaking=False, grid="off")
        w._send_settings()
        # video recording
        cfg.update(video_size="1280x720", video_fps=30)
        w.set_mode("video")
        pump(0.8)
        w.on_shutter()
        wait(lambda: w.recording, 5)
        pump(3.2)
        shot(f"recording_{lang}")
        w.on_shutter()
        wait(lambda: not w.recording, 8)
        # time-lapse
        w.set_mode("timelapse")
        cfg.update(tl_interval_s=2.0, tl_count=5, tl_make_video=False)
        w.on_shutter()
        wait(lambda: w.tl.get("running"), 5)
        pump(2.5)
        shot(f"timelapse_{lang}")
        w.on_shutter()
        wait(lambda: not w.tl.get("running"), 10)
        w.set_mode("photo")
        for _ in range(3):
            w.on_shutter()
            pump(1.2)
        pump(3)
        g = GalleryDialog(w.current_folder(), w)
        g.resize(980, 560)
        g.show()
        shot(f"gallery_{lang}", g)
        g.close()
    if cfg["lang"] == "th":
        w.toggle_lang()
    w.tabs.setCurrentIndex(0)
    for W, H, name in ((800, 480, "screen_800x480"), (1366, 768, "screen_1366x768"), (1920, 1080, "screen_1920x1080"),
                       (720, 1280, "screen_portrait")):
        from pcv.theme import auto_scale
        w.on_ui_scale(str(auto_scale(W, H)))
        size(W, H)
        shot(name)
    w.close()
    app.quit()


QTimer.singleShot(100, run)
app.exec_()
