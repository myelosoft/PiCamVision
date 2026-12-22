"""Friendly names and notes for the sensors libcamera reports.

The app never depends on this table to work: every control and mode is read
from the camera itself. The table only gives beginners a readable name.
"""
import os

# model (as reported by libcamera, without _wide/_noir suffix) -> (name, megapixels, notes)
SENSORS = {
    "ov5647": ("Camera Module 1", 5.0, ""),
    "imx219": ("Camera Module 2", 8.0, ""),
    "imx355": ("Camera Module 2 (IMX355)", 8.0, "Camera Module 2 sensor from Nov 2026"),
    "imx708": ("Camera Module 3", 11.9, "autofocus"),
    "imx477": ("HQ Camera", 12.3, "C/CS-mount lens; microscope adapters"),
    "imx296": ("Global Shutter Camera", 1.6, "global shutter"),
    "imx500": ("AI Camera", 12.3, "on-sensor AI"),
    "imx519": ("Arducam 16MP AF", 16.0, "autofocus"),
    "arducam_64mp": ("Arducam 64MP Hawkeye", 64.0, "autofocus"),
    "ov64a40": ("Arducam 64MP Owlsight", 64.0, "autofocus"),
    "ov9281": ("OV9281 Global Shutter (mono)", 1.0, "monochrome"),
    "imx290": ("IMX290 Starvis", 2.1, "low light"),
    "imx462": ("IMX462 Starvis", 2.1, "low light"),
    "imx327": ("IMX327 Starvis", 2.1, "low light"),
    "imx585": ("IMX585 Starvis 2", 8.3, "low light"),
    "imx283": ("IMX283 1-inch", 20.2, ""),
    "imx415": ("IMX415", 8.3, ""),
    "imx378": ("IMX378", 12.3, ""),
    "vd55g1": ("ST VD55G1 global shutter", 0.6, "global shutter"),
    "vd55g4": ("ST VD55G4 global shutter", 0.6, "global shutter"),
    "vd56g3": ("ST VD56G3 global shutter", 1.5, "global shutter"),
    "vd65g4": ("ST VD65G4 global shutter", 0.6, "global shutter"),
    "vd66gy": ("ST VD66GY global shutter", 1.5, "global shutter"),
    "mock": ("Demo camera (no hardware)", 2.0, "simulated"),
}


def split_model(model):
    """'imx708_wide_noir' -> ('imx708', ['wide', 'noir'])."""
    m = (model or "").lower()
    extras = []
    for suffix in ("_noir", "_wide"):
        while m.endswith(suffix):
            extras.insert(0, suffix[1:])
            m = m[: -len(suffix)]
    return m, extras


def friendly_name(model):
    base, extras = split_model(model)
    name = SENSORS.get(base, (base.upper() or "Camera", 0, ""))[0]
    if "wide" in extras:
        name += " Wide"
    if "noir" in extras:
        name += " NoIR"
    return name


def megapixels(model, sensor_size=None):
    if sensor_size:
        return round(sensor_size[0] * sensor_size[1] / 1e6, 1)
    return SENSORS.get(split_model(model)[0], ("", 0.0, ""))[1]


TUNING_DIRS = ["/usr/share/libcamera/ipa/rpi/pisp", "/usr/share/libcamera/ipa/rpi/vc4",
               "/usr/local/share/libcamera/ipa/rpi/pisp", "/usr/local/share/libcamera/ipa/rpi/vc4"]
TUNING_LABELS = {"scientific": "Scientific (accurate colour)", "noir": "NoIR (camera without IR filter)",
                 "wide": "Wide lens", "wide_noir": "Wide lens, NoIR", "mono": "Monochrome"}


def tuning_files(model, platform=None):
    """Alternative tuning files installed for this sensor, e.g. imx477_scientific.json,
    imx219_noir.json. The default tuning for the exact model is not listed (libcamera
    loads it by itself). Returns [(file name, label)]."""
    base, extras = split_model(model)
    exact = (model or "").lower() + ".json"
    sub = {"pi5": "pisp", "pi4": "vc4"}.get(platform)
    dirs = [d for d in TUNING_DIRS if not sub or d.endswith(sub)] or TUNING_DIRS
    found = {}
    for d in dirs:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for fn in names:
            if not fn.endswith(".json") or not fn.startswith(base + "_") or fn == exact:
                continue
            suffix = fn[len(base) + 1:-5]
            found.setdefault(fn, TUNING_LABELS.get(suffix, suffix.replace("_", " ").capitalize()))
    return sorted(found.items())


def tuning_path(file_name, platform=None):
    """Full path of an installed tuning file, or None."""
    sub = {"pi5": "pisp", "pi4": "vc4"}.get(platform)
    for d in [d for d in TUNING_DIRS if not sub or d.endswith(sub)] or TUNING_DIRS:
        p = os.path.join(d, os.path.basename(file_name or ""))
        if file_name and os.path.isfile(p):
            return p
    return None
