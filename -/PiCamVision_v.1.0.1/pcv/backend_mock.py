"""Demo camera: a simulated microscope scene, so the app can be tried (and tested)
on any computer without a Raspberry Pi camera. Exposure, gain, white balance,
focus, zoom, flip and the image controls all change the picture."""
import math
import time

import numpy as np

from .backend_base import Backend, Caps
from .formats import PIL_FORMAT, STILL_FORMATS, VIDEO_FORMATS, parse_size

try:
    import cv2
except Exception:
    cv2 = None

SENSOR = (4056, 3040)
PREVIEW = (960, 720)


class MockBackend(Backend):
    def __init__(self, log=print, seed=1):
        self.log = log
        self.rng = np.random.default_rng(seed)
        self.caps = None
        self.mode = None
        self.recording = False
        self.ctrl = {}
        self._writer = None
        self._rec_path = None
        self._rec_size = None
        self._t0 = time.time()
        self._last = 0.0
        self._fps = 30.0
        self._cells = None
        self._bg = None
        self._lens_scan = None
        self._flip = (False, False)
        self.blank = False          # True: empty background (while taking a background reference)

    def open(self, camera_num=0, tuning=""):
        controls = {
            "AeEnable": (False, True, True), "ExposureTime": (13, 670_000_000, 10000),
            "AnalogueGain": (1.0, 22.26, 1.0), "ExposureValue": (-8.0, 8.0, 0.0),
            "AeMeteringMode": (0, 3, 0), "AeExposureMode": (0, 3, 0),
            "AwbEnable": (False, True, True), "AwbMode": (0, 7, 0), "ColourGains": (0.0, 32.0, None),
            "Brightness": (-1.0, 1.0, 0.0), "Contrast": (0.0, 32.0, 1.0),
            "Saturation": (0.0, 32.0, 1.0), "Sharpness": (0.0, 16.0, 1.0),
            "NoiseReductionMode": (0, 4, 0), "FrameDurationLimits": (33333, 694_000_000, 33333),
            "ScalerCrop": ((0, 0, 64, 64), (0, 0, SENSOR[0], SENSOR[1]), (0, 0, SENSOR[0], SENSOR[1])),
            "AfMode": (0, 2, 0), "LensPosition": (0.0, 15.0, 1.0), "AfTrigger": (0, 1, 0),
            "AfRange": (0, 2, 0),
        }
        modes = [{"size": (1332, 990), "fps": 120.0, "bit_depth": 10, "crop_full": False},
                 {"size": (2028, 1080), "fps": 50.0, "bit_depth": 12, "crop_full": False},
                 {"size": (2028, 1520), "fps": 40.0, "bit_depth": 12, "crop_full": True},
                 {"size": SENSOR, "fps": 10.0, "bit_depth": 12, "crop_full": True}]
        videos = ["mp4_h264", "avi_mjpeg", "mkv_mjpeg"] if cv2 is not None else []
        self.caps = Caps(
            model="mock", name="Demo camera (no hardware)", sensor_size=SENSOR, controls=controls,
            modes=modes, has_af=True, has_raw=False,
            still_formats=["jpg", "png", "tiff", "bmp"], video_formats=videos, is_mock=True,
            tunings=[], hdr_modes=[0], crop_max=(0, 0, SENSOR[0], SENSOR[1]),
            cameras=[{"num": 0, "model": "mock", "name": "Demo camera (no hardware)"}],
            platform="other", encoder="software",
            notes=["Demo mode: simulated microscope picture. DNG and raw H.264 need a real camera."])
        self._make_scene()
        self.ctrl = {"ExposureTime": 0, "AnalogueGain": 0, "AwbEnable": True, "AfMode": 0,
                     "LensPosition": 1.0}
        self.log("[camera] demo camera opened (no hardware)")
        return self.caps

    def close(self):
        if self.recording:
            self.stop_recording()
        self.mode = None

    # ------------------------------------------------------------ scene
    def _make_scene(self):
        w, h = PREVIEW
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
        vign = np.clip(1.0 - 0.35 * r ** 2, 0.4, 1.0)
        base = np.stack([0.80 * vign, 0.74 * vign, 0.86 * vign], axis=2)  # lavender bright field
        self._bg = base.astype(np.float32)
        n = 14
        self._cells = [{
            "x": float(self.rng.uniform(0, w)), "y": float(self.rng.uniform(0, h)),
            "a": float(self.rng.uniform(0, math.pi)), "v": float(self.rng.uniform(25, 70)),
            "turn": float(self.rng.uniform(-0.6, 0.6)), "L": float(self.rng.uniform(55, 85)),
        } for _ in range(n)]

    def _render(self, t):
        w, h = PREVIEW
        dt = max(0.0, min(0.2, t - self._last)) if self._last else 1 / 30.0
        self._last = t
        img = (self._bg * 255).astype(np.uint8)
        for c in ([] if self.blank else self._cells):
            c["a"] += c["turn"] * dt
            c["x"] = (c["x"] + math.cos(c["a"]) * c["v"] * dt) % w
            c["y"] = (c["y"] + math.sin(c["a"]) * c["v"] * dt) % h
            if cv2 is not None:
                ctr = (int(c["x"]), int(c["y"]))
                ax = (int(c["L"] / 2), int(c["L"] / 6.5))
                ang = math.degrees(c["a"])
                cv2.ellipse(img, ctr, ax, ang, 0, 360, (150, 128, 140), -1, cv2.LINE_AA)
                cv2.ellipse(img, ctr, (ax[0] - 6, ax[1] - 3), ang, 0, 360, (184, 164, 176), -1, cv2.LINE_AA)
                cv2.ellipse(img, ctr, ax, ang, 0, 360, (96, 78, 104), 1, cv2.LINE_AA)
                k = (int(c["x"] + math.cos(c["a"]) * c["L"] * 0.1), int(c["y"] + math.sin(c["a"]) * c["L"] * 0.1))
                cv2.circle(img, k, 4, (110, 84, 140), -1, cv2.LINE_AA)
        return img

    # ------------------------------------------------------------ camera model
    def _exposure(self):
        """(exposure µs, gain) the 'sensor' uses now: manual values or a simple AE."""
        e = int(self.ctrl.get("ExposureTime") or 0)
        g = float(self.ctrl.get("AnalogueGain") or 0)
        if e > 0 and g > 0:
            return e, g
        ev = float(self.ctrl.get("ExposureValue", 0.0))
        target = 10000 * (2 ** ev)
        return (e if e > 0 else int(min(target, 33000))), (g if g > 0 else max(1.0, target / 33000.0))

    def _process(self, img, for_still=False):
        f = img.astype(np.float32) / 255.0
        exp, gain = self._exposure()
        f *= (exp * gain) / 10000.0
        # white balance: manual gains tint the picture; auto = neutral
        if not self.ctrl.get("AwbEnable", True) and self.ctrl.get("ColourGains"):
            r, b = self.ctrl["ColourGains"]
            f[..., 0] *= r / 2.0
            f[..., 2] *= b / 1.6
        else:
            mode = int(self.ctrl.get("AwbMode", 0))
            tint = {1: (1.25, 1.0, 0.75), 2: (1.2, 1.0, 0.8), 3: (0.95, 1.05, 1.05), 4: (1.05, 1.0, 0.95),
                    5: (1.0, 1.0, 1.0), 6: (1.05, 1.0, 0.92)}.get(mode, (1.0, 1.0, 1.0))
            f *= np.array(tint, dtype=np.float32)
        br = float(self.ctrl.get("Brightness", 0.0))
        ct = float(self.ctrl.get("Contrast", 1.0))
        f = (f - 0.5) * ct + 0.5 + br
        sat = float(self.ctrl.get("Saturation", 1.0))
        if abs(sat - 1.0) > 1e-3:
            y = (f[..., 0] * 0.299 + f[..., 1] * 0.587 + f[..., 2] * 0.114)[..., None]
            f = y + (f - y) * sat
        if gain > 1.0:
            noise = self.rng.normal(0, 0.012 * (gain - 1.0) ** 0.7, f.shape[:2]).astype(np.float32)
            f += noise[..., None]
        out = np.clip(f * 255.0, 0, 255).astype(np.uint8)
        # focus: blur grows with the distance from the "true" lens position
        if cv2 is not None:
            lp = float(self.ctrl.get("LensPosition", 1.0))
            if int(self.ctrl.get("AfMode", 0)) in (1, 2) and self._lens_scan is None:
                lp = 2.5
            if self._lens_scan is not None:
                lp = self._lens_scan
            k = int(min(15, abs(lp - 2.5) * 3)) * 2 + 1
            if k > 1:
                out = cv2.GaussianBlur(out, (k, k), 0)
            sh = float(self.ctrl.get("Sharpness", 1.0))
            if sh > 1.05:
                bl = cv2.GaussianBlur(out, (0, 0), 1.2)
                out = cv2.addWeighted(out, 1 + (sh - 1) * 0.4, bl, -(sh - 1) * 0.4, 0)
        return out

    def _geometry(self, img):
        crop = self.ctrl.get("ScalerCrop")
        if crop and cv2 is not None:
            x, y, w, h = crop
            sx, sy = img.shape[1] / SENSOR[0], img.shape[0] / SENSOR[1]
            x0, y0 = int(x * sx), int(y * sy)
            x1, y1 = max(x0 + 8, int((x + w) * sx)), max(y0 + 8, int((y + h) * sy))
            if (x1 - x0) < img.shape[1] - 2:
                img = cv2.resize(img[y0:y1, x0:x1], (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR)
        if self._flip[0]:
            img = img[:, ::-1]
        if self._flip[1]:
            img = img[::-1]
        return np.ascontiguousarray(img)

    def _metadata(self):
        exp, gain = self._exposure()
        cg = self.ctrl.get("ColourGains") if not self.ctrl.get("AwbEnable", True) else (2.05, 1.62)
        lp = float(self.ctrl.get("LensPosition", 1.0))
        if int(self.ctrl.get("AfMode", 0)) in (1, 2):
            lp = 2.5
        return {"ExposureTime": int(exp), "AnalogueGain": float(gain), "DigitalGain": 1.0,
                "ColourGains": tuple(cg or (2.0, 1.6)), "ColourTemperature": 4800, "Lux": 420.0,
                "LensPosition": lp, "FrameDuration": int(1e6 / self._fps), "SensorTemperature": 36.0,
                "ScalerCrop": tuple(self.ctrl.get("ScalerCrop") or (0, 0, *SENSOR)),
                "SensorTimestamp": int(time.monotonic() * 1e9), "AfState": 2}

    # ------------------------------------------------------------ Backend API
    def configure(self, mode, cfg):
        if self.recording:
            self.stop_recording()
        self.mode = mode
        self._flip = (bool(cfg.get("hflip")), bool(cfg.get("vflip")))
        self._fps = float(cfg.get("video_fps", 30)) if mode == "video" else 30.0
        size = parse_size(cfg.get("video_size"), (1920, 1080)) if mode == "video" else PREVIEW
        self.log(f"[camera] demo {mode}: {size[0]}x{size[1]}")
        return size

    def set_controls(self, controls):
        for k, v in (controls or {}).items():
            self.ctrl[k] = v
        if "ExposureTime" in controls and controls["ExposureTime"] == 0:
            self.ctrl["ExposureTime"] = 0

    def read(self):
        period = 1.0 / max(1.0, self._fps)
        exp, _ = self._exposure()
        period = max(period, min(exp, 1_000_000) / 1e6)
        wait = self._t0 + period - time.time()
        if wait > 0:
            time.sleep(wait)
        self._t0 = time.time()
        img = self._geometry(self._process(self._render(self._t0)))
        if self.recording and self._writer is not None:
            frame = img
            if (frame.shape[1], frame.shape[0]) != self._rec_size:
                frame = cv2.resize(frame, self._rec_size)
            self._writer.write(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
        return img, self._metadata()

    def _save_rgb(self, rgb, path, ext, quality):
        from PIL import Image
        im = Image.fromarray(rgb)
        kw = {"quality": int(quality)} if ext == "jpg" else {}
        if ext == "png":
            kw = {"compress_level": 3}
        im.save(path, format=PIL_FORMAT[ext], **kw)

    def capture_still(self, base, fmt, cfg, controls, size):
        saved = dict(self.ctrl)
        self.set_controls(controls)
        exp, _ = self._exposure()
        if exp > 200_000:
            time.sleep(min(exp / 1e6, 3.0))  # pretend long exposure (capped in demo)
        img = self._geometry(self._process(self._render(time.time()), for_still=True))
        if cv2 is not None and tuple(size) != (img.shape[1], img.shape[0]):
            img = cv2.resize(img, tuple(size), interpolation=cv2.INTER_CUBIC)
        if self.flat is not None:
            img = self.flat.apply(img, self.ctrl.get("ScalerCrop"), self._flip)
        files = []
        for ext in STILL_FORMATS[fmt][1]:
            if ext == "dng":
                raise RuntimeError("DNG needs a real camera")
            p = f"{base}.{ext}"
            self._save_rgb(img, p, ext, cfg.get("jpeg_quality", 93))
            files.append(p)
        md = self._metadata()
        self.ctrl = saved
        return files, md, (img.shape[1], img.shape[0])

    def snapshot(self, base, cfg):
        rgb, md = self.read()
        size = parse_size(cfg.get("video_size"), (1920, 1080)) if self.mode == "video" else PREVIEW
        if cv2 is not None:
            rgb = cv2.resize(rgb, size)
        self._save_rgb(rgb, base + ".jpg", "jpg", cfg.get("jpeg_quality", 93))
        return [base + ".jpg"], md, size

    def start_recording(self, path, cfg):
        if cv2 is None:
            raise RuntimeError("Demo recording needs OpenCV")
        if self.mode != "video":
            self.configure("video", cfg)
        key = cfg.get("video_format", "mp4_h264")
        _, codec, ext = VIDEO_FORMATS[key]
        fourcc = {"mp4": "mp4v", "avi": "MJPG", "mkv": "MJPG"}.get(ext)
        if fourcc is None:
            raise RuntimeError(f"{ext} needs a real camera")
        size = parse_size(cfg.get("video_size"), (1920, 1080))
        self._writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*fourcc), self._fps, size)
        if not self._writer.isOpened():
            self._writer = None
            raise RuntimeError(f"could not open video writer for {path}")
        self._rec_size, self._rec_path = size, path
        self.recording = True
        return path

    def stop_recording(self):
        path = self._rec_path
        if self._writer is not None:
            self._writer.release()
        self._writer = None
        self.recording = False
        self._rec_path = None
        return path

    def autofocus(self):
        # little scan animation so the focus meter visibly climbs
        for lp in np.linspace(0.5, 2.5, 8):
            self._lens_scan = float(lp)
            time.sleep(0.04)
        self._lens_scan = None
        return True
