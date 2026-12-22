"""What every camera backend offers to the app."""
from dataclasses import dataclass, field
from typing import Optional


class NoCameraError(RuntimeError):
    pass


class CameraBusyError(RuntimeError):
    pass


@dataclass
class Caps:
    model: str = "unknown"
    name: str = "Camera"
    sensor_size: tuple = (1920, 1080)
    controls: dict = field(default_factory=dict)      # name -> (min, max, default)
    modes: list = field(default_factory=list)         # dicts: size, fps, bit_depth, crop_full
    has_af: bool = False
    has_raw: bool = False
    still_formats: list = field(default_factory=list)
    video_formats: list = field(default_factory=list)
    is_mock: bool = False
    tunings: list = field(default_factory=list)       # [(file, label)] alternative tunings
    tuning: str = ""                                  # tuning file in use ("" = default)
    hdr_modes: list = field(default_factory=lambda: [0])
    crop_max: Optional[tuple] = None
    cameras: list = field(default_factory=list)       # dicts: num, model, name
    platform: str = "other"                          # pi5 | pi4 | other
    encoder: str = "software"                        # hardware | software
    notes: list = field(default_factory=list)

    @property
    def megapixels(self):
        return round(self.sensor_size[0] * self.sensor_size[1] / 1e6, 1)

    def summary(self):
        return f"{self.name} · {self.model} · {self.megapixels} MP"


class Backend:
    """Interface. All methods are called from the camera worker thread only."""
    caps: Caps
    mode: str = "photo"
    recording: bool = False
    flat = None                      # FlatField to apply to photos, or None

    def open(self, camera_num=0, tuning="") -> Caps:
        raise NotImplementedError

    def close(self):
        raise NotImplementedError

    def configure(self, mode, cfg):
        """Set up streams for 'photo' | 'video' | 'timelapse' and start the camera."""
        raise NotImplementedError

    def set_controls(self, controls):
        raise NotImplementedError

    def read(self):
        """Next live frame: (rgb uint8 HxWx3, metadata dict). Blocks up to one frame time."""
        raise NotImplementedError

    def capture_still(self, base, fmt, cfg, controls, size):
        """Full-quality still. Returns (list of files, metadata)."""
        raise NotImplementedError

    def snapshot(self, base, cfg):
        """JPEG from the running stream (used while recording). Returns (files, md, size)."""
        raise NotImplementedError

    def start_recording(self, path, cfg):
        raise NotImplementedError

    def stop_recording(self):
        raise NotImplementedError

    def autofocus(self):
        return False
