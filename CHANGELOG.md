# Changelog

## Unreleased
- The app appears only under Graphics in the menu (was also under Education, Science and Sound & Video).

## 1.0.1 – 2026-12-22
Recommended for everyone: 1.0.0 cannot record video on a Raspberry Pi 5. Tested on a Pi 5 with the HQ Camera.
- New, optional: **Even background** (Image tab, off by default) removes dark or tinted edges in photos with the help
  of one picture of an empty background. Meant for microscopes; not needed for ordinary photos.
- Fix (found on a real Pi 5 + HQ Camera): video recording failed with "'float' object has no attribute 'numerator'"; the frame rate is now passed as a whole number.
- Fix (same test): red and blue were swapped in the live view in Video mode. Saved photos and videos were not affected.
- Fix (same test): the shutter was limited to 1/15 s, gain to 16x and video to 30 fps, because the limits were read before the camera had been configured.
- Fix (same test): colour tuning files (Scientific, NoIR) were not applied, and switching back to the default lost the camera until the app was restarted.
- Fix (same test): full-size photos are 4056x3040 on the HQ Camera (were 4032x3040); 640x480 photos show the whole picture (were cropped); video sizes are exact.
- Touch: settings and gallery scroll with a finger (with glide); starting a scroll on a list, slider or button no longer changes it. Live view in photo mode is limited to 30 fps to keep the interface responsive.
- Hardware test 1.1: one failed test no longer stops the rest, the report is always written; new check C15 compares live and saved colours.
- Fix: a recording that cannot start no longer leaves an open, empty file. Hardware test: new check V0 compares live colours in photo and video mode.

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
- Hardware test `tools/pcv_hwtest.py` (cameras, controls, every format, ffprobe, app worker, window, questions) → report + archive for feedback.
- Fix: ffmpeg (time-lapse video) no longer reads the terminal's keyboard input.
- Fix: long slider labels wrap on small screens (800×480) instead of pushing the value out; "EV compensation" label.
- Credits wording; README badges (Host tests, release, licence, Raspberry Pi, Picamera2, website).
- Docs: detailed user manual (English / Thai), website (GitHub Pages), separate English / Thai READMEs, CI tests, issue templates.
