"""Settings: defaults, load/save, presets."""
import copy
import json
import os
import time

from .brand import APP_ID

CFG_VERSION = 1
CONFIG_PATH = os.path.expanduser(f"~/.config/{APP_ID}.json")
DATA_DIR_DEFAULT = f"~/{'PiCamVision'}_data"

DEFAULTS = {
    "_cfgver": CFG_VERSION,
    "lang": "en",
    "camera_num": 0,
    "mode": "photo",                 # photo | video | timelapse
    # exposure
    "auto": True,                    # master switch: everything automatic
    "ae_auto": True,
    "shutter_us": 10000,
    "gain": 1.0,
    "ev": 0.0,
    "metering": 0,                   # 0 centre, 1 spot, 2 matrix
    "exposure_mode": 0,              # 0 normal, 1 short, 2 long
    # white balance
    "awb_auto": True,
    "awb_mode": 0,                   # 0 auto … 6 cloudy
    "red_gain": 2.0,
    "blue_gain": 1.6,
    # focus (AF cameras only)
    "af_mode": 2,                    # 0 manual, 1 auto (single), 2 continuous
    "lens_pos": 1.0,                 # dioptres (1/m)
    "af_range": 0,
    "af_on_capture": True,
    # image
    "brightness": 0.0,
    "contrast": 1.0,
    "saturation": 1.0,
    "sharpness": 1.0,
    "denoise": -1,                   # -1 default for the mode, 0 off, 1 fast, 2 high quality, 3 minimal
    "hdr": 0,
    "flat_field": False,             # even out the background (needs a reference picture)
    "hflip": False,
    "vflip": False,
    "zoom": 1.0,
    "tuning": "",                    # alternative tuning file, e.g. imx477_scientific.json
    # photo
    "photo_format": "jpg",
    "jpeg_quality": 93,
    "photo_size": "max",
    # video
    "video_format": "mp4_h264",
    "video_size": "1920x1080",
    "video_fps": 30,
    "video_quality": "high",
    "video_bitrate_mbps": 0,         # 0 = use quality
    "video_max_s": 0,                # 0 = until stopped
    # time-lapse
    "tl_interval_s": 10.0,
    "tl_count": 60,                  # 0 = until stopped
    "tl_format": "jpg",
    "tl_make_video": True,
    "tl_video_fps": 10,
    # saving
    "save_dir": DATA_DIR_DEFAULT,
    "day_subfolder": True,
    "prefix": "IMG",
    "video_prefix": "VID",
    "sample": "",
    "note": "",
    "sidecar": True,                 # JSON next to every file
    "csv_log": True,                 # captures.csv in the folder
    # overlays
    "grid": "off",                   # off | thirds | grid | cross
    "histogram": True,
    "focus_meter": False,
    "peaking": False,
    "hud": True,
    "ui_scale": "auto",              # auto | 0.85 | 1.0 | 1.15 | 1.3 | 1.5
    "presets": {},
}

# Keys that need the camera to be re-configured (not just new controls)
RECONFIG_KEYS = {"mode", "hflip", "vflip", "video_size", "video_fps", "video_format", "tuning",
                 "camera_num", "hdr"}
# Keys a preset stores (camera look, not paths or UI)
PRESET_KEYS = ["auto", "ae_auto", "shutter_us", "gain", "ev", "metering", "exposure_mode",
               "awb_auto", "awb_mode", "red_gain", "blue_gain", "af_mode", "lens_pos", "af_range",
               "brightness", "contrast", "saturation", "sharpness", "denoise", "hdr", "hflip",
               "vflip", "zoom", "tuning", "photo_format", "jpeg_quality", "photo_size",
               "video_format", "video_size", "video_fps", "video_quality", "video_bitrate_mbps",
               "tl_interval_s", "tl_count", "tl_format", "tl_make_video", "tl_video_fps"]


def load(path=CONFIG_PATH):
    cfg = copy.deepcopy(DEFAULTS)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for k, v in data.items():
                if k in DEFAULTS and (DEFAULTS[k] is None or isinstance(v, type(DEFAULTS[k]))
                                      or (isinstance(DEFAULTS[k], float) and isinstance(v, int))):
                    cfg[k] = v
    except FileNotFoundError:
        pass
    except Exception as e:  # broken file: keep a copy, start fresh
        try:
            os.replace(path, path + time.strftime(".broken-%Y%m%d%H%M%S"))
        except OSError:
            pass
        print(f"[config] could not read {path}: {e}; using defaults")
    cfg["_cfgver"] = CFG_VERSION
    return cfg


def save(cfg, path=CONFIG_PATH):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp, path)
        return True
    except OSError as e:
        print(f"[config] could not save {path}: {e}")
        return False


def make_preset(cfg):
    return {k: cfg[k] for k in PRESET_KEYS if k in cfg}


def apply_preset(cfg, preset):
    for k, v in preset.items():
        if k in PRESET_KEYS:
            cfg[k] = v
    return cfg


def reset(cfg):
    keep = {k: cfg.get(k) for k in ("lang", "save_dir", "presets", "camera_num", "ui_scale")}
    new = copy.deepcopy(DEFAULTS)
    new.update({k: v for k, v in keep.items() if v is not None})
    return new
