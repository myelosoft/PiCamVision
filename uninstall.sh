#!/usr/bin/env bash
# Remove PiCamVision. Your pictures (~/PiCamVision_data) and settings are kept
# unless you add --purge-settings. Pictures are never deleted by this script.
#   bash uninstall.sh [--dir PATH] [--purge-settings] [--yes]
set -euo pipefail
ID="picamvision"
DEST="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PURGE=0; YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --dir) DEST="$2"; shift 2 ;;
    --purge-settings) PURGE=1; shift ;;
    --yes|-y) YES=1; shift ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done
if [ "$YES" != 1 ]; then
  read -r -p "Remove PiCamVision from $DEST ? [y/N] " a
  [[ "$a" =~ ^[Yy] ]] || exit 0
fi
rm -f "$HOME/.local/share/applications/$ID.desktop" "$HOME/Desktop/$ID.desktop" "$HOME/.config/autostart/$ID.desktop"
if [ "$PURGE" = 1 ]; then rm -f "$HOME/.config/$ID.json" "$HOME/.$ID.log"; fi
if [ -f "$DEST/picamvision.py" ]; then rm -rf "$DEST" "$DEST.prev"; fi
echo "Removed. Your pictures in ~/PiCamVision_data were not touched."
