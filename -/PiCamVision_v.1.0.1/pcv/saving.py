"""Sidecar JSON, the per-folder CSV log, and time-lapse -> video."""
import csv
import json
import os
import shutil
import subprocess
import time

from .brand import APP_NAME, VERSION

META_KEYS = ["ExposureTime", "AnalogueGain", "DigitalGain", "ColourGains", "ColourTemperature",
             "Lux", "LensPosition", "FocusFoM", "AfState", "SensorTemperature", "FrameDuration",
             "SensorTimestamp", "ScalerCrop"]
CSV_FIELDS = ["time", "file", "kind", "format", "width", "height", "camera", "sample", "note",
              "exposure_us", "analogue_gain", "colour_gains", "colour_temp_k", "lens_position",
              "auto"]


def clean_meta(md):
    out = {}
    for k in META_KEYS:
        if k in (md or {}):
            v = md[k]
            if isinstance(v, (tuple, list)):
                v = [round(float(x), 4) if isinstance(x, float) else x for x in v]
            elif isinstance(v, float):
                v = round(v, 4)
            out[k] = v
    return out


def sidecar_data(kind, files, cfg, caps, md, size, controls=None, extra=None):
    d = {
        "app": APP_NAME, "version": VERSION, "kind": kind,
        "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "files": [os.path.basename(f) for f in files],
        "camera": {"model": caps.model, "name": caps.name,
                   "sensor_size": list(caps.sensor_size), "platform": caps.platform,
                   "tuning": caps.tuning or "default"},
        "size": list(size) if size else None,
        "sample": cfg.get("sample", ""), "note": cfg.get("note", ""),
        "settings": {k: cfg.get(k) for k in (
            "auto", "ae_auto", "shutter_us", "gain", "ev", "awb_auto", "awb_mode", "red_gain",
            "blue_gain", "af_mode", "lens_pos", "brightness", "contrast", "saturation", "sharpness",
            "denoise", "hdr", "hflip", "vflip", "zoom")},
        "controls_sent": {k: (list(v) if isinstance(v, tuple) else v) for k, v in (controls or {}).items()},
        "metadata": clean_meta(md),
    }
    if extra:
        d.update(extra)
    return d


def write_sidecar(base_path, data):
    p = base_path + ".json"
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)
        return p
    except OSError:
        return None


def append_csv(folder, kind, files, cfg, caps, md, size, fmt):
    p = os.path.join(folder, "captures.csv")
    new = not os.path.exists(p)
    m = md or {}
    row = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "file": ";".join(os.path.basename(f) for f in files),
        "kind": kind, "format": fmt,
        "width": size[0] if size else "", "height": size[1] if size else "",
        "camera": caps.name, "sample": cfg.get("sample", ""), "note": cfg.get("note", ""),
        "exposure_us": m.get("ExposureTime", ""), "analogue_gain": _r(m.get("AnalogueGain")),
        "colour_gains": " ".join(str(_r(x)) for x in (m.get("ColourGains") or [])),
        "colour_temp_k": m.get("ColourTemperature", ""), "lens_position": _r(m.get("LensPosition")),
        "auto": int(bool(cfg.get("auto"))),
    }
    try:
        with open(p, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)
        return p
    except OSError:
        return None


def _r(v):
    return round(float(v), 4) if isinstance(v, (int, float)) else ("" if v is None else v)


def frames_to_video(files, out_path, fps=10, log=print):
    """Join time-lapse stills into an MP4. Uses ffmpeg when present, else OpenCV."""
    files = [f for f in files if f.lower().endswith((".jpg", ".png", ".tif", ".bmp"))]
    if not files:
        return None
    ff = shutil.which("ffmpeg")
    if ff:
        lst = out_path + ".txt"
        try:
            with open(lst, "w", encoding="utf-8") as f:
                for fn in files:
                    f.write(f"file '{os.path.abspath(fn)}'\nduration {1.0 / fps:.6f}\n")
                f.write(f"file '{os.path.abspath(files[-1])}'\n")
            cmd = [ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                   "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-r", str(fps),
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out_path]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600, stdin=subprocess.DEVNULL)
            if r.returncode == 0 and os.path.exists(out_path):
                return out_path
            log(f"[timelapse] ffmpeg failed: {r.stderr.strip()[:300]}")
        except Exception as e:
            log(f"[timelapse] ffmpeg error: {e}")
        finally:
            try:
                os.remove(lst)
            except OSError:
                pass
    try:
        import cv2
        first = cv2.imread(files[0])
        if first is None:
            return None
        h, w = first.shape[:2]
        w, h = w // 2 * 2, h // 2 * 2
        vw = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*"mp4v"), float(fps), (w, h))
        for fn in files:
            img = cv2.imread(fn)
            if img is None:
                continue
            if img.shape[1] != w or img.shape[0] != h:
                img = cv2.resize(img, (w, h))
            vw.write(img)
        vw.release()
        return out_path if os.path.exists(out_path) else None
    except Exception as e:
        log(f"[timelapse] could not make video: {e}")
        return None
