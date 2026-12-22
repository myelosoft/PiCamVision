"""Fake encoders with the real constructor signatures (0.3.39)."""
from enum import Enum

from ..platform import Platform, get_platform


class Quality(Enum):
    VERY_LOW = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    VERY_HIGH = 4


class Encoder:
    def __init__(self, framerate=30):
        self.framerate = framerate
        self.output = None


class _V4L2H264Encoder(Encoder):
    def __init__(self, bitrate=None, repeat=True, iperiod=None, framerate=None, enable_sps_framerate=False, qp=None,
                 profile=None):
        super().__init__()
        self.bitrate = bitrate


class _V4L2MJPEGEncoder(Encoder):
    def __init__(self, bitrate=None):
        super().__init__()
        self.bitrate = bitrate


class LibavH264Encoder(Encoder):
    def __init__(self, bitrate=None, repeat=True, iperiod=30, framerate=30, qp=None, profile=None):
        super().__init__(framerate)
        self.bitrate = bitrate


class LibavMjpegEncoder(Encoder):
    def __init__(self, bitrate=None, repeat=True, iperiod=30, framerate=30, qp=None):
        super().__init__(framerate)
        self.bitrate = bitrate


if get_platform() == Platform.VC4:
    H264Encoder = _V4L2H264Encoder
    MJPEGEncoder = _V4L2MJPEGEncoder
else:
    H264Encoder = LibavH264Encoder
    MJPEGEncoder = LibavMjpegEncoder
