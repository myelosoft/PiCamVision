#!/usr/bin/env python3
"""Exercise the real Picamera2 backend against tests/fakecam (picamera2 0.3.39 signatures)
for several sensors on Pi 5 (PISP) and Pi 4 (VC4).

  python3 tests/backend_fake_test.py            # all combinations
  python3 tests/backend_fake_test.py imx708 PISP  # one
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SENSORS = ["imx477", "imx708", "ov5647", "imx219", "imx296"]
PLATFORMS = ["PISP", "VC4"]


def one(sensor, platform):
    os.environ["FAKECAM_SENSOR"] = sensor
    os.environ["FAKECAM_PLATFORM"] = platform
    sys.path.insert(0, os.path.join(HERE, "fakecam"))
    sys.path.insert(1, ROOT)
    import picamera2
    from pcv import config as cfgmod
    from pcv.backend_base import CameraBusyError, NoCameraError
    from pcv.backend_picam2 import Picam2Backend
    from pcv.controls import build_controls
    from pcv.formats import VIDEO_FORMATS, video_sizes_for, max_fps_for, still_sizes_for, size_text
    from pcv.worker import still_size

    fails = []

    def check(ok, what):
        if not ok:
            fails.append(what)
            print(f"  FAIL {what}")

    tmp = tempfile.mkdtemp()
    log = []
    # two installed tuning files for this sensor
    from pcv import camera_db
    tdir = os.path.join(tmp, "pisp" if platform == "PISP" else "vc4")
    os.makedirs(tdir)
    for n in (f"{sensor}_scientific.json", f"{sensor}_noir.json", "other_noir.json"):
        open(os.path.join(tdir, n), "w").write("{}")
    camera_db.TUNING_DIRS[:] = [tdir]
    for want in (f"{sensor}_scientific.json", f"{sensor}_noir.json", "", "other_noir.json", "missing.json", ""):
        tb = Picam2Backend(log=log.append)
        c = tb.open(0, want)
        exp = want if want.startswith(sensor) else ""
        act = os.path.basename(tb.picam2.active_tuning or "")
        check(c.tuning == exp and act == exp, f"tuning {want!r}: reported {c.tuning!r}, active {act!r}")
        tb.close()
    log.clear()
    b = Picam2Backend(log=log.append)
    caps = b.open(0, "")
    cfg = cfgmod.load("/nonexistent")
    check(caps.model == sensor and caps.has_raw, "caps model / raw")
    check(caps.has_af == (sensor == "imx708"), "AF detection")
    check(caps.platform == ("pi5" if platform == "PISP" else "pi4"), "platform")
    real = picamera2.SENSORS[sensor]
    check(caps.controls["ExposureTime"][1] == real["exp"][1], f"shutter limit {caps.controls['ExposureTime']}")
    check(caps.controls["AnalogueGain"][1] == real["gain"][1], f"gain limit {caps.controls['AnalogueGain']}")
    check(1e6 / caps.controls["FrameDurationLimits"][0] >= max(m[1] for m in real["modes"]) - 1, "frame rate limit")
    # photo mode
    main = b.configure("photo", cfg)
    conf = [c for c in picamera2.CALLS if c[0] == "configure"][-1]
    sensor_mode = conf[3]
    full_modes = [m["size"] for m in caps.modes if m["crop_full"]]
    check(sensor_mode in full_modes or sensor_mode is None, f"preview uses a full-FOV sensor mode ({sensor_mode})")
    for _ in range(3):
        rgb, md = b.read()
    check(rgb.ndim == 3 and rgb.shape[2] == 3 and rgb.shape[1] == main[0], f"photo frame shape {rgb.shape}")
    # manual + auto controls are all accepted by the (strict) fake
    for auto in (True, False):
        c = dict(cfg, auto=auto, ae_auto=auto, awb_auto=auto, af_mode=0, shutter_us=5_000_000, gain=2.0, zoom=2.0)
        ctl = build_controls(c, caps, "photo")
        b.set_controls(ctl)
        check("ScalerCrop" in ctl, "zoom -> ScalerCrop")
        if not auto:
            check(ctl["ExposureTime"] == min(1_000_000, caps.controls["ExposureTime"][1]), "live view exposure capped at 1 s")
            check(("AeEnable" in ctl) == (platform == "VC4"), "AeEnable only where advertised")
    check(not any("refused" in l or "failed" in l for l in log), f"no refused controls: {[l for l in log if 'refused' in l or 'failed' in l][:2]}")
    # stills in every format, and a long manual exposure
    for fmt in caps.still_formats:
        base = os.path.join(tmp, f"still_{fmt.replace('+', '_')}")
        c = dict(cfg, photo_format=fmt)
        files, md, real = b.capture_still(base, fmt, c, build_controls(c, caps, "photo", for_still=True),
                                          still_size(c, caps))
        check(all(os.path.getsize(f) > 100 for f in files) and len(files) == (2 if fmt == "jpg+dng" else 1),
              f"still {fmt}: {files}")
    for key, sz in still_sizes_for(caps.sensor_size):
        c = dict(cfg, photo_size=key)
        files, md, real = b.capture_still(os.path.join(tmp, "size_" + key), "jpg", c,
                                          build_controls(c, caps, "photo", for_still=True), still_size(c, caps))
        ss = [x for x in picamera2.CALLS if x[0] == "still_sensor"][-1][1]
        check(ss == caps.sensor_size, f"photo {key} reads the whole sensor ({ss})")
        check(tuple(real) == tuple(sz) or abs(real[0] - sz[0]) <= 1, f"still size {key}: {real} vs {sz}")
    c = dict(cfg, auto=False, ae_auto=False, shutter_us=8_000_000, gain=4.0)
    ctl = build_controls(c, caps, "photo", for_still=True)
    exp_ok = ctl["ExposureTime"] == min(8_000_000, caps.controls["ExposureTime"][1])
    check(exp_ok and ctl["FrameDurationLimits"][1] >= ctl["ExposureTime"], f"long still exposure {ctl.get('ExposureTime')}")
    b.capture_still(os.path.join(tmp, "long"), "jpg", c, ctl, still_size(c, caps))
    # video: every format, every size, highest fps
    for vf in caps.video_formats:
        codec = VIDEO_FORMATS[vf][1]
        for vs in video_sizes_for(caps.sensor_size, codec):
            fps = int(min(30, max_fps_for(vs, caps.modes)))
            c = dict(cfg, mode="video", video_format=vf, video_size=size_text(vs), video_fps=fps)
            b.configure("video", c)
            rgb, md = b.read()
            check(rgb.ndim == 3 and rgb.shape[2] == 3, f"video live frame {vf} {vs}")
        check(abs(int(rgb[..., 0].mean()) - 180) < 6 and abs(int(rgb[..., 2].mean()) - 200) < 6,
              f"video live colours (R, B) = {rgb[..., 0].mean():.0f}, {rgb[..., 2].mean():.0f}, expected 180, 200")
        path = os.path.join(tmp, f"vid_{vf}.{VIDEO_FORMATS[vf][2]}")
        b.start_recording(path, c)
        for _ in range(3):
            b.read()
        if vf == caps.video_formats[0]:
            snap = b.snapshot(os.path.join(tmp, "snap"), c)
            check(os.path.exists(snap[0][0]), "snapshot while recording")
        b.stop_recording()
        check(os.path.exists(path) and os.path.getsize(path) > 1000, f"video {vf}")
    # high frame rate picks a fast sensor mode
    if max_fps_for((1280, 720), caps.modes) >= 90:
        c = dict(cfg, mode="video", video_format="mp4_h264", video_size="1280x720", video_fps=90)
        b.configure("video", c)
        conf = [x for x in picamera2.CALLS if x[0] == "configure"][-1]
        mode = next(m for m in caps.modes if m["size"] == conf[3])
        check(mode["fps"] >= 90, f"90 fps uses a fast sensor mode ({conf[3]})")
    b.configure("photo", cfg)
    if caps.has_af:
        check(b.autofocus(), "autofocus cycle")
        c = dict(cfg, auto=False, af_mode=1, af_on_capture=True)
        b.capture_still(os.path.join(tmp, "af"), "jpg", c, build_controls(c, caps, "photo", for_still=True),
                        still_size(c, caps))
        check(sum(1 for x in picamera2.CALLS if x[0] == "autofocus_cycle") >= 2, "AF before capture")
    b.close()
    # errors
    os.environ["FAKECAM_NONE"] = "1"
    try:
        Picam2Backend(log=log.append).open(0)
        check(False, "no camera -> NoCameraError")
    except NoCameraError:
        pass
    del os.environ["FAKECAM_NONE"]
    os.environ["FAKECAM_BUSY"] = "1"
    try:
        Picam2Backend(log=log.append).open(0)
        check(False, "busy -> CameraBusyError")
    except CameraBusyError:
        pass
    del os.environ["FAKECAM_BUSY"]
    os.environ["FAKECAM_TWO"] = "1"
    caps2 = Picam2Backend(log=log.append).open(1)
    check(len(caps2.cameras) == 2 and caps2.model == "imx708_wide" or caps2.model == sensor, "two cameras listed")
    print(f"{sensor:7s} {platform:4s} {'PASS' if not fails else 'FAIL'}  stills={len(caps.still_formats)} "
          f"videos={len(caps.video_formats)} modes={len(caps.modes)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    if len(sys.argv) == 3:
        sys.exit(one(sys.argv[1], sys.argv[2]))
    rc = 0
    for s in SENSORS:
        for p in PLATFORMS:
            r = subprocess.run([sys.executable, __file__, s, p], capture_output=True, text=True)
            print(r.stdout.strip() or r.stderr.strip()[-1500:])
            rc |= r.returncode
    print("RESULT:", "PASS" if rc == 0 else "FAIL")
    sys.exit(rc)
