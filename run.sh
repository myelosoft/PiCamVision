#!/usr/bin/env bash
# Start PiCamVision (extra options are passed on, e.g. --demo, --lang th, --fullscreen)
cd "$(dirname "$(readlink -f "$0")")"
exec python3 picamvision.py "$@"
