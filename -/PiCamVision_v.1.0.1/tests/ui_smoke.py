#!/usr/bin/env python3
"""Drive the whole app with the demo camera: every tab, both languages, photo in every
format, video, snapshot, time-lapse, presets, lock. Saves screenshots.

  xvfb-run -s "-screen 0 1024x600x24" python3 tests/ui_smoke.py OUTDIR
"""
import glob
import json
import os
import sys
import tempfile
import time

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "/tmp/pcv_shots")
os.makedirs(OUT, exist_ok=True)
HOME = tempfile.mkdtemp(prefix="pcvhome_")
os.environ["HOME"] = HOME
if not os.environ.get("PCV_REAL"):
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAKE = bool(os.environ.get("PCV_FAKE"))   # use tests/fakecam (real backend code path) instead of the demo camera
REAL = bool(os.environ.get("PCV_REAL"))   # real camera on the Pi (used by tools/pcv_hwtest.py --gui)
if FAKE:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fakecam"))

from PyQt5.QtCore import QTimer  # noqa: E402
from PyQt5.QtWidgets import QApplication, QMessageBox, QInputDialog  # noqa: E402

from pcv import config as cfgmod  # noqa: E402
from pcv.main_window import MainWindow  # noqa: E402

app = QApplication([])
cfg = cfgmod.load()
cfg["save_dir"] = os.path.join(HOME, "data")
w = MainWindow(cfg, demo=not (FAKE or REAL), log=lambda m: None)
w.resize(1024, 600)
w.show()

problems = []
captures = []
w.worker.captured.connect(lambda r: captures.append(r))


def wait(cond, timeout=15.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def pump(secs):
    t0 = time.time()
    while time.time() - t0 < secs:
        app.processEvents()
        time.sleep(0.02)


def shot(name):
    pump(0.4)
    w.grab().save(os.path.join(OUT, name + ".png"))


def check(ok, what):
    print(("OK   " if ok else "FAIL ") + what)
    if not ok:
        problems.append(what)


def clipped_widgets():
    """Labels/buttons whose text does not fit (a cheap layout audit)."""
    from PyQt5.QtWidgets import QLabel, QPushButton, QCheckBox, QToolButton
    bad = []
    for wd in w.findChildren((QLabel, QPushButton, QCheckBox, QToolButton)):
        if not wd.isVisible() or not wd.text() or wd.text().startswith("<"):
            continue
        if isinstance(wd, QLabel) and wd.wordWrap():
            continue
        fm = wd.fontMetrics()
        need = fm.horizontalAdvance(wd.text().split("\n")[0])
        extra = 52 if isinstance(wd, QCheckBox) else (0 if isinstance(wd, QLabel) else 8)
        if need + extra > wd.width() + 1:
            bad.append(f"{type(wd).__name__} '{wd.text()[:40]}' needs {need + extra}px has {wd.width()}px")
    return bad


def run():
    check(wait(lambda: w.caps is not None and w.preview.img is not None), f"camera opened, live frames ({w.caps.model if w.caps else '-'})")
    shot("01_photo_en")
    for i, name in enumerate(["camera", "image", "save", "tools"]):
        w.tabs.setCurrentIndex(i)
        shot(f"02_tab_{name}_en")
        bad = clipped_widgets()
        check(not bad, f"no clipped text on tab {name} (EN)" + ("" if not bad else ": " + "; ".join(bad[:4])))
    w.tabs.setCurrentIndex(0)

    # photos in every demo format
    for fmt in w.caps.still_formats:
        n0 = len(captures)
        w.set_key("photo_format", fmt, "none")
        w.on_shutter()
        ok = wait(lambda: len(captures) > n0, 20)
        files = captures[-1]["files"] if ok else []
        check(ok and files and all(os.path.getsize(f) > 1000 for f in files), f"photo {fmt}: {[os.path.basename(f) for f in files]}")
    jf = sorted(glob.glob(os.path.join(HOME, "data", "*", "*.json")))
    check(bool(jf), "sidecar JSON written")
    if jf:
        d = json.load(open(jf[-1]))
        check("ExposureTime" in d.get("metadata", {}) and d["camera"]["model"] == w.caps.model, "sidecar has metadata + camera")
    csvs = glob.glob(os.path.join(HOME, "data", "*", "captures.csv"))
    check(bool(csvs) and len(open(csvs[0]).read().strip().splitlines()) == 1 + len(w.caps.still_formats),
          "captures.csv has one row per capture")

    # manual exposure + lock
    w.sw_auto.setChecked(False)
    pump(0.3)
    w.sw_ae.setChecked(False)
    w.rows["shutter_us"].set_value(40000, emit=True)
    w.rows["gain"].set_value(2.0, emit=True)
    pump(0.6)
    md = w.last_md
    check(abs(md.get("ExposureTime", 0) - 40000) < 2000 and abs(md.get("AnalogueGain", 0) - 2.0) < 0.05,
          f"manual exposure reaches the camera (got {md.get('ExposureTime')} us, gain {md.get('AnalogueGain')})")
    shot("03_manual_en")
    w.sw_ae.setChecked(True)
    w.sw_auto.setChecked(True)
    pump(0.5)
    w.lock_current()
    pump(0.5)
    check(not cfg["auto"] and not cfg["ae_auto"] and not cfg["awb_auto"], "lock turns auto off with live values")
    w.sw_auto.setChecked(True)

    # overlays
    for k in ("histogram", "focus_meter", "peaking"):
        cfg[k] = True
    cfg["grid"] = "thirds"
    w._send_settings()
    pump(0.8)
    shot("04_overlays_en")
    cfg["peaking"] = False
    cfg["focus_meter"] = False
    cfg["grid"] = "off"
    w._send_settings()

    # background correction: off by default, reference, edges like the centre, survives in the sidecar
    check(cfg["flat_field"] is False and not w.rows["flat_field"].isEnabled(), "background correction is off and locked without a reference")
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Ok)
    w.take_flat()
    ok = wait(lambda: w.flat_when, 10) and cfg["flat_field"]
    if REAL and not ok:
        print("OK   background picture refused (the real scene is not empty): " + w.preview.toast_text)
        w.flat_when = "test"
    else:
        check(ok, "background picture taken, correction on")
    pump(0.5)
    w.tabs.setCurrentIndex(1)
    w.tabs.widget(1).verticalScrollBar().setValue(700)
    shot("09_flat_field_en")
    w.tabs.setCurrentIndex(0)
    n0 = len(captures)
    w.set_key("photo_format", "jpg", "none")
    w.on_shutter()
    check(wait(lambda: len(captures) > n0, 20), "photo with correction")
    side = json.load(open(os.path.splitext(captures[-1]["files"][0])[0] + ".json"))
    if ok:
        check(side.get("flat_field", {}).get("applied") is True, "sidecar says that the photo was corrected")
    w.rows["flat_field"].setChecked(False)
    pump(0.3)

    # video
    w.set_mode("video")
    pump(0.8)
    shot("05_video_en")
    for vf in w.caps.video_formats:
        cfg["video_format"] = vf
        cfg["video_size"] = "1280x720"
        cfg["video_fps"] = 30
        n0 = len(captures)
        w.on_shutter()
        check(wait(lambda: w.recording, 5), f"recording starts ({vf})")
        pump(1.2)
        if vf == w.caps.video_formats[0]:
            shot("06_recording_en")
            w.on_side()  # snapshot while recording
            check(wait(lambda: any(c["kind"] == "snapshot" for c in captures[n0:]), 5), "snapshot while recording")
        w.on_shutter()
        ok = wait(lambda: any(c["kind"] == "video" for c in captures[n0:]), 8)
        vid = [c for c in captures[n0:] if c["kind"] == "video"]
        f = vid[-1]["files"][0] if vid else ""
        check(ok and os.path.exists(f) and os.path.getsize(f) > 10000, f"video saved {os.path.basename(f)} ({os.path.getsize(f) if f and os.path.exists(f) else 0} B)")

    # time-lapse 3 shots, 1 s
    w.set_mode("timelapse")
    cfg["tl_interval_s"] = 1.0
    cfg["tl_count"] = 3
    cfg["tl_make_video"] = True
    pump(0.5)
    shot("07_timelapse_en")
    w.on_shutter()
    check(wait(lambda: w.tl.get("running"), 5), "time-lapse starts")
    pump(1.2)
    shot("08_timelapse_running_en")
    check(wait(lambda: not w.tl.get("running"), 20), "time-lapse finishes by itself")
    tl_dirs = glob.glob(os.path.join(HOME, "data", "*", "timelapse_*"))
    shots = glob.glob(os.path.join(tl_dirs[0], "TL_*.jpg")) if tl_dirs else []
    mp4 = glob.glob(os.path.join(tl_dirs[0], "*.mp4")) if tl_dirs else []
    check(len(shots) == 3 and len(mp4) == 1, f"time-lapse: {len(shots)} photos + {len(mp4)} video")

    # presets
    QInputDialog.getText = staticmethod(lambda *a, **k: ("10x objective", True))
    w.save_preset()
    check("10x objective" in cfg["presets"], "preset saved")

    # Thai
    w.set_mode("photo")
    w.toggle_lang()
    pump(0.5)
    shot("10_photo_th")
    for i, name in enumerate(["camera", "image", "save", "tools"]):
        w.tabs.setCurrentIndex(i)
        shot(f"11_tab_{name}_th")
        bad = clipped_widgets()
        check(not bad, f"no clipped text on tab {name} (TH)" + ("" if not bad else ": " + "; ".join(bad[:4])))
    w.tabs.setCurrentIndex(0)
    w.toggle_lang()

    # config persisted
    w._save_cfg()
    saved = json.load(open(os.path.join(HOME, ".config", "picamvision.json")))
    check(saved.get("presets", {}).get("10x objective") is not None, "config file saved with preset")

    print("\nscreenshots in", OUT)
    print("RESULT:", "PASS" if not problems else f"{len(problems)} problem(s)")
    w.close()
    app.quit()


QTimer.singleShot(100, run)
app.exec_()
sys.exit(1 if problems else 0)
