#!/usr/bin/env python3
"""PiCamVision hardware test – run on the Raspberry Pi with the camera connected.

It checks what the app does with the real camera (live view, every control, every photo
and video format, autofocus, long exposure, time-lapse, files/JSON/CSV), measures speed,
and packs a report you can send back as feedback:

    python3 tools/pcv_hwtest.py                 # standard test, ~3-5 min per camera
    python3 tools/pcv_hwtest.py --quick         # ~1-2 min
    python3 tools/pcv_hwtest.py --full --gui --ask   # everything + the app window + your opinion

Close CiliaScope / rpicam-hello first (one program per camera).
Result: ~/PiCamVision_hwtest_<date>/report.md and picamvision_hwtest_<host>_<date>.tar.gz
"""
import argparse
import glob
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HWTEST_VERSION = "1.1"

PASS, WARN, FAIL, SKIP, INFO = "PASS", "WARN", "FAIL", "SKIP", "INFO"


# ============================================================== helpers
class Report:
    def __init__(self, out):
        self.out = out
        self.results = []
        self.system = {}
        self.cameras = {}
        self.answers = {}
        self.logf = open(os.path.join(out, "hwtest.log"), "a", encoding="utf-8")

    def log(self, msg):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        self.logf.write(line + "\n")
        self.logf.flush()

    def add(self, cam, tid, name, status, detail="", data=None, secs=None):
        r = {"camera": cam, "id": tid, "name": name, "status": status, "detail": detail,
             "data": data or {}, "secs": round(secs, 2) if secs is not None else None}
        self.results.append(r)
        mark = {PASS: "  ok ", WARN: " warn", FAIL: " FAIL", SKIP: " skip", INFO: " info"}[status]
        print(f"[{mark}] {tid:<6} {name}" + (f" – {detail}" if detail else ""), flush=True)
        self.log(f"{status} {tid} {name} {detail} {json.dumps(data or {}, default=str)[:2000]}")
        return r

    def run(self, cam, tid, name, fn, *a, **kw):
        t0 = time.time()
        try:
            res = fn(*a, **kw)
            if res is None:
                res = (PASS, "", {})
            status, detail, data = (list(res) + ["", {}])[:3]
        except Exception as e:
            status, detail, data = FAIL, f"{type(e).__name__}: {e}", {"traceback": traceback.format_exc()[-3000:]}
        return self.add(cam, tid, name, status, detail, data, time.time() - t0)


def sh(cmd, timeout=30):
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
        return (r.stdout + r.stderr).strip()
    except Exception as e:
        return f"<{type(e).__name__}: {e}>"


def read_file(p, limit=20000):
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def pkg_version(name):
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:
        return None


def ffprobe(path):
    if not shutil.which("ffprobe"):
        return None
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                            "stream=codec_name,width,height,nb_read_frames,avg_frame_rate,r_frame_rate:format=duration,format_name",
                            "-of", "json", path], capture_output=True, text=True, timeout=120,
                           stdin=subprocess.DEVNULL)
        d = json.loads(r.stdout or "{}")
        if r.stderr.strip():
            d["stderr"] = r.stderr.strip()[:300]
        return d
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def frac(s):
    try:
        a, b = str(s).split("/")
        return float(a) / float(b) if float(b) else 0.0
    except Exception:
        return 0.0


# ============================================================== system
def system_info(rep):
    s = {}
    s["hwtest_version"] = HWTEST_VERSION
    try:
        sys.path.insert(0, ROOT)
        from pcv.brand import VERSION
        s["app_version"] = VERSION
    except Exception as e:
        s["app_version"] = f"? ({e})"
    s["host"] = socket.gethostname()
    s["pi_model"] = read_file("/proc/device-tree/model").strip("\x00\n ") or platform.machine()
    os_rel = dict(l.split("=", 1) for l in read_file("/etc/os-release").splitlines() if "=" in l)
    s["os"] = os_rel.get("PRETTY_NAME", "").strip('"') or platform.platform()
    s["kernel"] = platform.release()
    s["python"] = sys.version.split()[0]
    s["memory_mb"] = None
    for l in read_file("/proc/meminfo").splitlines():
        if l.startswith("MemTotal"):
            s["memory_mb"] = int(l.split()[1]) // 1024
    vers = {}
    for mod, pkg in (("picamera2", "picamera2"), ("PyQt5", "PyQt5"), ("cv2", "opencv-python"), ("numpy", "numpy"),
                     ("PIL", "Pillow"), ("av", "av"), ("simplejpeg", "simplejpeg"), ("piexif", "piexif")):
        try:
            m = __import__(mod)
            vers[mod] = getattr(m, "__version__", None) or pkg_version(pkg) or "installed"
            if mod == "PyQt5":
                from PyQt5.QtCore import PYQT_VERSION_STR, QT_VERSION_STR
                vers[mod] = f"PyQt {PYQT_VERSION_STR} / Qt {QT_VERSION_STR}"
            if mod == "cv2":
                vers[mod] += f" ({os.path.dirname(m.__file__)})"
        except Exception as e:
            vers[mod] = f"MISSING ({type(e).__name__})"
    s["python_modules"] = vers
    s["dpkg"] = sh("dpkg-query -W -f='${Package} ${Version}\\n' python3-picamera2 libcamera0.* libcamera0 "
                   "rpicam-apps rpicam-apps-lite python3-pyqt5 python3-opencv python3-av ffmpeg 2>/dev/null")
    s["rpicam_version"] = sh("rpicam-hello --version 2>&1 | head -5")
    s["list_cameras"] = sh("rpicam-hello --list-cameras 2>&1 | head -60", timeout=40)
    cfg = read_file("/boot/firmware/config.txt") or read_file("/boot/config.txt")
    s["config_txt_camera"] = [l for l in cfg.splitlines()
                              if any(k in l for k in ("camera", "dtoverlay", "cma", "display_auto", "gpu_mem"))
                              and not l.strip().startswith("#")]
    s["temp_start"] = sh("vcgencmd measure_temp 2>/dev/null") or read_file("/sys/class/thermal/thermal_zone0/temp").strip()
    s["throttled_start"] = sh("vcgencmd get_throttled 2>/dev/null")
    du = shutil.disk_usage(os.path.expanduser("~"))
    s["disk_free_gb"] = round(du.free / 1e9, 1)
    s["display"] = {"DISPLAY": os.environ.get("DISPLAY"), "WAYLAND_DISPLAY": os.environ.get("WAYLAND_DISPLAY"),
                    "XDG_SESSION_TYPE": os.environ.get("XDG_SESSION_TYPE")}
    s["screen"] = sh("xrandr --current 2>/dev/null | grep '\\*' | head -3") or sh("wlr-randr 2>/dev/null | grep current | head -3")
    s["other_camera_users"] = sh("pgrep -a -f 'ciliascope|hailopieye|rpicam-|libcamera' | grep -v pcv_hwtest | head")
    rep.system = s
    issues = [k for k, v in vers.items() if str(v).startswith("MISSING") and k in ("picamera2", "PyQt5", "numpy", "PIL")]
    rep.add("-", "S1", "System information", INFO,
            f"{s['pi_model']} · {s['os']} · app {s['app_version']} · Python {s['python']}", s)
    rep.add("-", "S2", "Required Python modules", FAIL if issues else PASS,
            ("missing: " + ", ".join(issues)) if issues else "picamera2, PyQt5, numpy, Pillow present",
            vers)
    opt = [k for k in ("cv2", "av") if str(vers.get(k, "")).startswith("MISSING")]
    rep.add("-", "S3", "Optional modules (OpenCV, PyAV)", WARN if opt else PASS,
            ("missing: " + ", ".join(opt) + " – some features slower/unavailable") if opt else "present")
    if "cv2" in vers and "site-packages" in str(vers["cv2"]) or "/usr/local/" in str(vers.get("cv2")):
        rep.add("-", "S4", "OpenCV from pip", WARN, "pip opencv-python may break PyQt5 windows; prefer python3-opencv")
    if s["other_camera_users"]:
        rep.add("-", "S5", "Other camera programs running", WARN, s["other_camera_users"][:200])
    if s["disk_free_gb"] < 2:
        rep.add("-", "S6", "Free disk space", WARN, f"{s['disk_free_gb']} GB")


# ============================================================== camera tests
class CamTests:
    def __init__(self, rep, num, args, out):
        self.rep, self.num, self.args, self.out = rep, num, args, out
        self.dir = os.path.join(out, f"cam{num}")
        os.makedirs(self.dir, exist_ok=True)
        self.b = None
        self.caps = None
        from pcv import config as cfgmod
        self.cfg = cfgmod.load("/nonexistent-defaults")
        self.cfg["save_dir"] = os.path.join(self.dir, "data")
        self.log_lines = []

    def R(self, tid, name, fn, *a, **kw):
        if tid != "C1" and (self.b is None or self.b.picam2 is None):   # an earlier test lost the camera
            try:
                from pcv.backend_picam2 import Picam2Backend
                self.b = Picam2Backend(log=self.blog)
                self.caps = self.b.open(self.num, "")
                self.b.configure("photo", self.cfg)
            except Exception as e:
                return self.rep.add(self.num, tid, name, FAIL, f"camera could not be reopened: {e}")
        return self.rep.run(self.num, tid, name, fn, *a, **kw)

    def blog(self, m):
        self.log_lines.append(m)
        self.rep.log(f"[cam{self.num}] {m}")

    def frames(self, n=10):
        md = {}
        for _ in range(n):
            _, md = self.b.read()
        return md

    def settle(self, cond, max_frames=40):
        md = {}
        for i in range(max_frames):
            _, md = self.b.read()
            if cond(md):
                return True, md, i + 1
        return False, md, max_frames

    # ---------------------------------------------------------- tests
    def t_open(self):
        from pcv.backend_picam2 import Picam2Backend
        self.b = Picam2Backend(log=self.blog)
        t0 = time.time()
        self.caps = c = self.b.open(self.num, "")
        dt = time.time() - t0
        data = {"model": c.model, "name": c.name, "sensor_size": c.sensor_size, "modes": c.modes,
                "has_af": c.has_af, "has_raw": c.has_raw, "platform": c.platform, "encoder": c.encoder,
                "still_formats": c.still_formats, "video_formats": c.video_formats, "tunings": c.tunings,
                "hdr_modes": c.hdr_modes, "controls": {k: [str(x) for x in v] for k, v in c.controls.items()}}
        self.rep.cameras[self.num] = data
        return PASS, f"{c.summary()} · {len(c.modes)} modes · AF {c.has_af} · opened in {dt:.1f} s", data

    def t_live_photo(self):
        main = self.b.configure("photo", self.cfg)
        secs = 3 if self.args.quick else 6
        self.frames(5)
        n, t0, shape, md = 0, time.time(), None, {}
        while time.time() - t0 < secs:
            rgb, md = self.b.read()
            shape = rgb.shape
            n += 1
        fps = n / (time.time() - t0)
        need = {"ExposureTime", "AnalogueGain", "ColourGains", "SensorTimestamp"}
        missing = sorted(need - set(md))
        status = PASS if fps >= 10 and not missing else WARN
        return status, f"{fps:.1f} fps at {shape[1]}x{shape[0]}" + (f", metadata missing {missing}" if missing else ""), \
            {"fps": round(fps, 2), "main": main, "shape": shape, "metadata_keys": sorted(md)}

    def t_auto_exposure(self):
        from pcv.controls import build_controls
        self.b.set_controls(build_controls(dict(self.cfg, auto=True), self.caps, "photo"))
        md = [self.frames(1) for _ in range(20)]
        e = [m.get("ExposureTime", 0) for m in md]
        g = [round(m.get("AnalogueGain", 0), 2) for m in md]
        return INFO, f"auto: {e[-1]} us, gain {g[-1]}, {md[-1].get('ColourTemperature', '?')} K, lux {md[-1].get('Lux', '?')}", \
            {"exposure": e, "gain": g, "last": {k: str(v) for k, v in md[-1].items()}}

    def t_manual_exposure(self):
        from pcv.controls import build_controls
        out = {}
        worst = PASS
        from pcv.controls import clamp, ctrl_range
        for exp, gain in ((10000, 2.0), (33333, 1.0), (2000, 4.0)):
            c = dict(self.cfg, auto=False, ae_auto=False, shutter_us=exp, gain=gain)
            gain = max(1.0, float(clamp(gain, ctrl_range(self.caps, "AnalogueGain"))))  # sensor minimum
            self.b.set_controls(build_controls(c, self.caps, "photo"))
            ok, md, n = self.settle(lambda m: abs(m.get("ExposureTime", 0) - exp) <= max(0.06 * exp, 60)
                                    and abs(m.get("AnalogueGain", 0) - gain) <= 0.1 * gain, 40)
            out[f"{exp}us_x{gain}"] = {"got_exposure": md.get("ExposureTime"), "got_gain": md.get("AnalogueGain"),
                                       "frames": n, "ok": ok}
            if not ok:
                worst = FAIL
        # back to auto: the exposure must move again
        self.b.set_controls(build_controls(dict(self.cfg, auto=True), self.caps, "photo"))
        md = self.frames(15)
        out["back_to_auto"] = {"exposure": md.get("ExposureTime"), "gain": md.get("AnalogueGain")}
        det = ", ".join(f"{k}: {'ok' if v['ok'] else 'got ' + str(v['got_exposure']) + 'us x' + str(round(v['got_gain'] or 0, 2))} ({v['frames']} fr)"
                        for k, v in out.items() if "ok" in v)
        return worst, det, out

    def t_manual_wb(self):
        from pcv.controls import build_controls, has
        if not has(self.caps, "ColourGains"):
            return SKIP, "camera has no ColourGains (mono?)", {}
        c = dict(self.cfg, auto=False, awb_auto=False, red_gain=1.5, blue_gain=2.5)
        self.b.set_controls(build_controls(c, self.caps, "photo"))
        ok, md, n = self.settle(lambda m: m.get("ColourGains") and abs(m["ColourGains"][0] - 1.5) < 0.06
                                and abs(m["ColourGains"][1] - 2.5) < 0.06, 30)
        res = {"got": md.get("ColourGains"), "frames": n}
        self.b.set_controls(build_controls(dict(self.cfg, auto=True), self.caps, "photo"))
        md2 = self.frames(15)
        res["auto_after"] = md2.get("ColourGains")
        return (PASS if ok else FAIL), f"ColourGains -> {md.get('ColourGains')} in {n} frames", res

    def t_image_controls(self):
        from pcv.controls import build_controls
        before = len([l for l in self.log_lines if "refused" in l or "failed" in l])
        looks = [dict(brightness=0.3, contrast=1.5, saturation=0.0, sharpness=4.0, denoise=0),
                 dict(brightness=-0.3, contrast=0.6, saturation=2.0, sharpness=0.0, denoise=2),
                 dict(brightness=0.0, contrast=1.0, saturation=1.0, sharpness=1.0, denoise=-1)]
        for lk in looks:
            self.b.set_controls(build_controls(dict(self.cfg, **lk), self.caps, "photo"))
            self.frames(4)
        refused = [l for l in self.log_lines if "refused" in l or "failed" in l][before:]
        return (WARN if refused else PASS), ("refused: " + "; ".join(refused[:3])) if refused else \
            "brightness, contrast, saturation, sharpness, noise reduction accepted", {"refused": refused}

    def t_zoom(self):
        from pcv.controls import build_controls, has
        if not has(self.caps, "ScalerCrop"):
            return SKIP, "no ScalerCrop", {}
        self.b.set_controls(build_controls(dict(self.cfg, zoom=2.0), self.caps, "photo"))
        md = self.frames(8)
        sc = md.get("ScalerCrop")
        self.b.set_controls(build_controls(dict(self.cfg, zoom=1.0), self.caps, "photo"))
        md1 = self.frames(8)
        sc1 = md1.get("ScalerCrop")
        if not sc or not sc1:
            return WARN, "ScalerCrop not in metadata", {"zoom2": sc, "zoom1": sc1}
        ratio = sc1[2] / max(1, sc[2])
        return (PASS if 1.8 <= ratio <= 2.2 else WARN), f"2x crop width {sc[2]} vs {sc1[2]} (ratio {ratio:.2f})", \
            {"zoom2": sc, "zoom1": sc1}

    def t_hdr(self):
        from pcv.controls import build_controls
        if len(self.caps.hdr_modes) < 2:
            return SKIP, "no HdrMode (Pi 5 on-board HDR only)", {}
        res = {}
        for m in self.caps.hdr_modes:
            self.b.set_controls(build_controls(dict(self.cfg, hdr=m), self.caps, "photo"))
            md = self.frames(10)
            res[m] = md.get("HdrMode", "?")
        self.b.set_controls(build_controls(dict(self.cfg, hdr=0), self.caps, "photo"))
        return PASS, f"modes {self.caps.hdr_modes} -> metadata {res}", res

    def t_autofocus(self):
        from pcv.controls import build_controls
        if not self.caps.has_af:
            return SKIP, "fixed or manual-focus lens", {}
        t0 = time.time()
        ok = self.b.autofocus()
        dt = time.time() - t0
        md = self.frames(3)
        sweep = {}
        for lp in (0.0, 1.0, 3.0, 6.0, 10.0):
            c = dict(self.cfg, auto=False, af_mode=0, lens_pos=lp)
            self.b.set_controls(build_controls(c, self.caps, "photo"))
            _, m, _n = self.settle(lambda x: abs(x.get("LensPosition", -9) - lp) < 0.3, 25)
            sweep[lp] = {"lens": m.get("LensPosition"), "fom": m.get("FocusFoM")}
        self.b.set_controls(build_controls(dict(self.cfg, auto=True), self.caps, "photo"))
        moved = sum(1 for k, v in sweep.items() if v["lens"] is not None and abs(v["lens"] - k) < 0.3)
        st = PASS if ok and moved >= 4 else WARN
        return st, f"AF cycle {'focused' if ok else 'not focused'} in {dt:.1f} s, lens at {md.get('LensPosition')}; " \
                   f"manual sweep reached {moved}/5 positions", {"af_ok": ok, "af_secs": dt, "sweep": sweep}

    def _check_image(self, path, size):
        if path.endswith(".dng"):
            with open(path, "rb") as f:
                head = f.read(4)
            ok = head in (b"II*\x00", b"MM\x00*") and os.path.getsize(path) > 200_000
            return ok, "DNG header ok" if ok else f"bad DNG header {head!r}"
        from PIL import Image
        with Image.open(path) as im:
            im.load()
            ok = abs(im.size[0] - size[0]) <= 2 and abs(im.size[1] - size[1]) <= 2
            if ok:
                small = im.convert("RGB")
                small.thumbnail((640, 640))
                small.save(os.path.join(self.out, "samples", f"cam{self.num}_{os.path.basename(path)}.jpg"), quality=85)
            return ok, f"{im.size[0]}x{im.size[1]} {im.mode}"

    def t_stills(self):
        from pcv.controls import build_controls
        from pcv.worker import still_size
        res, bad = {}, []
        for fmt in self.caps.still_formats:
            c = dict(self.cfg, photo_format=fmt)
            base = os.path.join(self.dir, "still_" + fmt.replace("+", "_"))
            t0 = time.time()
            files, md, real = self.b.capture_still(base, fmt, c, build_controls(c, self.caps, "photo", for_still=True),
                                                   still_size(c, self.caps))
            dt = time.time() - t0
            info = {"secs": round(dt, 2), "files": {}}
            for f in files:
                ok, msg = self._check_image(f, real)
                info["files"][os.path.basename(f)] = {"bytes": os.path.getsize(f), "ok": ok, "check": msg}
                if not ok:
                    bad.append(f"{fmt}: {msg}")
            res[fmt] = info
        det = ", ".join(f"{k} {v['secs']}s" for k, v in res.items())
        return (FAIL if bad else PASS), (("problems: " + "; ".join(bad)) if bad else det), res

    def t_still_sizes(self):
        from pcv.controls import build_controls
        from pcv.formats import still_sizes_for
        from pcv.worker import still_size
        res, bad = {}, []
        for key, sz in still_sizes_for(self.caps.sensor_size):
            c = dict(self.cfg, photo_size=key)
            files, md, real = self.b.capture_still(os.path.join(self.dir, "size_" + key), "jpg", c,
                                                   build_controls(c, self.caps, "photo", for_still=True), still_size(c, self.caps))
            ok, msg = self._check_image(files[0], sz)
            res[key] = msg
            if not ok:
                bad.append(f"{key}: {msg}")
        return (FAIL if bad else PASS), (("; ".join(bad)) if bad else ", ".join(res.values())), res

    def t_long_exposure(self, secs):
        from pcv.controls import build_controls
        from pcv.worker import still_size
        lo, hi, _ = self.caps.controls.get("ExposureTime", (0, 1_000_000, 0))
        want = int(secs * 1e6)
        exp = int(min(want, hi or want))
        c = dict(self.cfg, auto=False, ae_auto=False, shutter_us=exp, gain=1.0)
        t0 = time.time()
        files, md, real = self.b.capture_still(os.path.join(self.dir, f"long_{secs}s"), "jpg", c,
                                               build_controls(c, self.caps, "photo", for_still=True), still_size(c, self.caps))
        dt = time.time() - t0
        got = md.get("ExposureTime", 0)
        ok = abs(got - exp) <= 0.05 * exp
        self.b.set_controls(build_controls(dict(self.cfg, auto=True), self.caps, "photo"))
        if ok and exp < 0.95 * want:
            return WARN, f"the camera reports a maximum of {exp / 1e6:.2f} s (wanted {secs} s)", {"max": hi, "got": got}
        return (PASS if ok else FAIL), f"asked {exp / 1e6:.2f} s, got {got / 1e6:.2f} s, capture took {dt:.1f} s", \
            {"asked": exp, "got": got, "elapsed": dt}

    def t_tunings(self):
        if not self.caps.tunings:
            return SKIP, "no alternative tuning files installed for this sensor", {}
        from pcv.backend_picam2 import Picam2Backend
        from pcv.controls import build_controls
        from pcv.worker import still_size
        res = {}
        look = {"default": self.frames(20)}
        self.b.close()
        for fn, label in self.caps.tunings:
            b = Picam2Backend(log=self.blog)
            try:
                caps = b.open(self.num, fn)
                b.configure("photo", self.cfg)
                for _ in range(20):
                    _, look[fn] = b.read()
                files, md, real = b.capture_still(os.path.join(self.dir, "tuning_" + fn.replace(".json", "")), "jpg",
                                                  self.cfg, build_controls(self.cfg, caps, "photo", for_still=True),
                                                  still_size(dict(self.cfg, photo_size="half"), caps))
                self._check_image(files[0], real)
                res[fn] = f"ok ({caps.tuning or 'NOT loaded'})"
            except Exception as e:
                res[fn] = f"{type(e).__name__}: {e}"
            finally:
                b.close()
        self.b = Picam2Backend(log=self.blog)
        self.caps = self.b.open(self.num, "")
        self.b.configure("photo", self.cfg)
        bad = [k for k, v in res.items() if not v.startswith("ok") or "NOT loaded" in v]
        res["look"] = {k: {x: m.get(x) for x in ("ColourGains", "ColourTemperature", "ColourCorrectionMatrix")}
                       for k, m in look.items()}
        return (FAIL if bad else PASS), "; ".join(f"{k}: {v}" for k, v in res.items() if k != "look"), res

    def t_live_vs_saved(self):
        """Colour of the live view just before a photo, of the photo, and just after it."""
        import numpy as np
        from PIL import Image
        from pcv.controls import build_controls
        from pcv.worker import still_size

        def mean(a):
            return [round(float(a[..., i].mean()), 1) for i in range(3)]
        for _ in range(60):
            a, md0 = self.b.read()
        res = {"before": mean(a), "gains_before": md0.get("ColourGains")}
        files, md, _ = self.b.capture_still(os.path.join(self.dir, "colour"), "png", self.cfg,
                                            build_controls(self.cfg, self.caps, "photo", for_still=True),
                                            still_size(dict(self.cfg, photo_size="half"), self.caps))
        with Image.open(files[0]) as im:
            res["photo"] = mean(np.asarray(im.convert("RGB")))
        res["gains_photo"] = md.get("ColourGains")
        res["after"], res["gains_after"] = [], []
        for i in range(90):
            a, m = self.b.read()
            if i % 15 == 0:
                res["after"].append(mean(a))
                res["gains_after"].append(m.get("ColourGains"))
        off = max(abs(x - y) for x, y in zip(res["before"], res["photo"]))
        drift = max(abs(x - y) for x, y in zip(res["before"], res["after"][0]))
        return (WARN if off > 20 or drift > 20 else PASS), \
            f"live {res['before']}, photo {res['photo']}, live again {res['after'][0]} -> {res['after'][-1]}", res

    def t_video_colours(self):
        """The live view must show the same colours in photo and video mode (red/blue not swapped)."""
        self.b.configure("photo", self.cfg)
        for _ in range(25):
            a, _md = self.b.read()
        self.b.configure("video", dict(self.cfg, mode="video"))
        for _ in range(25):
            v, _md = self.b.read()
        p = [round(float(a[..., i].mean()), 1) for i in range(3)]
        q = [round(float(v[..., i].mean()), 1) for i in range(3)]
        dp, dq = p[0] - p[2], q[0] - q[2]
        swapped = abs(dp) > 12 and dp * dq < 0
        det = f"mean RGB photo {p}, video {q}"
        if abs(dp) <= 12:
            return INFO, det + " (scene too neutral to judge; point at something coloured)", {"photo": p, "video": q}
        return (FAIL if swapped else PASS), det + (" – red and blue look swapped" if swapped else ""), {"photo": p, "video": q}

    def _video_plan(self):
        from pcv.formats import VIDEO_FORMATS, max_fps_for, size_text, video_sizes_for
        plan = []
        for vf in self.caps.video_formats:
            codec = VIDEO_FORMATS[vf][1]
            sizes = video_sizes_for(self.caps.sensor_size, codec)
            sz = (1920, 1080) if (1920, 1080) in sizes else sizes[-1]
            plan.append((vf, sz, int(min(30, max_fps_for(sz, self.caps.modes)))))
        if not self.args.quick and "mp4_h264" in self.caps.video_formats:
            for sz in ((1280, 720), (640, 480)):
                mx = int(max_fps_for(sz, self.caps.modes))
                fps = max([f for f in (60, 90, 120) if f <= mx] or [0])
                if fps:
                    plan.append(("mp4_h264", sz, fps))
                    break
            if "mkv_mjpeg" in self.caps.video_formats:
                sizes = video_sizes_for(self.caps.sensor_size, "mjpeg")
                big = sizes[-1]
                if big[0] > 1920:
                    plan.append(("mkv_mjpeg", big, int(min(30, max_fps_for(big, self.caps.modes)))))
        return [(vf, size_text(sz), fps) for vf, sz, fps in plan]

    def t_video(self, vf, size, fps, snapshot=False):
        from pcv.formats import VIDEO_FORMATS, parse_size
        secs = 3 if self.args.quick else 6
        c = dict(self.cfg, mode="video", video_format=vf, video_size=size, video_fps=fps)
        self.b.configure("video", c)
        self.frames(5)
        path = os.path.join(self.dir, f"video_{vf}_{size}_{fps}.{VIDEO_FORMATS[vf][2]}")
        self.b.start_recording(path, c)
        n, t0 = 0, time.time()
        snap = None
        while time.time() - t0 < secs:
            self.b.read()
            n += 1
            if snapshot and snap is None and time.time() - t0 > 1:
                snap = self.b.snapshot(os.path.join(self.dir, "snapshot"), c)
        rec_secs = time.time() - t0
        self.b.stop_recording()
        live_fps = n / rec_secs
        size_b = os.path.getsize(path) if os.path.exists(path) else 0
        data = {"file": os.path.basename(path), "bytes": size_b, "live_fps": round(live_fps, 1), "secs": round(rec_secs, 2)}
        if snap:
            data["snapshot"] = os.path.basename(snap[0][0])
        if size_b < 10_000:
            return FAIL, f"file too small ({size_b} B)", data
        pr = ffprobe(path)
        data["ffprobe"] = pr
        status, det = PASS, ""
        w, h = parse_size(size)
        if pr and "streams" in pr and pr["streams"]:
            st = pr["streams"][0]
            frames = int(st.get("nb_read_frames") or 0)
            dur = float(pr.get("format", {}).get("duration") or 0)
            eff = frames / rec_secs
            data.update({"codec": st.get("codec_name"), "frames": frames, "duration": dur,
                         "avg_frame_rate": frac(st.get("avg_frame_rate")), "frames_per_s_recorded": round(eff, 1)})
            if st.get("width") != w or st.get("height") != h:
                status, det = FAIL, f"size {st.get('width')}x{st.get('height')} != {size}; "
            if eff < 0.85 * fps:
                status = WARN if status == PASS else status
                det += f"only {eff:.1f} of {fps} fps recorded (dropped frames); "
            if dur and abs(dur - rec_secs) > max(0.8, 0.2 * rec_secs):
                status = WARN if status == PASS else status
                det += f"duration {dur:.1f}s vs {rec_secs:.1f}s recorded; "
            det += f"{st.get('codec_name')} {st.get('width')}x{st.get('height')}, {frames} frames ≈ {eff:.1f} fps, " \
                   f"{size_b / 1e6:.1f} MB, live view {live_fps:.0f} fps"
        else:
            status, det = WARN, f"{size_b / 1e6:.1f} MB written; ffprobe could not read it ({str(pr)[:120]})"
        if not self.args.keep:
            try:
                os.remove(path)
            except OSError:
                pass
        return status, det, data

    def t_worker_flow(self):
        """The app's own worker thread end to end: photo + JSON + CSV, video, time-lapse + MP4."""
        from PyQt5.QtCore import QCoreApplication
        from pcv.worker import CameraWorker
        app = QCoreApplication.instance() or QCoreApplication([])
        self.b.close()
        cfg = dict(self.cfg, camera_num=self.num, mode="photo", tl_interval_s=1.0, tl_count=3, tl_make_video=True,
                   video_format=self.caps.video_formats[0] if self.caps.video_formats else "mp4_h264",
                   video_size="1280x720", video_fps=30, sample="hwtest", note="pcv_hwtest")
        events = {"captured": [], "failed": [], "messages": [], "tl": []}
        w = CameraWorker(cfg, demo=False, log=self.blog)
        w.opened.connect(lambda c: events.setdefault("opened", c))
        w.failed.connect(lambda k, m: events["failed"].append((k, m)))
        w.captured.connect(lambda r: events["captured"].append(r))
        w.message.connect(lambda l, t: events["messages"].append((l, t)))
        w.tl_state.connect(lambda s: events["tl"].append(s))
        w.frame.connect(lambda *a: w.frame_done())
        w.start()

        def wait(cond, t):
            t0 = time.time()
            while time.time() - t0 < t:
                app.processEvents()
                if cond():
                    return True
                time.sleep(0.02)
            return False
        res = {}
        try:
            if not wait(lambda: "opened" in events or events["failed"], 20):
                return FAIL, "worker did not open the camera", events
            if events["failed"]:
                return FAIL, f"worker failed: {events['failed']}", {}
            n0 = len(events["captured"])
            w.post("photo", cfg)
            wait(lambda: len(events["captured"]) > n0, 30)
            ph = events["captured"][-1] if len(events["captured"]) > n0 else None
            res["photo"] = ph["files"] if ph else None
            folder = ph["folder"] if ph else ""
            js = glob.glob(os.path.join(folder, "*.json"))
            csvf = os.path.join(folder, "captures.csv")
            res["sidecar"] = bool(js)
            res["csv"] = os.path.exists(csvf)
            if js:
                d = json.load(open(js[-1]))
                res["sidecar_keys"] = sorted(d.get("metadata", {}))
            cfg["mode"] = "video"
            w.post("reconfigure", cfg)
            w.post("record_start", cfg)
            time.sleep(0.1)
            wait(lambda: False, 3)
            n1 = len(events["captured"])
            w.post("record_stop", cfg)
            wait(lambda: len(events["captured"]) > n1, 15)
            res["video"] = events["captured"][-1]["files"] if len(events["captured"]) > n1 else None
            cfg["mode"] = "timelapse"
            w.post("reconfigure", cfg)
            w.post("tl_start", cfg)
            wait(lambda: any(not s.get("running", True) and s.get("done") is not None and "video" in s or
                                     (not s.get("running", True) and s.get("done", 0) >= 3) for s in events["tl"]), 60)
            last = [s for s in events["tl"] if not s.get("running", True)]
            res["timelapse"] = last[-1] if last else None
        finally:
            w.stop_thread()
            w.wait(8000)
            from pcv.backend_picam2 import Picam2Backend
            self.b = Picam2Backend(log=self.blog)
            self.caps = self.b.open(self.num, "")
            self.b.configure("photo", self.cfg)
        errs = [m for m in events["messages"] if m[0] == "error"]
        problems = []
        if not res.get("photo"):
            problems.append("no photo")
        if not (res.get("sidecar") and res.get("csv")):
            problems.append("JSON/CSV missing")
        if not res.get("video"):
            problems.append("no video")
        tl = res.get("timelapse") or {}
        if tl.get("done", 0) < 3:
            problems.append(f"time-lapse {tl.get('done', 0)}/3")
        if not tl.get("video"):
            problems.append("time-lapse MP4 missing")
        if errs:
            problems.append(f"errors: {errs[:2]}")
        return (FAIL if problems else PASS), ("; ".join(problems) if problems else
                                              "photo + JSON + CSV, video, time-lapse 3 shots + MP4"), \
            {k: (v if not isinstance(v, dict) else {kk: str(vv) for kk, vv in v.items()}) for k, v in res.items()}

    def t_stress(self):
        from pcv.controls import build_controls
        from pcv.worker import still_size
        self.b.configure("photo", self.cfg)
        t0, n, temps = time.time(), 0, []
        while time.time() - t0 < 60:
            self.b.read()
            n += 1
            if n % 150 == 0:
                temps.append(sh("vcgencmd measure_temp 2>/dev/null"))
        fps = n / (time.time() - t0)
        times = []
        for i in range(20):
            t1 = time.time()
            self.b.capture_still(os.path.join(self.dir, f"burst_{i:02d}"), "jpg", self.cfg,
                                 build_controls(self.cfg, self.caps, "photo", for_still=True), still_size(self.cfg, self.caps))
            times.append(round(time.time() - t1, 2))
        for f in glob.glob(os.path.join(self.dir, "burst_*")):
            os.remove(f)
        return PASS, f"60 s live view {fps:.1f} fps; 20 full-res JPEGs {min(times)}–{max(times)} s each", \
            {"fps": fps, "still_secs": times, "temps": temps, "throttled": sh("vcgencmd get_throttled 2>/dev/null")}

    # ---------------------------------------------------------- run
    def run(self):
        r = self.R("C1", "Open camera", self.t_open)
        if r["status"] == FAIL:
            return
        a = self.args
        try:
            self.R("C2", "Live view (photo mode)", self.t_live_photo)
            self.R("C3", "Auto exposure / white balance values", self.t_auto_exposure)
            self.R("C4", "Manual shutter and gain reach the sensor", self.t_manual_exposure)
            self.R("C5", "Manual white balance", self.t_manual_wb)
            self.R("C6", "Image look controls", self.t_image_controls)
            self.R("C7", "Digital zoom", self.t_zoom)
            self.R("C8", "HDR modes", self.t_hdr)
            self.R("C9", "Autofocus and lens position", self.t_autofocus)
            self.R("C10", "Photos in every format (full resolution)", self.t_stills)
            if not a.quick:
                self.R("C11", "Photo resolutions", self.t_still_sizes)
            self.R("C12", "Long exposure 1 s", self.t_long_exposure, 1)
            if a.full:
                self.R("C13", "Long exposure 10 s", self.t_long_exposure, 10)
            if not a.quick:
                self.R("C14", "Alternative tuning files", self.t_tunings)
            self.R("C15", "Live colours vs saved photo", self.t_live_vs_saved)
            self.R("V0", "Live colours: photo mode vs video mode", self.t_video_colours)
            for i, (vf, size, fps) in enumerate(self._video_plan()):
                self.R(f"V{i + 1}", f"Video {vf} {size} @ {fps} fps", self.t_video, vf, size, fps, snapshot=(i == 0))
            self.b.configure("photo", self.cfg)
            self.R("W1", "App worker: photo/JSON/CSV, video, time-lapse", self.t_worker_flow)
            if a.full:
                self.R("X1", "Stress: 60 s live view + 20 photos", self.t_stress)
        finally:
            if self.b:
                self.b.close()


# ============================================================== GUI + questions
def gui_test(rep, out, fake=False):
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        rep.add("-", "G1", "App window test", SKIP, "no desktop session (run from the Pi desktop, not SSH)")
        return
    env = dict(os.environ, **({"PCV_FAKE": "1"} if fake else {"PCV_REAL": "1"}))
    shots = os.path.join(out, "gui_screens")
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "ui_smoke.py"), shots], env=env,
                           capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
        txt = r.stdout + r.stderr
    except subprocess.TimeoutExpired as e:
        txt = (e.stdout or "") + "\nTIMEOUT"
        r = None
    with open(os.path.join(out, "gui_test.txt"), "w", encoding="utf-8") as f:
        f.write(txt)
    fails = [l for l in txt.splitlines() if l.startswith("FAIL")]
    ok = r is not None and r.returncode == 0
    rep.add("-", "G1", "App window test (all tabs, both languages, every format)", PASS if ok else FAIL,
            "all checks passed" if ok else ("; ".join(fails[:4]) or txt.strip().splitlines()[-1:][0] if txt.strip() else "no output"),
            {"fails": fails}, time.time() - t0)


QUESTIONS = [
    ("q_screen", "Which screen did you use (size in inches, resolution, touch or not)?"),
    ("q_live", "Was the live picture smooth and sharp enough? (y/n + comment)"),
    ("q_auto", "In Auto, were exposure and colours good? (y/n + comment)"),
    ("q_manual", "Did manual shutter/gain/white balance/focus behave as you expected? (y/n + comment)"),
    ("q_layout", "Did everything fit on the screen (nothing cut off, buttons big enough)? (y/n + comment)"),
    ("q_touch", "Touch: tapping, sliders, scrolling OK? (y/n/not used + comment)"),
    ("q_mouse", "Mouse and keyboard (shortcuts, wheel zoom, right-click) OK? (y/n/not used + comment)"),
    ("q_files", "Do the photos/videos open on your computer (JPEG/PNG/TIFF/DNG/MP4/MKV/AVI)? (y/n + which failed)"),
    ("q_thai", "Thai text readable and correct? (y/n + comment)"),
    ("q_confusing", "Anything confusing or hard to find?"),
    ("q_wish", "What should the next version add or change?"),
]


def ask_questions(rep):
    print("\n=== Your opinion (press Enter to skip a question) ===")
    for key, q in QUESTIONS:
        try:
            rep.answers[key] = input(f"{q}\n> ").strip()
        except EOFError:
            break


# ============================================================== report
def write_report(rep, out, args, t_start):
    rep.system["temp_end"] = sh("vcgencmd measure_temp 2>/dev/null")
    rep.system["throttled_end"] = sh("vcgencmd get_throttled 2>/dev/null")
    counts = {s: sum(1 for r in rep.results if r["status"] == s) for s in (PASS, WARN, FAIL, SKIP)}
    data = {"hwtest_version": HWTEST_VERSION, "args": vars(args), "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t_start)),
            "duration_s": round(time.time() - t_start, 1), "summary": counts, "system": rep.system,
            "cameras": rep.cameras, "results": rep.results, "answers": rep.answers}
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    s = rep.system
    L = [f"# PiCamVision hardware test – {s.get('host')} – {data['started']}", "",
         f"- App {s.get('app_version')} · hwtest {HWTEST_VERSION} · options: {' '.join(sys.argv[1:]) or '(standard)'}",
         f"- {s.get('pi_model')} · {s.get('os')} · kernel {s.get('kernel')} · Python {s.get('python')} · RAM {s.get('memory_mb')} MB",
         f"- Temperature {s.get('temp_start')} → {s.get('temp_end')} · throttled {s.get('throttled_start')} → {s.get('throttled_end')}",
         f"- Screen: {s.get('screen') or '?'} · session {s.get('display', {}).get('XDG_SESSION_TYPE')}",
         f"- **Result: {counts[PASS]} pass · {counts[WARN]} warn · {counts[FAIL]} fail · {counts[SKIP]} skipped** "
         f"in {data['duration_s'] / 60:.1f} min", ""]
    for num, c in rep.cameras.items():
        L.append(f"## Camera {num}: {c['name']} ({c['model']})")
        L.append(f"Sensor {c['sensor_size'][0]}×{c['sensor_size'][1]}, AF {c['has_af']}, RAW {c['has_raw']}, "
                 f"{c['platform']} ({c['encoder']} H.264), tunings: {', '.join(t[0] for t in c['tunings']) or '-'}")
        L.append("Modes: " + ", ".join(f"{m['size'][0]}×{m['size'][1]}@{m['fps']:.0f}{'' if m['crop_full'] else ' (crop)'}" for m in c["modes"]))
        L.append("")
    L += ["## Results", "", "| | Test | Status | Detail | s |", "|---|---|---|---|---|"]
    for r in rep.results:
        icon = {PASS: "✅", WARN: "⚠️", FAIL: "❌", SKIP: "⏭", INFO: "ℹ️"}[r["status"]]
        det = str(r["detail"]).replace("|", "/").replace("\n", " ")[:300]
        L.append(f"| {r['camera']} | {r['id']} {r['name']} | {icon} {r['status']} | {det} | {r['secs'] or ''} |")
    if rep.answers:
        L += ["", "## Your answers", ""]
        qd = dict(QUESTIONS)
        for k, v in rep.answers.items():
            L.append(f"- **{qd.get(k, k)}** {v or '–'}")
    L += ["", "## System details", "", "```", s.get("list_cameras", ""), "", "\n".join(s.get("config_txt_camera", [])),
          "", s.get("dpkg", ""), "```"]
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    # archive: everything except big media files
    arc = os.path.join(os.path.dirname(out), f"picamvision_hwtest_{s.get('host', 'pi')}_{time.strftime('%Y%m%d_%H%M%S', time.localtime(t_start))}.tar.gz")
    with tarfile.open(arc, "w:gz") as tar:
        for dirpath, _dirs, files in os.walk(out):
            for fn in files:
                p = os.path.join(dirpath, fn)
                big = os.path.getsize(p) > 3_000_000 or fn.lower().endswith((".dng", ".tif", ".bmp", ".png", ".mp4",
                                                                           ".mkv", ".avi", ".h264", ".mjpeg"))
                if big and "samples" not in dirpath and "gui_screens" not in dirpath:
                    continue
                tar.add(p, arcname=os.path.join(os.path.basename(out), os.path.relpath(p, out)))
    return counts, arc


# ============================================================== main
def main():
    p = argparse.ArgumentParser(description="PiCamVision hardware test (run on the Raspberry Pi).")
    p.add_argument("--camera", default="all", help="camera number or 'all' (default)")
    p.add_argument("--quick", action="store_true", help="shorter test (~1-2 min per camera)")
    p.add_argument("--full", action="store_true", help="add 10 s exposure and a 60 s stress test")
    p.add_argument("--gui", action="store_true", help="also run the app window test (needs the desktop)")
    p.add_argument("--ask", action="store_true", help="ask a few questions about your experience at the end")
    p.add_argument("--keep", action="store_true", help="keep the test videos (not added to the archive)")
    p.add_argument("--out", default=None, help="output folder (default ~/PiCamVision_hwtest_<date>)")
    p.add_argument("--fake", action="store_true", help=argparse.SUPPRESS)  # developer: tests/fakecam
    args = p.parse_args()
    if args.fake:
        sys.path.insert(0, os.path.join(ROOT, "tests", "fakecam"))
    sys.path.insert(0 if not args.fake else 1, ROOT)

    t_start = time.time()
    out = args.out or os.path.expanduser(time.strftime("~/PiCamVision_hwtest_%Y%m%d_%H%M%S"))
    os.makedirs(os.path.join(out, "samples"), exist_ok=True)
    rep = Report(out)
    print(f"PiCamVision hardware test {HWTEST_VERSION} – results in {out}\n")
    system_info(rep)

    try:
        from picamera2 import Picamera2
        cams = Picamera2.global_camera_info()
    except Exception as e:
        rep.add("-", "C0", "Find cameras", FAIL, f"picamera2 not usable: {e}")
        cams = []
    if cams:
        rep.add("-", "C0", "Find cameras", PASS, ", ".join(f"#{c.get('Num')} {c.get('Model')}" for c in cams),
                {"cameras": cams})
    elif "C0" not in [r["id"] for r in rep.results]:
        rep.add("-", "C0", "Find cameras", FAIL, "no camera found – check the cable and 'rpicam-hello --list-cameras'")
    nums = [c.get("Num", i) for i, c in enumerate(cams)]
    if args.camera != "all":
        nums = [n for n in nums if str(n) == str(args.camera)]
    for n in nums:
        print(f"\n=== Camera {n} ===")
        try:
            CamTests(rep, n, args, out).run()
        except Exception as e:      # always finish and write the report
            rep.add(n, "ERR", "Test script stopped early", FAIL, f"{type(e).__name__}: {e}",
                    {"traceback": traceback.format_exc()[-3000:]})
    if args.gui:
        print("\n=== App window ===")
        gui_test(rep, out, fake=args.fake)
    if args.ask:
        ask_questions(rep)
    counts, arc = write_report(rep, out, args, t_start)
    print(f"\nDone: {counts[PASS]} pass, {counts[WARN]} warn, {counts[FAIL]} fail, {counts[SKIP]} skipped.")
    print(f"Report:  {os.path.join(out, 'report.md')}")
    print(f"Send this file as feedback: {arc}")
    print("(GitHub: open an issue with the 'Hardware test report' template and attach it.)")
    return 1 if counts[FAIL] else 0


if __name__ == "__main__":
    sys.exit(main())
