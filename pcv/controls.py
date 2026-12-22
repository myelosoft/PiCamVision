"""Settings -> libcamera controls (pure functions, no camera needed).

Only controls the camera actually offers (caps.controls) are returned, so the
same code serves every sensor from Camera Module 1 to the HQ Camera.
Manual exposure / gain use the picamera2 convention: a value > 0 is manual,
0 returns to automatic (works on old libcamera with AeEnable and on new
libcamera with ExposureTimeMode / AnalogueGainMode).
"""

PREVIEW_MAX_EXPOSURE_US = 1_000_000      # live view never waits longer than 1 s per frame
PHOTO_PREVIEW_FD = (33333, 83333)        # live view in photo mode: 12-30 fps (more only costs CPU)

AWB_MODES = ["Auto", "Incandescent", "Tungsten", "Fluorescent", "Indoor", "Daylight", "Cloudy"]
METERING = ["Centre-weighted", "Spot", "Matrix"]
EXPOSURE_MODES = ["Normal", "Short", "Long"]
AF_MODES = ["Manual", "Auto (single)", "Continuous"]
AF_RANGES = ["Normal", "Macro", "Full"]
DENOISE = {-1: "Default", 0: "Off", 1: "Fast", 2: "High quality", 3: "Minimal"}
HDR_MODES = {0: "Off", 1: "Multi-exposure (unmerged)", 2: "Multi-exposure", 3: "Single exposure",
             4: "Night"}

# Shutter stops for the slider (µs); the camera's own min/max trims this list
SHUTTER_STOPS = [
    100, 125, 156, 200, 250, 313, 400, 500, 625, 800, 1000, 1250, 1563, 2000, 2500, 3125, 4000,
    5000, 6250, 8000, 10000, 12500, 16667, 20000, 25000, 33333, 40000, 50000, 66667, 76923,
    100000, 125000, 166667, 200000, 250000, 333333, 400000, 500000, 625000, 769231, 1000000,
    1300000, 1600000, 2000000, 2500000, 3200000, 4000000, 5000000, 6000000, 8000000, 10000000,
    13000000, 15000000, 20000000, 25000000, 30000000, 45000000, 60000000, 90000000, 120000000,
    180000000, 240000000, 300000000, 400000000, 500000000, 600000000, 670000000,
]


def ctrl_range(caps, name, fallback=None):
    """(min, max, default) of a control, or fallback when the camera lacks it."""
    r = caps.controls.get(name) if caps else None
    if not r:
        return fallback
    lo, hi, df = r
    return lo, hi, df


def shutter_stops(caps):
    lo, hi, _ = ctrl_range(caps, "ExposureTime", (100, 1_000_000, 10000))
    lo = max(int(lo or 1), 1)
    hi = int(hi or 1_000_000)
    stops = [s for s in SHUTTER_STOPS if lo <= s <= hi]
    if not stops or stops[-1] < hi * 0.9:
        stops.append(hi)
    return stops


def shutter_label(us):
    us = float(us)
    if us <= 0:
        return "auto"
    if us >= 1_000_000:
        s = us / 1e6
        return f"{s:.0f} s" if s >= 10 else f"{s:.1f} s".replace(".0 s", " s")
    den = 1e6 / us
    if den >= 2:
        return f"1/{den:.0f} s"
    return f"{us / 1e6:.2f} s"


def iso_label(gain):
    return f"{gain:.1f}× (≈ ISO {int(round(gain * 100))})"


def has(caps, name):
    return bool(caps and name in caps.controls)


def clamp(v, rng):
    if not rng:
        return v
    lo, hi, _ = rng
    if lo is not None and v < lo:
        v = lo
    if hi is not None and v > hi:
        v = hi
    return v


def frame_duration_for(cfg, caps, mode):
    """FrameDurationLimits (µs) for the live stream of this mode."""
    fd_lo, fd_hi, _ = ctrl_range(caps, "FrameDurationLimits", (100, 1_000_000_000, 33333))
    fd_lo = max(int(fd_lo or 100), 100)
    if mode == "video":
        fd = int(round(1e6 / max(1, float(cfg.get("video_fps", 30)))))
        fd = max(fd, fd_lo)
        return (fd, fd)
    lo, hi = PHOTO_PREVIEW_FD
    lo = max(lo, fd_lo)
    if not effective_ae_auto(cfg):
        exp = preview_exposure(cfg, caps)
        hi = max(hi, exp + 1000)
    if fd_hi:
        hi = min(hi, int(fd_hi))
    return (lo, max(lo, hi))


def effective_ae_auto(cfg):
    return bool(cfg.get("auto", True) or cfg.get("ae_auto", True))


def effective_awb_auto(cfg):
    return bool(cfg.get("auto", True) or cfg.get("awb_auto", True))


def preview_exposure(cfg, caps):
    exp = int(cfg.get("shutter_us", 10000))
    exp = int(clamp(exp, ctrl_range(caps, "ExposureTime")))
    return min(exp, PREVIEW_MAX_EXPOSURE_US)


def video_exposure_limit(cfg):
    return int(1e6 / max(1, float(cfg.get("video_fps", 30))))


def build_controls(cfg, caps, mode="photo", for_still=False):
    """Controls dict for set_controls()/configs. for_still=True gives the full manual exposure."""
    c = {}
    auto = bool(cfg.get("auto", True))

    # --- exposure ---
    if effective_ae_auto(cfg):
        if has(caps, "AeEnable"):
            c["AeEnable"] = True
        if has(caps, "ExposureTime"):
            c["ExposureTime"] = 0
        if has(caps, "AnalogueGain"):
            c["AnalogueGain"] = 0
        if has(caps, "ExposureValue"):
            c["ExposureValue"] = 0.0 if auto else float(clamp(cfg.get("ev", 0.0),
                                                              ctrl_range(caps, "ExposureValue")))
        if has(caps, "AeMeteringMode"):
            c["AeMeteringMode"] = 0 if auto else int(cfg.get("metering", 0))
        if has(caps, "AeExposureMode"):
            c["AeExposureMode"] = 0 if auto else int(cfg.get("exposure_mode", 0))
    else:
        exp = int(clamp(int(cfg.get("shutter_us", 10000)), ctrl_range(caps, "ExposureTime")))
        if not for_still:
            exp = min(exp, PREVIEW_MAX_EXPOSURE_US)
            if mode == "video":
                exp = min(exp, video_exposure_limit(cfg))
        gain = float(clamp(float(cfg.get("gain", 1.0)), ctrl_range(caps, "AnalogueGain")))
        if has(caps, "AeEnable"):
            c["AeEnable"] = False
        if has(caps, "ExposureTime"):
            c["ExposureTime"] = max(1, exp)
        if has(caps, "AnalogueGain"):
            c["AnalogueGain"] = max(1.0, gain)
        if for_still and has(caps, "FrameDurationLimits"):
            fd_lo, fd_hi, _ = ctrl_range(caps, "FrameDurationLimits")
            hi = max(exp + 1000, 33333)
            if fd_hi:
                hi = min(hi, int(fd_hi))
            c["FrameDurationLimits"] = (max(int(fd_lo or 100), 100), hi)

    # --- white balance ---
    if effective_awb_auto(cfg):
        if has(caps, "AwbEnable"):
            c["AwbEnable"] = True
        if has(caps, "AwbMode"):
            c["AwbMode"] = 0 if auto else int(cfg.get("awb_mode", 0))
    elif has(caps, "ColourGains"):
        if has(caps, "AwbEnable"):
            c["AwbEnable"] = False
        c["ColourGains"] = (float(cfg.get("red_gain", 2.0)), float(cfg.get("blue_gain", 1.6)))

    # --- focus ---
    if has(caps, "AfMode"):
        af = 2 if auto else int(cfg.get("af_mode", 2))
        c["AfMode"] = af
        if af == 0 and has(caps, "LensPosition"):
            c["LensPosition"] = float(clamp(float(cfg.get("lens_pos", 1.0)),
                                            ctrl_range(caps, "LensPosition")))
        if has(caps, "AfRange"):
            c["AfRange"] = 0 if auto else int(cfg.get("af_range", 0))

    # --- image tuning (kept even in auto: they are "look" settings, defaults = neutral) ---
    for key, name in (("brightness", "Brightness"), ("contrast", "Contrast"),
                      ("saturation", "Saturation"), ("sharpness", "Sharpness")):
        if has(caps, name):
            c[name] = float(clamp(float(cfg.get(key, DEFAULT_LOOK[key])), ctrl_range(caps, name)))
    dn = int(cfg.get("denoise", -1))
    if dn >= 0 and has(caps, "NoiseReductionMode"):
        c["NoiseReductionMode"] = dn
    if has(caps, "HdrMode") and int(cfg.get("hdr", 0)) in caps.hdr_modes:
        c["HdrMode"] = int(cfg.get("hdr", 0))

    # --- frame rate of the live stream ---
    if has(caps, "FrameDurationLimits") and not for_still:
        c["FrameDurationLimits"] = frame_duration_for(cfg, caps, mode)

    # --- digital zoom ---
    crop = zoom_crop(caps, float(cfg.get("zoom", 1.0)))
    if crop and has(caps, "ScalerCrop"):
        c["ScalerCrop"] = crop
    return c


DEFAULT_LOOK = {"brightness": 0.0, "contrast": 1.0, "saturation": 1.0, "sharpness": 1.0}


def zoom_crop(caps, zoom):
    """Centred ScalerCrop rectangle for a zoom factor, or the full area at 1x."""
    full = getattr(caps, "crop_max", None) if caps else None
    if not full:
        return None
    x0, y0, w, h = full
    z = max(1.0, min(float(zoom), 16.0))
    cw, ch = int(w / z) // 2 * 2, int(h / z) // 2 * 2
    return (x0 + (w - cw) // 2, y0 + (h - ch) // 2, cw, ch)


def describe(c):
    """Short human text of a controls dict (for logs and sidecars)."""
    out = {}
    for k, v in c.items():
        out[k] = list(v) if isinstance(v, tuple) else v
    return out
