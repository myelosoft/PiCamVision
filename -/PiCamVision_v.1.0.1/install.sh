#!/usr/bin/env bash
# PiCamVision installer for Raspberry Pi OS (Bookworm / Trixie).
#   bash install.sh [--dir PATH] [--autostart] [--yes] [--no-apt]
# Upgrades in place (old copy kept as <dir>.prev). Never touches your settings
# (~/.config/picamvision.json) or your pictures (~/PiCamVision_data).
set -euo pipefail

APP="PiCamVision"
ID="picamvision"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HOME/$APP"
AUTOSTART=0
YES=0
APT=1

while [ $# -gt 0 ]; do
  case "$1" in
    --dir) DEST="$2"; shift 2 ;;
    --autostart) AUTOSTART=1; shift ;;
    --yes|-y) YES=1; shift ;;
    --no-apt) APT=0; shift ;;
    -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

VER="$(cat "$SRC/VERSION" 2>/dev/null || echo '?')"
echo "== $APP $VER installer"
echo "   install folder: $DEST"

ask() {
  [ "$YES" = 1 ] && return 0
  read -r -p "$1 [Y/n] " a
  [ -z "$a" ] || [[ "$a" =~ ^[Yy] ]]
}

if [ "$APT" = 1 ]; then
  PKGS="python3-picamera2 python3-pyqt5 python3-opencv python3-numpy python3-pil python3-av ffmpeg fonts-thai-tlwg"
  echo "== System packages: $PKGS"
  if ask "Install / update them with apt (needs sudo)?"; then
    sudo apt-get update
    sudo apt-get install -y $PKGS || {
      echo "!! Some packages failed. Trying the essential ones only."
      sudo apt-get install -y python3-picamera2 python3-pyqt5 python3-numpy python3-pil
    }
  fi
fi

# pip's opencv-python bundles its own Qt and breaks PyQt5 windows
CV2_DIR="$(python3 -c "import cv2, os; print(os.path.dirname(cv2.__file__))" 2>/dev/null || true)"
if [ -n "$CV2_DIR" ] && [[ "$CV2_DIR" != /usr/lib/python3/* ]]; then
  echo "!! Note: OpenCV from pip was found. If the window does not open, run:"
  echo "   pip uninstall opencv-python   (the app uses python3-opencv from apt)"
fi

if [ "$(cd "$SRC" && pwd)" != "$(mkdir -p "$DEST" && cd "$DEST" && pwd)" ]; then
  if [ -f "$DEST/picamvision.py" ]; then
    echo "== Upgrading: previous version kept in $DEST.prev"
    rm -rf "$DEST.prev"
    cp -a "$DEST" "$DEST.prev"
  fi
  mkdir -p "$DEST"
  cp -a "$SRC/picamvision.py" "$SRC/pcv" "$SRC/assets" "$SRC/VERSION" "$SRC/README.md" "$SRC/LICENSE" \
        "$SRC/CHANGELOG.md" "$SRC/install.sh" "$SRC/uninstall.sh" "$SRC/run.sh" "$DEST/"
  for extra in README.th.md tests tools docs; do
    [ -e "$SRC/$extra" ] && cp -a "$SRC/$extra" "$DEST/"
  done
fi
chmod +x "$DEST/picamvision.py" "$DEST/run.sh" "$DEST/install.sh" "$DEST/uninstall.sh"

APPS="$HOME/.local/share/applications"
mkdir -p "$APPS"
DESKTOP="$APPS/$ID.desktop"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=$APP
GenericName=Camera
Comment=Easy photo, video and time-lapse for Raspberry Pi cameras
Comment[th]=ถ่ายภาพ วิดีโอ และไทม์แลปส์ด้วยกล้อง Raspberry Pi แบบง่าย
Exec=$DEST/run.sh
Icon=$DEST/assets/picamvision.png
Terminal=false
Categories=Graphics;Photography;AudioVideo;Video;Education;Science;
Keywords=camera;picamera;rpicam;libcamera;photo;video;timelapse;microscope;
StartupWMClass=picamvision
EOF
chmod +x "$DESKTOP"
if [ -d "$HOME/Desktop" ] && ask "Add a shortcut to the desktop?"; then
  cp "$DESKTOP" "$HOME/Desktop/$ID.desktop"
  chmod +x "$HOME/Desktop/$ID.desktop"
  command -v gio >/dev/null && gio set "$HOME/Desktop/$ID.desktop" metadata::trusted true 2>/dev/null || true
fi

if [ "$AUTOSTART" = 1 ]; then
  mkdir -p "$HOME/.config/autostart"
  cp "$DESKTOP" "$HOME/.config/autostart/$ID.desktop"
  echo "== Starts automatically after login (remove ~/.config/autostart/$ID.desktop to stop)"
fi

echo "== Checking the camera"
if command -v rpicam-hello >/dev/null; then
  rpicam-hello --list-cameras 2>/dev/null | head -n 12 || true
else
  echo "   rpicam-hello not found (not a Raspberry Pi?). You can still try: $DEST/run.sh --demo"
fi

echo
echo "Done. Start $APP from the menu (Graphics / Sound & Video) or run:"
echo "   $DEST/run.sh            (real camera)"
echo "   $DEST/run.sh --demo     (no camera needed)"
