<p align="center"><img src="assets/picamvision_128.png" width="96" alt=""></p>

<h1 align="center">PiCamVision</h1>

<p align="center"><b>Easy camera studio for every Raspberry Pi camera</b><br>
Photo · video · time-lapse – fully automatic or fully manual – no command line.</p>

<p align="center">
<a href="https://github.com/myelosoft/PiCamVision/actions/workflows/tests.yml"><img alt="Host tests" src="https://github.com/myelosoft/PiCamVision/actions/workflows/tests.yml/badge.svg"></a>
<a href="CHANGELOG.md"><img alt="Release" src="https://img.shields.io/badge/release-v1.0.1-2EA8FF"></a>
<a href="LICENSE"><img alt="Licence" src="https://img.shields.io/badge/licence-MIT-blue"></a>
<a href="https://www.raspberrypi.com/documentation/accessories/camera.html"><img alt="Raspberry Pi" src="https://img.shields.io/badge/Raspberry%20Pi-5%20%C2%B7%204%20%C2%B7%203%20%C2%B7%20Zero%202%20W-C51A4A?logo=raspberrypi&logoColor=white"></a>
<a href="https://github.com/raspberrypi/picamera2"><img alt="Picamera2" src="https://img.shields.io/badge/Picamera2-libcamera-1a1a2e"></a>
<a href="https://myelosoft.github.io/PiCamVision/"><img alt="Website" src="https://img.shields.io/badge/website-myelosoft.github.io-0f1419"></a>
</p>

<p align="center">
<a href="https://myelosoft.github.io/PiCamVision/">Website</a> ·
<a href="docs/manual/MANUAL_EN.md">User manual</a> ·
<a href="README.th.md">ภาษาไทย</a> ·
<a href="CHANGELOG.md">Changelog</a> ·
<a href="https://github.com/myelosoft/PiCamVision/issues/new/choose">Feedback</a>
</p>

<p align="center"><img src="docs/assets/img/main_en.png" width="760" alt="PiCamVision main screen"></p>

PiCamVision is a free, open-source (MIT) desktop app for Raspberry Pi cameras. It is easier than
`rpicam-still` / `rpicam-vid` for beginners and precise enough for research: a lab can use it to collect
consistent images and datasets (it is the sister app of the CiliaScope protozoa counter).

## Highlights

- **Every libcamera camera:** Camera Module 1, 2 (IMX219/IMX355), 3 (standard/Wide/NoIR), HQ Camera,
  Global Shutter, AI Camera and third-party sensors. Controls and sensor modes are read from the camera.
- **Auto in one switch, or manual everything:** shutter (up to the sensor limit, ~11 min on the HQ Camera),
  gain/ISO, EV, metering, white balance, autofocus/lens position, contrast, saturation, sharpness, noise
  reduction, HDR (Pi 5), flip, digital zoom, alternative tuning files (HQ *scientific*, NoIR).
- **Lock current exposure and colour** – every frame of a dataset gets identical settings.
- **Even background (optional)** – removes dark or tinted edges in microscope photos; off by default.
- **Photos:** JPEG, PNG, TIFF, BMP, DNG (RAW), JPEG + DNG. **Video:** MP4/MKV (H.264), raw H.264,
  AVI/MKV (MJPEG), raw MJPEG. **Time-lapse** with an automatic MP4.
- **Dataset-ready files:** `PREFIX_SAMPLE_date_time_0001` names, a JSON sidecar with all settings and camera
  metadata next to every file, and `captures.csv` per folder.
- **Live view helpers:** histogram, focus meter, focus peaking, guide lines, info line.
- **Any screen:** 800×480 touch screens to 4K monitors, portrait layout, adjustable UI size.
- **Touch, mouse and keyboard:** shortcuts, wheel zoom, right-click menu, wheel-safe sliders.
- Presets, gallery, Thai / English, and a **demo camera** to try it without hardware.

## Install (Raspberry Pi OS Bookworm or newer)

```bash
git clone https://github.com/myelosoft/PiCamVision.git
cd PiCamVision
bash install.sh            # options: --dir PATH  --autostart  --yes  --no-apt
```

Then start **PiCamVision** from the menu, or:

```bash
~/PiCamVision/run.sh               # real camera
~/PiCamVision/run.sh --demo        # no camera needed (also on a normal Linux PC)
~/PiCamVision/run.sh --camera 1 --lang th --fullscreen
```

Pictures go to `~/PiCamVision_data/YYYY-MM-DD/`. Settings: `~/.config/picamvision.json`. Log:
`~/.picamvision.log`. Uninstall: `bash ~/PiCamVision/uninstall.sh` (pictures are kept).

Full instructions, every setting explained, troubleshooting: **[User manual](docs/manual/MANUAL_EN.md)**
(also on the [website](https://myelosoft.github.io/PiCamVision/manual/en/)).

## Keyboard

| Key | Action | Key | Action |
|---|---|---|---|
| Space / Enter | Photo / start-stop | A | Auto on/off |
| 1 · 2 · 3 | Photo · Video · Time-lapse | L | Lock exposure and colour |
| F | Focus now | + / − / 0 | Zoom |
| G / O | Gallery / folder | H | Hide/show settings |
| F11 / Esc | Full screen / back | F1 | Shortcut list |

## Test on your hardware and send feedback

```bash
python3 tools/pcv_hwtest.py --gui --ask     # --quick for 1-2 min, --full for the long version
```

The test checks live view, every control reaching the sensor, every photo and video format (frames,
size and frame rate measured with ffprobe), autofocus, long exposure, tunings, the app's own photo /
JSON / CSV / video / time-lapse flow and the app window, then writes `report.md` and a small
`picamvision_hwtest_<host>_<date>.tar.gz`. Open an issue with the **Hardware test report** template and
attach it. See [manual §21](docs/manual/MANUAL_EN.md#21-hardware-test-and-feedback).

## For developers

```
picamvision.py        entry point            pcv/backend_picam2.py  Picamera2 backend
pcv/main_window.py    Qt main window         pcv/backend_mock.py    demo camera
pcv/worker.py         camera thread          pcv/controls.py        settings -> libcamera controls
pcv/theme.py          scalable style sheet   pcv/i18n.py            English / Thai strings
tools/pcv_hwtest.py   hardware test          tools/build_site.py    manual -> website pages
tests/                demo UI test, screen sizes + keyboard/mouse, backend vs a strict fake picamera2
docs/                 website (GitHub Pages) and the manuals
```

Run the tests on any Linux PC (no camera needed):

```bash
pip install PyQt5 numpy pillow opencv-python-headless markdown
python3 tests/backend_fake_test.py                                   # 5 sensors x Pi 4 / Pi 5
xvfb-run -s "-screen 0 1024x600x24" python3 tests/ui_smoke.py /tmp/shots
xvfb-run -s "-screen 0 1920x1280x24" python3 tests/screens_test.py /tmp/screens
```

Do not install `opencv-python` (with Qt) next to PyQt5 on the Pi; use `python3-opencv` from apt.

## Credits and licence

Engineered by **Dr. Natthakorn Kasamsumran (NKR)**, Embedded Systems and IC Design (ESID) Research
Laboratory, Department of Electrical Engineering, Faculty of Engineering, Chulalongkorn University.

Built on [Picamera2](https://github.com/raspberrypi/picamera2) and libcamera by Raspberry Pi. Ideas from
RPiCamGUI (Gordon999), raspiCam (Lillifee) and RPi_Cam_Web_Interface (Silvan Melchior, Robert Tidey) –
all MIT; no code was copied.

[MIT License](LICENSE). Raspberry Pi is a trademark of Raspberry Pi Ltd. This project is not affiliated
with or endorsed by Raspberry Pi Ltd.
