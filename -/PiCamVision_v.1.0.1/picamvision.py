#!/usr/bin/env python3
"""PiCamVision – easy camera app for Raspberry Pi cameras.  Run:  python3 picamvision.py [--demo]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pcv.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
