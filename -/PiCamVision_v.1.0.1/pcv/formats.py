"""Output formats, sizes and file naming."""
import os
import re
import time

# key -> (label, extensions written)
STILL_FORMATS = {
    "jpg": ("JPEG (.jpg)", ["jpg"]),
    "png": ("PNG – lossless (.png)", ["png"]),
    "tiff": ("TIFF – lossless (.tif)", ["tif"]),
    "bmp": ("BMP (.bmp)", ["bmp"]),
    "dng": ("DNG – RAW sensor data (.dng)", ["dng"]),
    "jpg+dng": ("JPEG + DNG", ["jpg", "dng"]),
}
STILL_ORDER = ["jpg", "png", "tiff", "bmp", "dng", "jpg+dng"]
PIL_FORMAT = {"jpg": "JPEG", "png": "PNG", "tif": "TIFF", "bmp": "BMP"}

# key -> (label, codec, extension)
VIDEO_FORMATS = {
    "mp4_h264": ("MP4 – H.264 (.mp4)", "h264", "mp4"),
    "mkv_h264": ("MKV – H.264 (.mkv)", "h264", "mkv"),
    "h264": ("Raw H.264 stream (.h264)", "h264", "h264"),
    "avi_mjpeg": ("AVI – MJPEG (.avi)", "mjpeg", "avi"),
    "mkv_mjpeg": ("MKV – MJPEG (.mkv)", "mjpeg", "mkv"),
    "mjpeg": ("Raw MJPEG stream (.mjpeg)", "mjpeg", "mjpeg"),
}
VIDEO_ORDER = ["mp4_h264", "mkv_h264", "h264", "avi_mjpeg", "mkv_mjpeg", "mjpeg"]
CONTAINERS = {"mp4", "mkv", "avi"}

# H.264 level 4.2 limit (what the Pi 4 hardware encoder accepts): 1920 x 1088 max
H264_MAX = (1920, 1088)

VIDEO_SIZES = [(640, 480), (1280, 720), (1332, 990), (1456, 1088), (1536, 864),
               (1920, 1080), (2028, 1080), (2028, 1520), (2304, 1296)]
VIDEO_FPS = [5, 10, 15, 24, 25, 30, 50, 60, 90, 120]

# quality key -> (label, picamera2 Quality name, approx Mbit/s at 1080p30 for size estimates)
VIDEO_QUALITY = {
    "very_low": ("Very low", "VERY_LOW", 3),
    "low": ("Low", "LOW", 6),
    "medium": ("Medium", "MEDIUM", 10),
    "high": ("High", "HIGH", 15),
    "very_high": ("Very high", "VERY_HIGH", 25),
}
QUALITY_ORDER = ["very_low", "low", "medium", "high", "very_high"]


def video_sizes_for(sensor_size, codec):
    """Video sizes this sensor/codec combination can record."""
    out = []
    sw, sh = sensor_size
    for w, h in VIDEO_SIZES:
        if w > sw or h > sh:
            continue
        if codec == "h264" and (w > H264_MAX[0] or h > H264_MAX[1]):
            continue
        out.append((w, h))
    return out or [(640, 480)]


def max_fps_for(size, modes):
    """Highest frame rate a sensor mode reaches at (or above) this output size."""
    best = 0.0
    for m in modes:
        mw, mh = m["size"]
        if mw >= size[0] * 0.99 and mh >= size[1] * 0.99:
            best = max(best, float(m.get("fps", 0)))
    if best <= 0 and modes:
        best = max(float(m.get("fps", 30)) for m in modes)
    return best or 30.0


def still_sizes_for(sensor_size):
    """Still resolution choices: full sensor, half, and common sizes that fit."""
    sw, sh = sensor_size
    opts = [("max", (sw, sh))]
    half = (sw // 2 // 2 * 2, sh // 2 // 2 * 2)
    if half[0] >= 640:
        opts.append(("half", half))
    for w, h in [(3840, 2160), (1920, 1080), (1280, 720), (640, 480)]:
        if w <= sw and h <= sh and (w, h) != half:
            opts.append((f"{w}x{h}", (w, h)))
    return opts


def parse_size(text, default=(1920, 1080)):
    m = re.match(r"^\s*(\d+)\s*[xX×]\s*(\d+)\s*$", str(text or ""))
    return (int(m.group(1)), int(m.group(2))) if m else default


def size_text(size):
    return f"{size[0]}x{size[1]}"


_SAFE = re.compile(r"[^A-Za-z0-9ก-๙._-]+")


def safe_part(text, fallback=""):
    t = _SAFE.sub("_", str(text or "").strip()).strip("_.")
    return t[:48] or fallback


def day_folder(base, day_subfolder=True, when=None):
    when = when or time.localtime()
    d = os.path.join(os.path.expanduser(base), time.strftime("%Y-%m-%d", when)) if day_subfolder \
        else os.path.expanduser(base)
    os.makedirs(d, exist_ok=True)
    return d


def next_counter(folder, prefix):
    """1 + the largest NNNN found at the end of files named PREFIX_..._NNNN.*"""
    pat = re.compile(r"^" + re.escape(prefix) + r"_.*_(\d{4,})\.[A-Za-z0-9]+$")
    best = 0
    try:
        for fn in os.listdir(folder):
            m = pat.match(fn)
            if m:
                best = max(best, int(m.group(1)))
    except OSError:
        pass
    return best + 1


def build_base(folder, prefix, sample="", counter=1, when=None):
    """Path without extension: FOLDER/PREFIX[_SAMPLE]_YYYYmmdd_HHMMSS_NNNN"""
    when = when or time.localtime()
    parts = [safe_part(prefix, "IMG")]
    s = safe_part(sample)
    if s:
        parts.append(s)
    parts.append(time.strftime("%Y%m%d_%H%M%S", when))
    parts.append(f"{counter:04d}")
    return os.path.join(folder, "_".join(parts))


def human_bytes(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024.0


def free_bytes(path):
    try:
        p = os.path.expanduser(path)
        while not os.path.exists(p) and p not in ("/", ""):
            p = os.path.dirname(p)
        st = os.statvfs(p or "/")
        return st.f_bavail * st.f_frsize
    except OSError:
        return -1


def estimate_video_mb_per_min(size, fps, quality_key, codec):
    mbps = VIDEO_QUALITY.get(quality_key, VIDEO_QUALITY["high"])[2]
    scale = (size[0] * size[1] * fps) / (1920 * 1080 * 30.0)
    if codec == "mjpeg":
        scale *= 4.0
    return mbps * scale * 60 / 8.0
