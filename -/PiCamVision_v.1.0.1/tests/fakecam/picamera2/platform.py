import os
from enum import Enum


class Platform(Enum):
    VC4 = 0
    PISP = 1


def get_platform():
    return Platform.VC4 if os.environ.get("FAKECAM_PLATFORM", "PISP") == "VC4" else Platform.PISP
