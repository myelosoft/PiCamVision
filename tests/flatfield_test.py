#!/usr/bin/env python3
"""Background correction on synthetic pictures: sizes, 16:9, zoom, flips, refusals."""
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pcv.flatfield import FlatField, FlatFieldError  # noqa: E402

SX, SY, SW, SH = 8, 16, 4056, 3040
bad = 0


def scene(w, h, crop=(SX, SY, SW, SH), flips=(0, 0)):
    """Off-centre pink vignette, as a camera would show this part of the sensor."""
    x = (crop[0] - SX + (np.arange(w) + .5) / w * crop[2]) / SW
    y = (crop[1] - SY + (np.arange(h) + .5) / h * crop[3]) / SH
    r2 = ((x[None] - .45) ** 2 + (y[:, None] - .55) ** 2)
    a = np.stack([200 * (1 + .1 * r2), 200 * (1 - .45 * r2), 200 * (1 - .15 * r2)], 2)
    a = a[:, ::-1] if flips[0] else a
    a = a[::-1] if flips[1] else a
    return np.clip(a + .5, 0, 255).astype(np.uint8)


def check(ok, what):
    global bad
    bad += not ok
    print(("OK   " if ok else "FAIL ") + what)


def spread(a):
    a = a[::7, ::7].reshape(-1, 3).astype(float)
    return (np.percentile(a, 99, 0) - np.percentile(a, 1, 0)).max()


ff = FlatField.from_frame(scene(960, 718).astype(np.float32), (SX, SY, SW, SH), (0, 0))
p = os.path.join(tempfile.mkdtemp(), "f.npz")
ff.save(p)
ff = FlatField.load(p)
CROPS = {"full": (SX, SY, SW, SH), "16:9": (8, 395, 4056, 2282), "zoom 3x": (1360, 1029, 1352, 1013)}
for (w, h) in ((960, 718), (4056, 3040)):
    for name, c in CROPS.items():
        for fl in ((0, 0), (1, 0), (0, 1), (1, 1)):
            s = scene(w, h, c, fl)
            o = ff.apply(s, c, fl)
            ok = o.shape == s.shape and spread(o) <= 4 and np.abs(o.mean((0, 1)) - 200).max() < 5
            if not ok or fl == (0, 0):
                check(ok, f"{w}x{h} {name} flips {fl}: spread {spread(s):.0f} -> {spread(o):.0f}")
f2 = FlatField.from_frame(scene(960, 718, flips=(1, 1)).astype(np.float32), (SX, SY, SW, SH), (1, 1))
check(spread(f2.apply(scene(960, 718), CROPS["full"], (0, 0))) <= 4, "reference taken flipped, picture not flipped")
for what, img in (("flat_dark", scene(960, 718) // 8), ("flat_bright", np.full((718, 960, 3), 255, np.uint8)),
                  ("flat_not_empty", None)):
    if img is None:
        img = scene(960, 718)
        for x in range(200, 760, 16):
            img[260:420, x:x + 5] = 60
    try:
        FlatField.from_frame(img.astype(np.float32), CROPS["full"], (0, 0))
        got = "accepted"
    except FlatFieldError as e:
        got = str(e)
    check(got == what, f"refuses: {what} (got {got})")
print("RESULT:", "PASS" if not bad else "FAIL")
sys.exit(bad)
