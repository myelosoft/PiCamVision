# Changelog

## Unreleased (in the repository, not yet a release zip)
- Hardware test `tools/pcv_hwtest.py` (cameras, controls, every format, ffprobe, app worker, window, questions) → report + archive for feedback.
- Fix: ffmpeg (time-lapse video) no longer reads the terminal's keyboard input.
- Fix: long slider labels wrap on small screens (800×480) instead of pushing the value out; "EV compensation" label.
- Credits wording; README badges (Host tests, release, licence, Raspberry Pi, Picamera2, website).
- Docs: detailed user manual (English / Thai), website (GitHub Pages), separate English / Thai READMEs, CI tests, issue templates.

## 1.0.0 – 2026-12-18
First release.
- Picamera2 backend for every libcamera camera (Camera Module 1/2/3, HQ, Global Shutter, AI Camera,
  third-party sensors); controls and sensor modes read from the camera. Camera Module 2 with IMX355 named.
- Auto mode, manual exposure/gain/EV/metering, white balance, autofocus, image look, noise reduction,
  HDR (Pi 5), flip, digital zoom, alternative tuning files (scientific, NoIR); "Lock current exposure and colour".
- Photo: JPEG, PNG, TIFF, BMP, DNG, JPEG + DNG. Video: MP4/MKV H.264, raw H.264, AVI/MKV MJPEG, raw MJPEG,
  snapshot while recording, auto stop. Time-lapse with MP4 at the end.
- Dataset helpers: file names with sample label and counter, daily folders, JSON sidecar, captures.csv.
- Live view: grid, histogram, focus meter, focus peaking, info line. Presets, gallery, Thai/English.
- Any screen size (UI scale, portrait layout), touch plus mouse and keyboard (shortcuts, wheel zoom,
  right-click menu, wheel-safe sliders).
- Demo camera (no hardware). Installer / uninstaller, desktop menu entry, optional autostart.
- Tests: demo UI smoke test, screen sizes + keyboard/mouse, Picamera2 backend against a fake picamera2
  (5 sensors × Pi 4/Pi 5).
