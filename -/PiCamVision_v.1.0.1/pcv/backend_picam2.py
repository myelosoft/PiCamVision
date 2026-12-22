"""Real cameras through Picamera2 (libcamera). Works with every camera libcamera
detects: Camera Module 1/2/3, HQ, Global Shutter, AI Camera and third-party
sensors with a dtoverlay. Controls and modes are read from the camera itself.
"""
import os
import time

from . import camera_db
from .backend_base import Backend, Caps, CameraBusyError, NoCameraError
from .controls import build_controls
from .formats import (CONTAINERS, PIL_FORMAT, STILL_FORMATS, STILL_ORDER, VIDEO_FORMATS,
                      VIDEO_ORDER, VIDEO_QUALITY, parse_size)
from .imaging import yuv420_to_rgb

PREVIEW_W = 960          # live view width for photo / time-lapse
VIDEO_LORES_W = 768      # live view width while in video mode (lores stream)


def _even(v, a=2):
    return max(a, int(v) // a * a)


def fit_size(aspect_size, width, max_size=None):
    w0, h0 = aspect_size
    w = _even(width, 32)
    h = _even(w * h0 / float(w0), 2)
    if max_size:
        mw, mh = max_size
        if w > mw or h > mh:
            s = min(mw / float(w), mh / float(h))
            w, h = _even(w * s, 32), _even(h * s, 2)
    return (w, h)


def _platform():
    try:
        from picamera2.platform import Platform, get_platform
        p = get_platform()
        if p == Platform.PISP:
            return "pi5", "software"
        return "pi4", "hardware"
    except Exception:
        return "other", "software"


class Picam2Backend(Backend):
    def __init__(self, log=print):
        self.log = log
        self.picam2 = None
        self.caps = None
        self.mode = None
        self.recording = False
        self._encoder = None
        self._output = None
        self._rec_path = None
        self._lores_w = None
        self._snap = None

    # ---------------------------------------------------------------- open / close
    def open(self, camera_num=0, tuning=""):
        try:
            from picamera2 import Picamera2
        except Exception as e:
            raise NoCameraError(f"Picamera2 is not installed ({e}). "
                                "Install it with: sudo apt install python3-picamera2")
        platform, encoder = _platform()
        # libcamera reads the tuning file while it lists the cameras, so it must be chosen first.
        tuning_file = camera_db.tuning_path(tuning, platform) if tuning else None
        if tuning and not tuning_file:
            self.log(f"[camera] tuning {tuning} is not installed; using the default")
        info = self._list_cameras(Picamera2, tuning_file)
        if not info and tuning_file:
            self.log(f"[camera] no camera with tuning {tuning}; using the default")
            tuning_file = None
            info = self._list_cameras(Picamera2, None)
        if not info:
            self._forget_cameras(Picamera2)     # so that "Try again" really looks again
            raise NoCameraError("No camera found. Check the ribbon cable and run 'rpicam-hello --list-cameras'.")
        cams = [{"num": c.get("Num", i), "model": c.get("Model", "?"),
                 "name": camera_db.friendly_name(c.get("Model", "?"))} for i, c in enumerate(info)]
        nums = [c["num"] for c in cams]
        if camera_num not in nums:
            camera_num = nums[0]
        model = next(c["model"] for c in cams if c["num"] == camera_num)
        tunings = camera_db.tuning_files(model, platform)
        if tuning_file and tuning not in dict(tunings):     # e.g. another camera was plugged in
            self.log(f"[camera] tuning {tuning} is not for {model}; using the default")
            tuning_file = None
            self._list_cameras(Picamera2, None)
        used = tuning if tuning_file else ""
        try:
            self.picam2 = Picamera2(camera_num, tuning=tuning_file)
        except Exception as e:
            self._forget_cameras(Picamera2)
            msg = str(e)
            if "busy" in msg.lower() or "Device or resource busy" in msg or "acquire" in msg.lower():
                raise CameraBusyError("The camera is being used by another program "
                                      "(for example CiliaScope or rpicam-hello). Close it and try again.")
            raise
        pc = self.picam2
        modes = []
        try:
            raw_modes = pc.sensor_modes
        except Exception as e:
            self.log(f"[camera] could not list sensor modes: {e}")
            raw_modes = []
        # Read the controls only now: before the first configure libcamera reports placeholders
        # (shutter max 1/15 s, gain max 16, at most 30 fps).
        controls = {}
        for k, v in pc.camera_controls.items():
            try:
                lo, hi, df = v
                controls[k] = (lo, hi, df)
            except Exception:
                continue
        self._widen_limits(controls, raw_modes)
        props = pc.camera_properties
        full = props.get("PixelArraySize") or (raw_modes[-1]["size"] if raw_modes else (1920, 1080))
        crop_max = props.get("ScalerCropMaximum")
        maxw = max([m["crop_limits"][2] for m in raw_modes] or [full[0]])
        maxh = max([m["crop_limits"][3] for m in raw_modes] or [full[1]])
        for m in raw_modes:
            cl = m.get("crop_limits", (0, 0, maxw, maxh))
            modes.append({"size": tuple(m["size"]), "fps": float(m.get("fps", 30)),
                          "bit_depth": int(m.get("bit_depth", 10)),
                          "crop_full": cl[2] >= 0.97 * maxw and cl[3] >= 0.97 * maxh})
        sensor_size = tuple(max((m["size"] for m in modes), key=lambda s: s[0] * s[1])) if modes \
            else tuple(full)
        has_raw = bool(modes)
        stills = [k for k in STILL_ORDER if has_raw or "dng" not in k]
        videos = list(VIDEO_ORDER)
        if not self._have_pyav_or_ffmpeg():
            videos = [k for k in videos if VIDEO_FORMATS[k][2] not in CONTAINERS]
        hdr = [0]
        if "HdrMode" in controls:
            lo, hi, _ = controls["HdrMode"]
            hdr = [m for m in (0, 3, 4, 2) if (lo or 0) <= m <= (hi or 0)]
        notes = []
        if platform == "pi5":
            notes.append("Pi 5: H.264 is encoded in software (fine up to 1080p30).")
        self.caps = Caps(
            model=model, name=camera_db.friendly_name(model), sensor_size=sensor_size,
            controls=controls, modes=modes, has_af="AfMode" in controls, has_raw=has_raw,
            still_formats=stills, video_formats=videos, is_mock=False, tunings=tunings, tuning=used,
            hdr_modes=hdr, crop_max=tuple(crop_max) if crop_max else None, cameras=cams,
            platform=platform, encoder=encoder, notes=notes)
        self.log(f"[camera] opened #{camera_num}: {self.caps.summary()} ({platform}, {encoder} H.264)")
        return self.caps

    @staticmethod
    def _forget_cameras(Picamera2):
        """Drop libcamera's camera list (if no camera is open) so the next look is a fresh one."""
        try:
            cm = Picamera2._cm
            if not cm.cameras:
                cm._cms = None
        except Exception:
            pass

    @classmethod
    def _list_cameras(cls, Picamera2, tuning_file):
        if tuning_file:
            os.environ["LIBCAMERA_RPI_TUNING_FILE"] = tuning_file
        else:
            os.environ.pop("LIBCAMERA_RPI_TUNING_FILE", None)
        cls._forget_cameras(Picamera2)
        return Picamera2.global_camera_info()

    @staticmethod
    def _widen_limits(controls, raw_modes):
        """The limits libcamera reports are those of the current sensor mode. Use the widest over all
        modes; libcamera itself clamps to what the running mode can do."""
        exp = [m["exposure_limits"] for m in raw_modes if len(m.get("exposure_limits") or ()) >= 2]
        if exp and "ExposureTime" in controls:
            controls["ExposureTime"] = (min(e[0] for e in exp), max(e[1] for e in exp), controls["ExposureTime"][2])
        fps = [float(m["fps"]) for m in raw_modes if m.get("fps")]
        if fps and "FrameDurationLimits" in controls:
            lo, hi, df = controls["FrameDurationLimits"]
            hi = max(int(hi or 0), int(controls.get("ExposureTime", (0, 0, 0))[1] or 0) + 1000)
            controls["FrameDurationLimits"] = (min(int(lo or 10**9), int(1e6 / max(fps))), hi, df)

    @staticmethod
    def _have_pyav_or_ffmpeg():
        try:
            import av  # noqa: F401
            return True
        except Exception:
            import shutil
            return shutil.which("ffmpeg") is not None

    def close(self):
        pc, self.picam2 = self.picam2, None
        if pc is None:
            return
        try:
            if self.recording:
                self.stop_recording(pc)
        except Exception:
            pass
        for fn in (pc.stop, pc.close):
            try:
                fn()
            except Exception:
                pass
        self.mode = None

    # ---------------------------------------------------------------- configure
    def _transform(self, cfg):
        import libcamera
        return libcamera.Transform(hflip=int(bool(cfg.get("hflip"))), vflip=int(bool(cfg.get("vflip"))))

    def _pick_sensor(self, out_size, fps, prefer_full=True):
        """Sensor mode for a stream: big enough, fast enough, full field of view if possible."""
        modes = self.caps.modes if self.caps else []
        if not modes:
            return None
        ok = [m for m in modes if m["size"][0] >= out_size[0] * 0.98 and m["size"][1] >= out_size[1] * 0.98]
        if not ok:
            ok = [max(modes, key=lambda m: m["size"][0] * m["size"][1])]
        fast = [m for m in ok if m["fps"] >= fps - 0.5] or [max(ok, key=lambda m: m["fps"])]
        full = [m for m in fast if m["crop_full"]] if prefer_full else []
        pool = full or fast
        m = min(pool, key=lambda m: m["size"][0] * m["size"][1])
        return {"output_size": m["size"], "bit_depth": m["bit_depth"]}

    def configure(self, mode, cfg):
        pc = self.picam2
        if self.recording:
            self.stop_recording()
        if pc.started:
            pc.stop()
        transform = self._transform(cfg)
        ctrls = build_controls(cfg, self.caps, "video" if mode == "video" else "photo")
        ss = self.caps.sensor_size
        if mode == "video":
            vsize = parse_size(cfg.get("video_size"), (1920, 1080))
            fps = float(cfg.get("video_fps", 30))
            sensor = self._pick_sensor(vsize, fps, prefer_full=False)
            lsize = fit_size(vsize, min(VIDEO_LORES_W, vsize[0]), max_size=vsize)
            kw = dict(main={"size": vsize, "format": "YUV420"},
                      lores={"size": lsize, "format": "YUV420"},
                      transform=transform, controls=ctrls, encode="main", display=None)
            if sensor:
                kw["sensor"] = sensor
            conf = pc.create_video_configuration(**kw)
            align = False       # exactly the size that was asked for
        else:
            align = True
            sensor = self._pick_sensor((PREVIEW_W, int(PREVIEW_W * ss[1] / ss[0])), 15, prefer_full=True)
            aspect = sensor["output_size"] if sensor else ss
            psize = fit_size(aspect, PREVIEW_W)
            kw = dict(main={"size": psize, "format": "BGR888"}, transform=transform,
                      controls=ctrls, display=None, encode=None)
            if sensor:
                kw["sensor"] = sensor
            conf = pc.create_preview_configuration(**kw)
        try:
            pc.align_configuration(conf, optimal=align)
        except Exception:
            pass
        pc.configure(conf)
        self._lores_w = conf["lores"]["size"][0] if conf.get("lores") else None
        pc.start()
        self.mode = mode
        try:
            sc = pc.camera_controls.get("ScalerCrop")
            if sc and sc[1]:
                self.caps.crop_max = tuple(sc[1])
        except Exception:
            pass
        # zoom crop depends on the mode's crop area, so send controls once more
        self.set_controls(build_controls(cfg, self.caps, "video" if mode == "video" else "photo"))
        main = conf["main"]["size"]
        self.log(f"[camera] {mode}: main {main[0]}x{main[1]}"
                 + (f", sensor {sensor['output_size'][0]}x{sensor['output_size'][1]}" if sensor else ""))
        return main

    def set_controls(self, controls):
        if self.picam2 is None or not controls:
            return
        c = {k: v for k, v in controls.items() if k in self.caps.controls}
        try:
            self.picam2.set_controls(c)
        except Exception as e:
            # one bad control must not stop the others
            self.log(f"[camera] set_controls failed ({e}); retrying one by one")
            for k, v in c.items():
                try:
                    self.picam2.set_controls({k: v})
                except Exception as e2:
                    self.log(f"[camera] control {k}={v} refused: {e2}")

    # ---------------------------------------------------------------- live frames
    def read(self):
        pc = self.picam2
        req = pc.capture_request()
        try:
            if self._snap is not None:
                base, q = self._snap
                self._snap = None
                try:
                    pc.options["quality"] = int(q)
                    req.save("main", base + ".jpg", format="JPEG")
                    md = req.get_metadata()
                    self._snap_result = ([base + ".jpg"], md, tuple(req.config["main"]["size"]))
                except Exception as e:
                    self._snap_result = e
            if self.mode == "video":
                rgb = yuv420_to_rgb(req.make_array("lores"), self._lores_w)
            else:
                rgb = req.make_array("main")
            md = req.get_metadata()
        finally:
            req.release()
        return rgb, md

    # ---------------------------------------------------------------- stills
    def capture_still(self, base, fmt, cfg, controls, size):
        pc = self.picam2
        exts = STILL_FORMATS[fmt][1]
        af_done = None
        if self.caps.has_af and not cfg.get("auto") and int(cfg.get("af_mode", 2)) == 1 \
                and cfg.get("af_on_capture", True):
            try:
                af_done = bool(pc.autofocus_cycle())
            except Exception as e:
                self.log(f"[camera] autofocus failed: {e}")
        kw = dict(main={"size": tuple(size), "format": "BGR888"}, transform=self._transform(cfg),
                  controls=controls)
        # Always read the whole sensor at its best bit depth: with a small photo size Picamera2 would
        # otherwise pick a cropped sensor mode and the photo would show less than the live view.
        full = [m for m in self.caps.modes if m["crop_full"]]
        if full:
            m = max(full, key=lambda m: (m["size"][0] * m["size"][1], m["bit_depth"]))
            kw["sensor"] = {"output_size": m["size"], "bit_depth": m["bit_depth"]}
        still = pc.create_still_configuration(**kw)
        try:
            pc.align_configuration(still, optimal=False)     # keep the full width (4056, not 4032)
        except Exception:
            pass
        pc.options["quality"] = int(cfg.get("jpeg_quality", 93))
        pc.options["compress_level"] = 3
        manual = not (cfg.get("auto") or cfg.get("ae_auto"))
        req = pc.switch_mode_and_capture_request(still, delay=0 if manual else 2)
        files = []
        try:
            md = req.get_metadata()
            fixed = None
            if self.flat is not None and exts != ["dng"]:
                from PIL import Image
                fixed = Image.fromarray(self.flat.apply(req.make_array("main"), md.get("ScalerCrop"),
                                                        (cfg.get("hflip"), cfg.get("vflip"))))
            for ext in exts:
                p = f"{base}.{ext}"
                if ext == "dng":
                    req.save_dng(p)
                elif fixed is not None:
                    pc.helpers.save(fixed, md, p, format=PIL_FORMAT[ext])
                else:
                    req.save("main", p, format=PIL_FORMAT[ext])
                files.append(p)
            real_size = tuple(req.config["main"]["size"])
        finally:
            req.release()
        # autofocus_cycle leaves AF in "auto"; put the user's controls back
        self.set_controls(build_controls(cfg, self.caps, self.mode or "photo"))
        if af_done is not None:
            md = dict(md)
            md["AfCycleFocused"] = af_done
        return files, md, real_size

    def snapshot(self, base, cfg):
        """Ask the live loop to save the next frame of the main stream as JPEG."""
        self._snap_result = None
        self._snap = (base, cfg.get("jpeg_quality", 93))
        t0 = time.time()
        while self._snap_result is None and time.time() - t0 < 5:
            self.read()
        r = self._snap_result
        if isinstance(r, Exception) or r is None:
            raise RuntimeError(f"snapshot failed: {r}")
        return r

    # ---------------------------------------------------------------- video
    def _make_encoder(self, codec, cfg):
        from picamera2.encoders import H264Encoder, MJPEGEncoder
        # must be an int: PyAV's add_stream(rate=...) refuses a float (Pi 5 software encoders)
        fps = max(1, int(round(float(cfg.get("video_fps", 30)))))
        br = int(float(cfg.get("video_bitrate_mbps", 0)) * 1_000_000) or None
        cls = H264Encoder if codec == "h264" else MJPEGEncoder
        try:
            enc = cls(bitrate=br, framerate=fps) if codec == "h264" else cls(bitrate=br)
        except TypeError:
            enc = cls(bitrate=br)
        if codec == "mjpeg" and hasattr(enc, "framerate"):
            try:
                enc.framerate = fps
            except Exception:
                pass
        return enc, br

    def _make_output(self, path, ext):
        from picamera2.outputs import FileOutput
        if ext in CONTAINERS:
            try:
                from picamera2.outputs import PyavOutput
                import av  # noqa: F401
                return PyavOutput(path)
            except Exception:
                from picamera2.outputs import FfmpegOutput
                return FfmpegOutput(path)
        return FileOutput(path)

    def start_recording(self, path, cfg):
        from picamera2.encoders import Quality
        pc = self.picam2
        if self.mode != "video":
            self.configure("video", cfg)
        _, codec, ext = VIDEO_FORMATS[cfg.get("video_format", "mp4_h264")]
        enc, br = self._make_encoder(codec, cfg)
        out = self._make_output(path, ext)
        q = None if br else getattr(Quality, VIDEO_QUALITY.get(cfg.get("video_quality", "high"),
                                                               VIDEO_QUALITY["high"])[1])
        try:
            pc.start_encoder(enc, out, quality=q)
        except Exception:
            # close the half-open file and do not leave an empty video behind
            try:
                out.stop()
            except Exception:
                pass
            try:
                if os.path.getsize(path) == 0:
                    os.remove(path)
            except OSError:
                pass
            raise
        self._encoder, self._output, self._rec_path = enc, out, path
        self.recording = True
        return path

    def stop_recording(self, pc=None):
        pc = pc or self.picam2
        path = self._rec_path
        if self.recording and pc is not None:
            try:
                pc.stop_encoder(self._encoder) if self._encoder is not None else pc.stop_encoder()
            except Exception as e:
                self.log(f"[camera] stop_encoder: {e}")
        self.recording = False
        self._encoder = self._output = None
        self._rec_path = None
        return path

    def autofocus(self):
        if not self.caps.has_af:
            return False
        try:
            ok = bool(self.picam2.autofocus_cycle())
            return ok
        except Exception as e:
            self.log(f"[camera] autofocus: {e}")
            return False
