"""Camera worker thread: owns the backend, runs the live loop and every capture.

The GUI never touches the camera directly; it posts commands with a copy of the
settings, and receives frames and results through Qt signals.
"""
import os
import queue
import time
import traceback

from PyQt5.QtCore import QThread, pyqtSignal

from . import imaging, saving
from .backend_base import CameraBusyError, NoCameraError
from .controls import build_controls
from .flatfield import FlatField, FlatFieldError, path_for
from .formats import (VIDEO_FORMATS, build_base, day_folder, free_bytes,
                      next_counter, parse_size, safe_part, still_sizes_for)

MIN_FREE_BYTES = 300 * 1024 * 1024


def stream_mode(cfg):
    return "video" if cfg.get("mode") == "video" else "photo"


def still_size(cfg, caps):
    opts = dict(still_sizes_for(caps.sensor_size))
    key = cfg.get("photo_size", "max")
    return opts.get(key) or parse_size(key, caps.sensor_size)


class CameraWorker(QThread):
    opened = pyqtSignal(object)                 # Caps
    failed = pyqtSignal(str, str)               # kind, message
    frame = pyqtSignal(object, object, object)  # rgb, metadata, analysis
    captured = pyqtSignal(object)               # result dict
    rec_state = pyqtSignal(bool, str)
    tl_state = pyqtSignal(object)
    message = pyqtSignal(str, str)              # level, text
    busy = pyqtSignal(bool, str)
    flat_state = pyqtSignal(str, bool)          # time of the background reference ("" = none), just taken

    def __init__(self, cfg, demo=False, log=print):
        super().__init__()
        self.cfg = dict(cfg)
        self.demo = demo
        self.log = log
        self.q = queue.Queue()
        self.backend = None
        self.caps = None
        self._quit = False
        self._ready = True
        self._fps_t = []
        self._n = 0
        self._analysis = {}
        self._last_rgb = None
        self._rec = None          # dict(path, t0, folder, base)
        self._tl = None           # time-lapse state
        self._errors = 0
        self.flat = None          # background reference of this camera

    # ---------------------------------------------------------------- GUI side
    def post(self, name, cfg=None, **kw):
        if cfg is not None:
            kw["cfg"] = dict(cfg)
        self.q.put((name, kw))

    def frame_done(self):
        self._ready = True

    def stop_thread(self):
        self._quit = True
        self.q.put(("quit", {}))

    # ---------------------------------------------------------------- thread
    def _new_backend(self):
        if self.demo:
            from .backend_mock import MockBackend
            return MockBackend(log=self.log)
        from .backend_picam2 import Picam2Backend
        return Picam2Backend(log=self.log)

    def _open(self):
        self.backend = self._new_backend()
        try:
            self.caps = self.backend.open(int(self.cfg.get("camera_num", 0)),
                                          str(self.cfg.get("tuning") or ""))
        except NoCameraError as e:
            self.backend = None
            self.failed.emit("nocamera", str(e))
            return False
        except CameraBusyError as e:
            self.backend = None
            self.failed.emit("busy", str(e))
            return False
        except Exception as e:
            self.backend = None
            self.log(traceback.format_exc())
            self.failed.emit("error", f"{type(e).__name__}: {e}")
            return False
        self.backend.configure(stream_mode(self.cfg), self.cfg)
        self.flat = FlatField.load(path_for(self.caps.model))
        self._use_flat()
        self.flat_state.emit(self.flat.when if self.flat else "", False)
        self.opened.emit(self.caps)
        return True

    def run(self):
        self._open()
        while not self._quit:
            self._drain()
            if self._quit:
                break
            if self.backend is None or self.backend.mode is None:
                time.sleep(0.05)
                continue
            try:
                rgb, md = self.backend.read()
                self._errors = 0
            except Exception as e:
                self._errors += 1
                self.log(f"[worker] frame error: {e}")
                if self._errors >= 5:
                    self._lost(str(e))
                time.sleep(0.05)
                continue
            try:
                self._tick(rgb, md)
            except Exception as e:
                self.log("[worker] " + traceback.format_exc())
                self.message.emit("error", f"{type(e).__name__}: {e}")
                time.sleep(0.2)
        self._shutdown()

    def _lost(self, why):
        self.message.emit("error", f"Camera stopped responding ({why}). Reconnecting…")
        try:
            self.backend.close()
        except Exception:
            pass
        self.backend = None
        time.sleep(1.0)
        if not self._open():
            self.failed.emit("lost", why)

    def _shutdown(self):
        try:
            if self._rec:
                self._stop_rec()
            if self._tl:
                self._tl_finish()
        except Exception:
            pass
        if self.backend is not None:
            try:
                self.backend.close()
            except Exception:
                pass
            self.backend = None

    def _tick(self, rgb, md):
        now = time.time()
        self._fps_t.append(now)
        while self._fps_t and now - self._fps_t[0] > 1.5:
            self._fps_t.pop(0)
        fps = (len(self._fps_t) - 1) / max(1e-3, self._fps_t[-1] - self._fps_t[0]) if len(self._fps_t) > 2 else 0
        self._n += 1
        cfg = self.cfg
        if self.backend.flat is not None and self.backend.mode == "photo":
            rgb = self.backend.flat.apply(rgb, md.get("ScalerCrop"), (cfg.get("hflip"), cfg.get("vflip")))
        if self._n % 3 == 0:
            a = {}
            if cfg.get("histogram"):
                a["hist"], a["clip"] = imaging.histogram(rgb)
            if cfg.get("focus_meter"):
                a["focus"] = imaging.focus_score(rgb)
            self._analysis = a
        if cfg.get("peaking"):
            rgb = imaging.apply_peaking(rgb)
        self._last_rgb = rgb
        info = dict(self._analysis)
        info["fps"] = fps
        if self._rec:
            info["rec_s"] = now - self._rec["t0"]
            mx = float(cfg.get("video_max_s", 0) or 0)
            if mx > 0 and info["rec_s"] >= mx:
                self._stop_rec()
        if self._tl:
            info["tl"] = self._tl_status(now)
            if now >= self._tl["next"]:
                self._tl_shot()
        if self._ready:
            self._ready = False
            self.frame.emit(rgb, md, info)

    # ---------------------------------------------------------------- commands
    def _drain(self):
        while True:
            try:
                name, kw = self.q.get_nowait()
            except queue.Empty:
                return
            if "cfg" in kw:
                self.cfg = kw["cfg"]
                self._use_flat()
            try:
                getattr(self, "_cmd_" + name)(**{k: v for k, v in kw.items() if k != "cfg"})
            except Exception as e:
                self.log(traceback.format_exc())
                self.busy.emit(False, "")
                self.message.emit("error", f"{type(e).__name__}: {e}")

    def _cmd_quit(self):
        self._quit = True

    def _cmd_settings(self):
        """New settings that only need controls (cfg already stored)."""
        if self.backend and self.backend.mode:
            self.backend.set_controls(build_controls(self.cfg, self.caps, stream_mode(self.cfg)))

    def _cmd_reconfigure(self):
        if not self.backend:
            return
        if self._rec:
            self.message.emit("warn", "stop_first")
            return
        self.backend.configure(stream_mode(self.cfg), self.cfg)

    def _cmd_reopen(self):
        if self._rec:
            self._stop_rec()
        if self._tl:
            self._tl_finish()
        if self.backend:
            self.backend.close()
            self.backend = None
        self._open()

    def _cmd_demo(self):
        self.demo = True
        self._cmd_reopen()

    def _cmd_autofocus(self):
        if self.backend:
            self.busy.emit(True, "focus")
            ok = self.backend.autofocus()
            self.busy.emit(False, "")
            self.message.emit("info" if ok else "warn", "focus_ok" if ok else "focus_fail")

    def _use_flat(self):
        if self.backend is not None:
            self.backend.flat = self.flat if self.cfg.get("flat_field") else None

    def _cmd_flat_capture(self):
        """Average live frames of an empty background and keep them as the reference."""
        if not self.backend or self.backend.mode != "photo" or self._tl:
            self.message.emit("warn", "flat_photo_mode")
            return
        self.busy.emit(True, "flat")
        b = self.backend
        try:
            b.blank = True                      # only the demo camera looks at this
            b.set_controls(build_controls(dict(self.cfg, zoom=1.0), self.caps, "photo"))
            for _ in range(12):
                b.read()
            total = None
            for _ in range(16):
                rgb, md = b.read()
                total = rgb.astype("float32") if total is None else total + rgb
            crop = md.get("ScalerCrop") or self.caps.crop_max or (0, 0, *self.caps.sensor_size)
            flat = FlatField.from_frame(total / 16.0, crop, (self.cfg.get("hflip"), self.cfg.get("vflip")))
            flat.save(path_for(self.caps.model))
            self.flat = flat
            self.flat_state.emit(flat.when, True)
            self.message.emit("ok", "flat_done")
        except FlatFieldError as e:
            self.message.emit("warn", str(e))
        finally:
            b.blank = False
            b.set_controls(build_controls(self.cfg, self.caps, "photo"))
            self._use_flat()
            self.busy.emit(False, "")

    def _cmd_photo(self):
        if not self.backend:
            return
        if self.backend.mode == "video":
            return self._cmd_snapshot()
        cfg = self.cfg
        folder = day_folder(cfg["save_dir"], cfg.get("day_subfolder", True))
        if not self._space_ok(folder):
            return
        self.busy.emit(True, "capture")
        t0 = time.time()
        res = self._still(cfg, folder, cfg.get("prefix", "IMG"), cfg.get("photo_format", "jpg"))
        res["elapsed"] = time.time() - t0
        self.busy.emit(False, "")
        self.captured.emit(res)

    def _still(self, cfg, folder, prefix, fmt):
        if fmt not in self.caps.still_formats:
            fmt = "jpg"
        base = build_base(folder, prefix, cfg.get("sample", ""), next_counter(folder, safe_part(prefix, "IMG")))
        size = still_size(cfg, self.caps)
        controls = build_controls(cfg, self.caps, "photo", for_still=True)
        files, md, real = self.backend.capture_still(base, fmt, cfg, controls, size)
        self._record_files("photo", base, files, cfg, md, real, fmt, controls)
        return {"kind": "photo", "files": files, "md": md, "size": real, "folder": folder,
                "thumb": self._thumb()}

    def _record_files(self, kind, base, files, cfg, md, size, fmt, controls=None, extra=None):
        if cfg.get("sidecar", True):
            if kind == "photo" and self.backend is not None and self.backend.flat is not None and fmt != "dng":
                extra = dict(extra or {}, flat_field={"applied": True, "reference": self.backend.flat.when})
            saving.write_sidecar(base, saving.sidecar_data(kind, files, cfg, self.caps, md, size,
                                                           controls, extra))
        if cfg.get("csv_log", True):
            saving.append_csv(os.path.dirname(base), kind, files, cfg, self.caps, md, size, fmt)

    def _thumb(self):
        if self._last_rgb is None:
            return None
        h, w = self._last_rgb.shape[:2]
        return imaging.resize(self._last_rgb, (160, max(2, int(160 * h / w))))

    def _space_ok(self, folder):
        fb = free_bytes(folder)
        if 0 <= fb < MIN_FREE_BYTES:
            self.message.emit("error", "disk_full")
            return False
        return True

    def _cmd_snapshot(self):
        cfg = self.cfg
        folder = day_folder(cfg["save_dir"], cfg.get("day_subfolder", True))
        prefix = cfg.get("prefix", "IMG")
        base = build_base(folder, prefix, cfg.get("sample", ""), next_counter(folder, safe_part(prefix, "IMG")))
        files, md, size = self.backend.snapshot(base, cfg)
        self._record_files("snapshot", base, files, cfg, md, size, "jpg")
        self.captured.emit({"kind": "snapshot", "files": files, "md": md, "size": size,
                            "folder": folder, "thumb": self._thumb(), "elapsed": 0})

    # ---------------------------------------------------------------- video
    def _cmd_record_start(self):
        if self._rec or not self.backend:
            return
        cfg = self.cfg
        key = cfg.get("video_format", "mp4_h264")
        if key not in self.caps.video_formats:
            self.message.emit("error", "format_unavailable")
            return
        folder = day_folder(cfg["save_dir"], cfg.get("day_subfolder", True))
        if not self._space_ok(folder):
            return
        prefix = cfg.get("video_prefix", "VID")
        base = build_base(folder, prefix, cfg.get("sample", ""), next_counter(folder, safe_part(prefix, "VID")))
        path = f"{base}.{VIDEO_FORMATS[key][2]}"
        if self.backend.mode != "video":
            self.backend.configure("video", cfg)
        self.backend.start_recording(path, cfg)
        self._rec = {"path": path, "base": base, "t0": time.time(), "folder": folder,
                     "fmt": key, "md": None}
        self.rec_state.emit(True, path)

    def _cmd_record_stop(self):
        if self._rec:
            self._stop_rec()

    def _stop_rec(self):
        rec, self._rec = self._rec, None
        if self.backend:
            self.backend.stop_recording()
        dur = time.time() - rec["t0"]
        cfg = self.cfg
        size = parse_size(cfg.get("video_size"), (1920, 1080))
        md = {}
        self._record_files("video", rec["base"], [rec["path"]], cfg, md, size, rec["fmt"],
                           extra={"video": {"format": rec["fmt"], "fps": cfg.get("video_fps"),
                                            "duration_s": round(dur, 2),
                                            "quality": cfg.get("video_quality"),
                                            "bitrate_mbps": cfg.get("video_bitrate_mbps")}})
        self.rec_state.emit(False, rec["path"])
        self.captured.emit({"kind": "video", "files": [rec["path"]], "md": md, "size": size,
                            "folder": rec["folder"], "thumb": self._thumb(), "elapsed": dur})

    # ---------------------------------------------------------------- time-lapse
    def _cmd_tl_start(self):
        if self._tl or not self.backend:
            return
        cfg = self.cfg
        day = day_folder(cfg["save_dir"], cfg.get("day_subfolder", True))
        folder = os.path.join(day, "timelapse_" + time.strftime("%Y%m%d_%H%M%S"))
        os.makedirs(folder, exist_ok=True)
        if not self._space_ok(folder):
            return
        if self.backend.mode == "video":
            self.backend.configure("photo", cfg)
        self._tl = {"folder": folder, "count": int(cfg.get("tl_count", 0)),
                    "interval": max(0.5, float(cfg.get("tl_interval_s", 10))), "done": 0,
                    "next": time.time(), "t0": time.time(), "files": [], "fmt": cfg.get("tl_format", "jpg")}
        self.tl_state.emit(self._tl_status(time.time()))

    def _cmd_tl_stop(self):
        if self._tl:
            self._tl_finish()

    def _tl_status(self, now):
        t = self._tl
        if not t:
            return {"running": False}
        return {"running": True, "done": t["done"], "count": t["count"],
                "next_in": max(0.0, t["next"] - now), "folder": t["folder"],
                "elapsed": now - t["t0"]}

    def _tl_shot(self):
        t = self._tl
        cfg = self.cfg
        if not self._space_ok(t["folder"]):
            self._tl_finish()
            return
        t["next"] = t["next"] + t["interval"]
        res = self._still(cfg, t["folder"], "TL", t["fmt"])
        t["done"] += 1
        t["files"] += [f for f in res["files"] if not f.endswith(".dng")]
        now = time.time()
        if t["next"] < now:          # capture took longer than the interval: skip ahead
            t["next"] = now + 0.05
        res["kind"] = "timelapse"
        res["tl"] = self._tl_status(now)
        self.captured.emit(res)
        if t["count"] and t["done"] >= t["count"]:
            self._tl_finish()
        else:
            self.tl_state.emit(self._tl_status(now))

    def _tl_finish(self):
        t, self._tl = self._tl, None
        st = {"running": False, "done": t["done"], "count": t["count"], "folder": t["folder"]}
        if self.cfg.get("tl_make_video", True) and len(t["files"]) >= 2:
            self.busy.emit(True, "tl_video")
            out = os.path.join(t["folder"], os.path.basename(t["folder"]) + ".mp4")
            v = saving.frames_to_video(t["files"], out, int(self.cfg.get("tl_video_fps", 10)), log=self.log)
            self.busy.emit(False, "")
            st["video"] = v
        self.tl_state.emit(st)
