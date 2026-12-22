"""Fake libcamera (only what PiCamVision touches)."""


class Transform:
    def __init__(self, hflip=0, vflip=0, transpose=0, rotation=0):
        assert hflip in (0, 1) and vflip in (0, 1)
        self.hflip, self.vflip = hflip, vflip

    def __repr__(self):
        return f"<Transform hflip={self.hflip} vflip={self.vflip}>"
