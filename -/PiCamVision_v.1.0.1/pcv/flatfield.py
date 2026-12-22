"""Optional background correction (flat-field).

The user points the camera at an empty, evenly lit area once; the brightness and colour differences
across that picture become a smooth gain map that is applied to the live view and to saved photos.
The centre of the picture keeps its brightness and colour. RAW (DNG) files and videos are untouched.
"""
import os
import re
import time

import numpy as np

try:
    import cv2
except Exception:
    cv2 = None

MAP_SIZE = (128, 96)            # w, h of the stored map (it is smooth, so small is enough)
GAIN_LIMITS = (0.4, 3.0)
available = cv2 is not None


class FlatFieldError(ValueError):
    """The message is a translation key."""


def path_for(model):
    return os.path.expanduser("~/.config/picamvision_flat_%s.npz" % re.sub(r"[^a-z0-9_]", "", (model or "x").lower()))


class FlatField:
    def __init__(self, gain, crop, flips, when):
        self.gain = np.asarray(gain, np.float32)        # h, w, 3 (RGB)
        self.crop = tuple(float(x) for x in crop)       # sensor area the map covers: x, y, w, h
        self.flips = tuple(bool(x) for x in flips)
        self.when = str(when)
        self._key = self._full = None

    # ------------------------------------------------------------ make / load / save
    @classmethod
    def from_frame(cls, mean_rgb, crop, flips):
        """mean_rgb: float average of several live frames of an empty background."""
        m = np.asarray(mean_rgb, np.float32)
        small = cv2.resize(m, MAP_SIZE, interpolation=cv2.INTER_AREA)
        if float(small.mean()) < 40:
            raise FlatFieldError("flat_dark")
        if float((small.max(axis=2) > 250).mean()) > 0.01:
            raise FlatFieldError("flat_bright")
        smooth = cv2.GaussianBlur(small, (0, 0), 5, borderType=cv2.BORDER_REFLECT_101)
        # something in the picture (cells, dust, a scale): it would be burnt into every photo
        detail = np.abs(small - smooth)[4:-4, 4:-4] / np.maximum(smooth[4:-4, 4:-4], 1)
        if float(np.percentile(detail, 98)) > 0.04:
            raise FlatFieldError("flat_not_empty")
        smooth = cv2.GaussianBlur(small, (0, 0), 2, borderType=cv2.BORDER_REPLICATE)     # follows the edges better
        h, w = smooth.shape[:2]
        centre = smooth[h * 2 // 5:h * 3 // 5, w * 2 // 5:w * 3 // 5].mean((0, 1))
        return cls(np.clip(centre / np.maximum(smooth, 1), *GAIN_LIMITS), crop, flips,
                   time.strftime("%Y-%m-%d %H:%M"))

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            np.savez(f, gain=self.gain, crop=self.crop, flips=self.flips, when=self.when)
        os.replace(path + ".tmp", path)

    @classmethod
    def load(cls, path):
        if not available:
            return None
        try:
            with np.load(path, allow_pickle=False) as d:
                return cls(d["gain"], d["crop"], d["flips"], str(d["when"]))
        except Exception:
            return None

    # ------------------------------------------------------------ apply
    def _map_for(self, crop, flips):
        """The part of the map that this picture shows (zoom, 16:9 ...), turned the same way."""
        g = self.gain
        fh, fv = bool(flips[0]) != self.flips[0], bool(flips[1]) != self.flips[1]
        if fh:
            g = g[:, ::-1]
        if fv:
            g = g[::-1]
        X, Y, W, H = self.crop
        x, y, w, h = (float(v) for v in (crop or self.crop))
        x0, x1, y0, y1 = (x - X) / W, (x - X + w) / W, (y - Y) / H, (y - Y + h) / H
        if flips[0]:
            x0, x1 = 1 - x1, 1 - x0
        if flips[1]:
            y0, y1 = 1 - y1, 1 - y0
        mh, mw = g.shape[:2]
        xs = np.linspace(x0, x1, mw, dtype=np.float32) * (mw - 1)
        ys = np.linspace(y0, y1, mh, dtype=np.float32) * (mh - 1)
        gx, gy = np.meshgrid(xs, ys)
        return cv2.remap(np.ascontiguousarray(g), gx, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def apply(self, rgb, crop=None, flips=(False, False)):
        """Corrected copy of a uint8 RGB picture of any size."""
        h, w = rgb.shape[:2]
        key = (h, w, tuple(crop) if crop else None, tuple(bool(f) for f in flips))
        if h * w <= 2_000_000:                          # live view: keep the full-size map
            if key != self._key:
                self._full = cv2.resize(self._map_for(crop, flips), (w, h), interpolation=cv2.INTER_LINEAR)
                self._key = key
            return cv2.multiply(np.ascontiguousarray(rgb), self._full, dtype=cv2.CV_8U)
        # photo: in strips, so a 12 MP picture does not need a 150 MB map
        m = self._map_for(crop, flips)
        wide = cv2.resize(m, (w, m.shape[0]), interpolation=cv2.INTER_LINEAR)
        out = np.empty((h, w, 3), np.uint8)
        pos = np.clip((np.arange(h, dtype=np.float32) + 0.5) * m.shape[0] / h - 0.5, 0, m.shape[0] - 1)
        lo = pos.astype(int)
        hi = np.minimum(lo + 1, m.shape[0] - 1)
        fr = (pos - lo)[:, None, None]
        for a in range(0, h, 128):
            s = slice(a, min(h, a + 128))
            strip = wide[lo[s]] * (1 - fr[s]) + wide[hi[s]] * fr[s]
            out[s] = cv2.multiply(np.ascontiguousarray(rgb[s]), strip, dtype=cv2.CV_8U)
        return out
