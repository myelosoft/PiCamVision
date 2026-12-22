"""Small image helpers for the live view (histogram, focus meter, peaking)."""
import numpy as np

import os

try:
    import cv2
except Exception:  # the app still runs without OpenCV (slower helpers)
    cv2 = None

# pip's opencv-python points Qt at its own plugins, which breaks PyQt5; undo that
for _k in ("QT_QPA_PLATFORM_PLUGIN_PATH", "QT_PLUGIN_PATH"):
    if "cv2" in os.environ.get(_k, ""):
        os.environ.pop(_k, None)


def to_gray(rgb):
    if cv2 is not None:
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    return (rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114).astype(np.uint8)


def histogram(rgb, bins=64):
    """Per-channel + luma histograms (normalised 0..1) of a small RGB frame."""
    small = rgb[::4, ::4]
    out = {}
    if cv2 is not None:
        for i, ch in enumerate("rgb"):
            h = cv2.calcHist([np.ascontiguousarray(small[..., i])], [0], None, [bins], [0, 256]).reshape(-1)
            out[ch] = h
        out["y"] = cv2.calcHist([to_gray(np.ascontiguousarray(small))], [0], None, [bins], [0, 256]).reshape(-1)
    else:
        for i, ch in enumerate("rgb"):
            out[ch] = np.histogram(small[..., i], bins=bins, range=(0, 256))[0].astype(float)
        out["y"] = np.histogram(to_gray(small), bins=bins, range=(0, 256))[0].astype(float)
    peak = max(float(max(v.max() for v in out.values())), 1.0)
    clip = {"low": float(out["y"][0]) / max(1.0, out["y"].sum()),
            "high": float(out["y"][-1]) / max(1.0, out["y"].sum())}
    return {k: (v / peak).astype(np.float32) for k, v in out.items()}, clip


def focus_score(rgb, roi=0.5):
    """Variance of the Laplacian in the centre region (bigger = sharper)."""
    h, w = rgb.shape[:2]
    rw, rh = int(w * roi), int(h * roi)
    x0, y0 = (w - rw) // 2, (h - rh) // 2
    g = to_gray(np.ascontiguousarray(rgb[y0:y0 + rh, x0:x0 + rw]))
    if cv2 is not None:
        return float(cv2.Laplacian(g, cv2.CV_16S, ksize=3).var())
    g = g.astype(np.int16)
    lap = (-4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:])
    return float(lap.var())


def peaking_mask(rgb, strength=2.5):
    """Boolean mask of strong edges (focus peaking)."""
    g = to_gray(rgb)
    if cv2 is not None:
        lap = cv2.convertScaleAbs(cv2.Laplacian(g, cv2.CV_16S, ksize=3))
        m, s = cv2.meanStdDev(lap)
        thr = float(m[0][0] + strength * s[0][0])
        return lap > max(thr, 12)
    g = g.astype(np.int16)
    lap = np.zeros_like(g)
    lap[1:-1, 1:-1] = np.abs(-4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:])
    thr = lap.mean() + strength * lap.std()
    return lap > max(thr, 12)


def apply_peaking(rgb, colour=(255, 40, 60)):
    m = peaking_mask(rgb)
    out = rgb.copy()
    out[m] = colour
    return out


def yuv420_to_rgb(arr, width):
    """picamera2 YUV420 array (h*3/2, stride) -> RGB (h, width, 3)."""
    if cv2 is None:
        h = arr.shape[0] * 2 // 3
        y = arr[:h, :width]
        return np.repeat(y[..., None], 3, axis=2)
    # I420 (U before V). OpenCV's COLOR_YUV420p2RGB is YV12 and would swap red and blue.
    rgb = cv2.cvtColor(arr, cv2.COLOR_YUV2RGB_I420)
    return rgb[:, :width]


def resize(rgb, size):
    if cv2 is not None:
        return cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
    h, w = rgb.shape[:2]
    ys = (np.arange(size[1]) * h / size[1]).astype(int)
    xs = (np.arange(size[0]) * w / size[0]).astype(int)
    return rgb[ys][:, xs]
