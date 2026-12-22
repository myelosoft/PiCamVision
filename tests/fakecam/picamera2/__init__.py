"""Stand-in for picamera2 0.3.39, for testing PiCamVision without hardware.

Method signatures are copied from the real library; behaviour is simplified but
strict where the app could go wrong: unknown controls, bad stream keys, saving a
stream that does not exist, encoder/output misuse. Pick the sensor with the env var
FAKECAM_SENSOR (imx477, imx708, ov5647, imx219, imx296) and the platform with
FAKECAM_PLATFORM (PISP = Pi 5, VC4 = Pi 4).
"""
import os
import time

import numpy as np

from .platform import Platform, get_platform  # noqa: F401

CALLS = []      # (name, details) log for the tests

SENSORS = {
    "imx477": dict(pixel=(4056, 3040), exp=(13, 674181621), gain=(1.0, 22.26), af=False,
                   modes=[((1332, 990), 120.05, 10, (696, 528, 2664, 1980)),
                          ((2028, 1080), 50.03, 12, (0, 440, 4056, 2160)),
                          ((2028, 1520), 40.01, 12, (0, 0, 4056, 3040)),
                          ((4056, 3040), 10.0, 12, (0, 0, 4056, 3040))]),
    "imx708": dict(pixel=(4608, 2592), exp=(26, 112015443), gain=(1.122807, 16.0), af=True,
                   modes=[((1536, 864), 120.13, 10, (768, 432, 3072, 1728)),
                          ((2304, 1296), 56.03, 10, (0, 0, 4608, 2592)),
                          ((4608, 2592), 14.35, 10, (0, 0, 4608, 2592))]),
    "ov5647": dict(pixel=(2592, 1944), exp=(130, 969249), gain=(1.0, 63.9375), af=False,
                   modes=[((640, 480), 58.92, 10, (16, 0, 2560, 1920)),
                          ((1296, 972), 46.34, 10, (0, 0, 2592, 1944)),
                          ((1920, 1080), 32.81, 10, (348, 434, 1928, 1080)),
                          ((2592, 1944), 15.63, 10, (0, 0, 2592, 1944))]),
    "imx219": dict(pixel=(3280, 2464), exp=(75, 11766829), gain=(1.0, 10.666), af=False,
                   modes=[((640, 480), 103.33, 10, (1000, 752, 1280, 960)),
                          ((1640, 1232), 41.85, 10, (0, 0, 3280, 2464)),
                          ((1920, 1080), 47.57, 10, (680, 692, 1920, 1080)),
                          ((3280, 2464), 21.19, 10, (0, 0, 3280, 2464))]),
    "imx296": dict(pixel=(1456, 1088), exp=(29, 15534385), gain=(1.0, 251.188), af=False,
                   modes=[((1456, 1088), 60.38, 10, (0, 0, 1456, 1088))]),
}


def _sensor():
    return os.environ.get("FAKECAM_SENSOR", "imx477")


class _Stream:
    pass


class CompletedRequest:
    def __init__(self, picam2, config):
        self.picam2 = picam2
        self.config = dict(config)
        self.released = False
        self._md = picam2._metadata()

    def get_metadata(self):
        return dict(self._md)

    def make_array(self, name):
        cfg = self.config.get(name)
        if cfg is None:
            raise RuntimeError(f"Stream {name!r} is not defined")
        w, h = cfg["size"]
        fmt = cfg["format"]
        if fmt in ("BGR888", "RGB888"):
            a = np.zeros((h, w, 3), np.uint8)
            a[...] = (180, 160, 200)
            return a
        if fmt in ("XBGR8888", "XRGB8888"):
            return np.full((h, w, 4), 128, np.uint8)
        if fmt == "YUV420":
            stride = (w + 63) // 64 * 64
            import cv2   # same colour as the RGB stream, so swapped U/V planes are noticed
            rgb = np.zeros((h, stride, 3), np.uint8)
            rgb[...] = (180, 160, 200)
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2YUV_I420)
        raise RuntimeError(f"fake: make_array of format {fmt}")

    def save(self, name, file_output, format=None, exif_data=None):
        cfg = self.config.get(name)
        if cfg is None:
            raise RuntimeError(f'Stream {name!r} is not defined')
        fmt = (format or str(file_output).split(".")[-1]).lower()
        if cfg["format"] == "YUV420" and fmt not in ("jpg", "jpeg"):
            raise RuntimeError("fake: YUV420 can only be saved as JPEG here")
        from PIL import Image
        arr = self.make_array(name)
        if arr.ndim == 2:
            h = arr.shape[0] * 2 // 3
            arr = np.repeat(arr[:h, :cfg["size"][0], None], 3, axis=2)
        pil = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "tif": "TIFF", "tiff": "TIFF", "bmp": "BMP"}[fmt]
        Image.fromarray(arr[..., :3]).save(file_output, format=pil,
                                           **({"quality": self.picam2.options.get("quality", 90)} if pil == "JPEG" else {}))
        CALLS.append(("save", (name, os.path.basename(str(file_output)), format)))

    def save_dng(self, file_output, name="raw"):
        if self.config.get(name) is None:
            raise RuntimeError(f'Stream {name!r} is not defined')
        with open(file_output, "wb") as f:
            f.write(b"II*\x00" + b"\x00" * 400_000)
        CALLS.append(("save_dng", os.path.basename(str(file_output))))

    def release(self):
        if self.released:
            raise RuntimeError("CompletedRequest: lock now has negative ref_count")
        self.released = True


class _CameraManager:
    def __init__(self):
        self.cameras, self._cms = {}, None


class Picamera2:
    _cm = _CameraManager()

    @staticmethod
    def global_camera_info():
        if os.environ.get("FAKECAM_NONE"):
            return []
        if Picamera2._cm._cms is None:      # libcamera reads the tuning file when it lists the cameras
            t = os.environ.get("LIBCAMERA_RPI_TUNING_FILE")
            Picamera2._cm._cms = {"tuning": t, "ok": t is None or os.path.exists(t)}
        if not Picamera2._cm._cms["ok"]:
            return []
        cams = [{"Model": _sensor(), "Location": 2, "Rotation": 180, "Id": "/base/axi/pcie@120000/rp1/i2c@88000/imx@1a", "Num": 0}]
        if os.environ.get("FAKECAM_TWO"):
            cams.append({"Model": "imx708_wide", "Location": 2, "Rotation": 180, "Id": "/base/axi/pcie@120000/rp1/i2c@80000/imx708@1a", "Num": 1})
        return cams

    @staticmethod
    def load_tuning_file(tuning_file, dir=None):
        CALLS.append(("load_tuning_file", tuning_file))
        return {"version": 2.0, "file": tuning_file}

    def __init__(self, camera_num=0, verbose_console=None, tuning=None, allocator=None):
        if os.environ.get("FAKECAM_BUSY"):
            raise RuntimeError("Failed to acquire camera: Device or resource busy")
        self.camera_num = camera_num
        self.tuning = tuning
        if tuning is None:
            os.environ.pop("LIBCAMERA_RPI_TUNING_FILE", None)
        elif isinstance(tuning, str):
            os.environ["LIBCAMERA_RPI_TUNING_FILE"] = tuning
        else:
            os.environ["LIBCAMERA_RPI_TUNING_FILE"] = "/tmp/deleted-after-init"   # as the real library does
        if not self.global_camera_info():
            raise RuntimeError("no camera")
        self.active_tuning = Picamera2._cm._cms["tuning"]
        Picamera2._cm.cameras[camera_num] = self
        self.s = SENSORS[_sensor()]
        self.started = False
        self.camera_config = None
        self.options = {}
        self.helpers = self
        self._ctrl = {}
        self._encoders = set()
        self.sensor_resolution = self.s["pixel"]
        CALLS.append(("open", camera_num, tuning))
        pi5 = get_platform() == Platform.PISP
        c = {
            # placeholders until the first configure, exactly as libcamera reports them
            "AeEnable": (False, True, None), "ExposureTime": (1, 66666, 20000),
            "AnalogueGain": (1.0, 16.0, 1.0),
            "ExposureValue": (-8.0, 8.0, 0.0), "AeMeteringMode": (0, 3, 0), "AeExposureMode": (0, 3, 0),
            "AeConstraintMode": (0, 3, 0), "AwbEnable": (False, True, None), "AwbMode": (0, 7, 0),
            "ColourGains": (0.0, 32.0, None), "Brightness": (-1.0, 1.0, 0.0), "Contrast": (0.0, 32.0, 1.0),
            "Saturation": (0.0, 32.0, 1.0), "Sharpness": (0.0, 16.0, 1.0), "NoiseReductionMode": (0, 4, 0),
            "FrameDurationLimits": (33333, 120000, 33333),
            "ScalerCrop": ((0, 0, 64, 64), (0, 0, *self.s["pixel"]), (0, 0, *self.s["pixel"])),
        }
        if pi5:
            c["HdrMode"] = (0, 4, 0)
            c.pop("AeEnable")          # new libcamera: ExposureTimeMode instead
            c["ExposureTimeMode"] = (0, 1, 0)
            c["AnalogueGainMode"] = (0, 1, 0)
        if self.s["af"]:
            c.update({"AfMode": (0, 2, 0), "AfTrigger": (0, 1, 0), "LensPosition": (0.0, 15.0, 1.0),
                      "AfRange": (0, 2, 0), "AfSpeed": (0, 1, 0), "AfMetering": (0, 1, 0), "AfWindows": (None, None, None)})
        self.camera_controls = c

    def save(self, img, metadata, file_output, format=None, exif_data=None):     # Helpers.save
        img.save(file_output, format=format, **({"quality": self.options.get("quality", 90)} if format == "JPEG" else {}))
        CALLS.append(("helpers.save", os.path.basename(str(file_output)), format))

    @property
    def camera_properties(self):
        return {"Model": _sensor(), "PixelArraySize": self.s["pixel"],
                "ScalerCropMaximum": (0, 0, *self.s["pixel"]), "UnitCellSize": (1550, 1550)}

    @property
    def sensor_modes(self):
        if self.started:
            raise RuntimeError("fake: sensor_modes while started")
        self._real_limits(self.s["modes"][-1])
        return [{"format": "SRGGB10_CSI2P", "unpacked": "SRGGB10", "bit_depth": bd, "size": sz, "fps": fps,
                 "crop_limits": cl, "exposure_limits": (self.s["exp"][0], self.s["exp"][1], None)}
                for sz, fps, bd, cl in self.s["modes"]]

    # -------------------------------------------------- configs
    _VALID = ("format", "size", "stride", "preserve_ar")

    def _stream(self, default, updates):
        if updates is None:
            return None
        d = dict(default)
        for k, v in updates.items():
            if k not in self._VALID:
                raise ValueError(f"Bad key {k!r}: valid stream configuration keys are {self._VALID}")
            d[k] = v
        return d

    def _config(self, use_case, main, lores, raw, transform, colour_space, buffer_count, controls,
                display, encode, queue, sensor, main_default):
        main = self._stream({"format": main_default[0], "size": main_default[1]}, main)
        lores = self._stream({"format": "YUV420", "size": main["size"]}, lores)
        raw = self._stream({"format": "SRGGB12", "size": main["size"]}, raw)
        if sensor:
            for k in sensor:
                if k not in ("output_size", "bit_depth"):
                    raise ValueError(f"fake: bad sensor key {k}")
        cfg = {"use_case": use_case, "transform": transform, "colour_space": colour_space,
               "buffer_count": buffer_count, "queue": queue, "main": main, "lores": lores, "raw": raw,
               "controls": dict(controls), "sensor": sensor}
        for nm, key in (("display", display), ("encode", encode)):
            if key is not None and cfg.get(key) is None:
                raise RuntimeError(f"{nm.capitalize()} stream {key} was not defined")
        cfg["display"], cfg["encode"] = display, encode
        if lores is not None:
            if lores["size"][0] > main["size"][0] or lores["size"][1] > main["size"][1]:
                raise RuntimeError("fake: lores stream must not be larger than main")
            if get_platform() == Platform.VC4 and lores["format"] != "YUV420":
                raise RuntimeError("fake: Pi 4 lores must be YUV420")
        return cfg

    def create_preview_configuration(self, main={}, lores=None, raw={}, transform=None, colour_space=None,
                                     buffer_count=4, controls={}, display="main", encode="main", queue=True,
                                     sensor={}, use_case="preview"):
        return self._config(use_case, main, lores, raw, transform, colour_space, buffer_count, controls,
                            display, encode, queue, sensor, ("XBGR8888", (640, 480)))

    def create_still_configuration(self, main={}, lores=None, raw={}, transform=None, colour_space=None,
                                   buffer_count=1, controls={}, display=None, encode=None, queue=True,
                                   sensor={}, use_case="still"):
        return self._config(use_case, main, lores, raw, transform, colour_space, buffer_count, controls,
                            display, encode, queue, sensor, ("BGR888", self.sensor_resolution))

    def create_video_configuration(self, main={}, lores=None, raw={}, transform=None, colour_space=None,
                                   buffer_count=6, controls={}, display="main", encode="main", queue=True,
                                   sensor={}, use_case="video"):
        return self._config(use_case, main, lores, raw, transform, colour_space, buffer_count, controls,
                            display, encode, queue, sensor, ("XBGR8888", (1280, 720)))

    @staticmethod
    def align_configuration(config, optimal=True):
        for k in ("main", "lores"):
            s = config.get(k)
            if s:
                w, h = s["size"]
                a = (128 if s["format"] == "YUV420" else 64) if optimal else 2
                s["size"] = (w // a * a, h // 2 * 2)

    def _real_limits(self, mode):
        self.camera_controls["ExposureTime"] = (self.s["exp"][0], self.s["exp"][1], 20000)
        self.camera_controls["AnalogueGain"] = (self.s["gain"][0], self.s["gain"][1], 1.0)
        self.camera_controls["FrameDurationLimits"] = (int(1e6 / mode[1]), self.s["exp"][1] + 500, 33333)

    def configure(self, camera_config=None):
        if self.started:
            raise RuntimeError("Camera must be stopped before configuring")
        self.camera_config = camera_config
        want = (camera_config.get("sensor") or {}).get("output_size")
        self._real_limits(next((m for m in self.s["modes"] if m[0] == want), self.s["modes"][-1]))
        self.set_controls(camera_config.get("controls", {}))
        CALLS.append(("configure", camera_config["use_case"], camera_config["main"]["size"],
                      (camera_config.get("sensor") or {}).get("output_size")))

    def start(self, config=None, show_preview=False):
        if self.camera_config is None:
            raise RuntimeError("Camera has not been configured")
        self.started = True

    def stop(self):
        self.started = False

    def close(self):
        self.started = False
        Picamera2._cm.cameras.pop(self.camera_num, None)
        if not Picamera2._cm.cameras:
            Picamera2._cm._cms = None
        CALLS.append(("close",))

    # -------------------------------------------------- controls
    def set_controls(self, controls):
        for k, v in controls.items():
            if k not in self.camera_controls:
                raise RuntimeError(f"Control {k} is not advertised by libcamera")
            lo, hi, _ = self.camera_controls[k]
            if k in ("ScalerCrop",):
                assert len(v) == 4 and all(isinstance(x, int) for x in v), (k, v)
            elif k in ("FrameDurationLimits",):
                assert len(v) == 2 and all(isinstance(x, int) for x in v) and v[0] <= v[1], (k, v)
            elif k == "ColourGains":
                assert len(v) == 2 and all(isinstance(x, float) for x in v), (k, v)
            elif isinstance(lo, bool):
                assert isinstance(v, bool), (k, v)
            elif isinstance(lo, (int, float)) and k not in ("ExposureTime", "AnalogueGain"):  # libcamera clamps those
                assert lo <= v <= hi, f"{k}={v} outside {lo}..{hi}"
            self._ctrl[k] = v
        CALLS.append(("set_controls", dict(controls)))

    def _metadata(self):
        e = self._ctrl.get("ExposureTime") or 9992
        g = self._ctrl.get("AnalogueGain") or 1.1
        md = {"ExposureTime": int(e), "AnalogueGain": float(g), "DigitalGain": 1.0,
              "ColourGains": self._ctrl.get("ColourGains", (2.1, 1.7)) if self._ctrl.get("AwbEnable") is False
              else (2.1, 1.7), "ColourTemperature": 5100, "Lux": 300.0, "SensorTimestamp": time.monotonic_ns(),
              "FrameDuration": 33333, "SensorTemperature": 40.0,
              "ScalerCrop": tuple(self._ctrl.get("ScalerCrop", (0, 0, *self.s["pixel"])))}
        if self.s["af"]:
            md["LensPosition"] = float(self._ctrl.get("LensPosition", 1.5))
            md["AfState"] = 2
        return md

    # -------------------------------------------------- capture
    def capture_request(self, wait=None, signal_function=None, flush=None):
        if not self.started:
            raise RuntimeError("fake: capture_request while stopped")
        time.sleep(0.01)
        return CompletedRequest(self, self.camera_config)

    def switch_mode_and_capture_request(self, camera_config, wait=None, signal_function=None, delay=0):
        if self._encoders:
            raise RuntimeError("fake: mode switch while an encoder is running")
        if not self.started:
            raise RuntimeError("fake: switch_mode while stopped")
        old = self.camera_config
        CALLS.append(("still_sensor", (camera_config.get("sensor") or {}).get("output_size")))
        self.set_controls(camera_config.get("controls", {}))
        req = CompletedRequest(self, camera_config)
        self.camera_config = old
        CALLS.append(("switch_capture", camera_config["main"]["size"], camera_config["raw"] is not None, delay))
        return req

    def autofocus_cycle(self, wait=None, signal_function=None):
        if "AfMode" not in self.camera_controls:
            raise RuntimeError("Control AfMode is not advertised by libcamera")
        self._ctrl["AfMode"] = 1
        CALLS.append(("autofocus_cycle",))
        return True

    # -------------------------------------------------- encoders
    def start_encoder(self, encoder=None, output=None, pts=None, quality=None, name=None):
        if not self.started:
            pass  # real lib allows starting before start()
        enc_stream = self.camera_config.get("encode") or "main"
        if self.camera_config.get(enc_stream) is None:
            raise RuntimeError("Encode stream not defined")
        rate = getattr(encoder, "framerate", None)
        if type(encoder).__name__.startswith("Libav") and not hasattr(rate, "numerator"):
            output.start()      # the real library has opened the file by now
            open(output.file, "ab").close()
            raise AttributeError("'float' object has no attribute 'numerator'")   # PyAV add_stream(rate=float)
        encoder.output = output
        encoder._quality = quality
        encoder._t0 = time.time()
        encoder._size = tuple(self.camera_config[enc_stream]["size"])
        fd = self._ctrl.get("FrameDurationLimits", (33333, 33333))
        encoder._fps = round(1e6 / fd[0], 2) if fd and fd[0] else 30
        output.start()
        self._encoders.add(encoder)
        CALLS.append(("start_encoder", type(encoder).__name__, type(output).__name__,
                      getattr(quality, "name", quality), getattr(encoder, "bitrate", None)))

    @staticmethod
    def _write_real_video(e):
        """Make a genuine file (ffmpeg test pattern) with the encoder's codec, size, fps and duration."""
        import shutil
        import subprocess
        path = e.output.file
        dur = max(0.5, time.time() - e._t0)
        w, h = e._size
        mjpeg = "Mjpeg" in type(e).__name__ or "MJPEG" in type(e).__name__
        ext = str(path).rsplit(".", 1)[-1].lower()
        if not shutil.which("ffmpeg"):
            e.output.write(b"\x00\x00\x00\x01" + b"\x11" * 20000)
            return
        fmt = {"h264": ["-f", "h264"], "mjpeg": ["-f", "mjpeg"]}.get(ext, [])
        codec = ["-c:v", "mjpeg", "-q:v", "5"] if mjpeg else ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"testsrc=size={w}x{h}:rate={e._fps}", "-t", f"{dur:.2f}", *codec, *fmt, str(path)],
                       capture_output=True, timeout=300, stdin=subprocess.DEVNULL)

    def stop_encoder(self, encoders=None):
        if encoders is None:
            encs = list(self._encoders)
        elif isinstance(encoders, (list, set, tuple)):
            encs = list(encoders)
        else:
            encs = [encoders]
        for e in encs:
            if e not in self._encoders:
                raise RuntimeError("fake: stopping an encoder that is not running")
            self._write_real_video(e)
            e.output.stop()
            self._encoders.discard(e)
        CALLS.append(("stop_encoder", len(encs)))
