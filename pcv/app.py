"""Command line entry point."""
import argparse
import os
import sys
import time

from .brand import APP_ID, APP_NAME, VERSION

LOG_PATH = os.path.expanduser(f"~/.{APP_ID}.log")


def make_logger(verbose=False):
    def log(msg):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        if verbose:
            print(line, flush=True)
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass
    return log


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog=APP_ID, description=f"{APP_NAME} {VERSION} – camera app for Raspberry Pi cameras")
    p.add_argument("--demo", action="store_true", help="use the simulated camera (no hardware needed)")
    p.add_argument("--camera", type=int, default=None, help="camera number (0 or 1 on a Pi 5)")
    p.add_argument("--lang", choices=["en", "th"], default=None, help="interface language")
    p.add_argument("--fullscreen", action="store_true", help="start in full screen")
    p.add_argument("--window", action="store_true", help="start in a normal window (not maximised)")
    p.add_argument("--reset", action="store_true", help="start with default settings")
    p.add_argument("--list-cameras", action="store_true", help="print the cameras found and exit")
    p.add_argument("--verbose", action="store_true", help="print the log to the terminal")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    return p.parse_args(argv)


def list_cameras():
    try:
        from picamera2 import Picamera2
    except Exception as e:
        print(f"Picamera2 is not available: {e}")
        return 1
    from .camera_db import friendly_name
    cams = Picamera2.global_camera_info()
    if not cams:
        print("No camera found.")
        return 1
    for c in cams:
        print(f"#{c.get('Num')}: {friendly_name(c.get('Model'))} ({c.get('Model')}) {c.get('Id', '')}")
    return 0


def main(argv=None):
    args = parse_args(argv)
    if args.list_cameras:
        return list_cameras()
    log = make_logger(args.verbose)
    log(f"[app] {APP_NAME} {VERSION} starting (python {sys.version.split()[0]})")

    from . import config as cfgmod
    cfg = cfgmod.load()
    if args.reset:
        cfg = cfgmod.reset(cfg)
    if args.camera is not None:
        cfg["camera_num"] = args.camera
    if args.lang:
        cfg["lang"] = args.lang

    # PyQt5 aborts on an exception inside a Qt callback; log it and keep the app running instead
    import traceback

    def _hook(et, ev, tb):
        log("[error] " + "".join(traceback.format_exception(et, ev, tb)))
        sys.__stderr__.write("".join(traceback.format_exception(et, ev, tb)))
    sys.excepthook = _hook

    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv if argv is None else [APP_ID] + list(argv))
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setDesktopFileName(APP_ID)

    from .main_window import MainWindow
    w = MainWindow(cfg, demo=args.demo, log=log)
    scr = app.primaryScreen().availableGeometry()
    if args.fullscreen:
        w.showFullScreen()
    elif args.window or scr.width() > 1400:
        w.resize(min(1280, scr.width()), min(760, scr.height()))
        w.show()
    else:
        w.showMaximized()
    rc = app.exec_()
    log(f"[app] exit {rc}")
    return rc
