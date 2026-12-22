# PiCamVision User Manual

**Version 1.0.1 · English** · [ภาษาไทย](MANUAL_TH.md)

PiCamVision is a free camera app for Raspberry Pi cameras. It takes photos, records video and makes
time-lapses with one tap, fully automatic or fully manual, without typing any command. It works with
every camera the Raspberry Pi camera system (libcamera) can see, from Camera Module 1 to the HQ Camera.

---

## Contents

1. [What you need](#1-what-you-need)
2. [Connect the camera](#2-connect-the-camera)
3. [Install](#3-install)
4. [Start the app](#4-start-the-app)
5. [The screen](#5-the-screen)
6. [Taking photos in Auto](#6-taking-photos-in-auto)
7. [Manual exposure](#7-manual-exposure)
8. [White balance (colour)](#8-white-balance-colour)
9. [Focus](#9-focus)
10. [Picture look, zoom, flip, HDR and tuning](#10-picture-look-zoom-flip-hdr-and-tuning)
11. [Photo files](#11-photo-files)
12. [Video](#12-video)
13. [Time-lapse](#13-time-lapse)
14. [Where files go: names, JSON and CSV](#14-where-files-go-names-json-and-csv)
15. [Making a dataset (microscope example)](#15-making-a-dataset-microscope-example)
16. [Live view helpers](#16-live-view-helpers)
17. [Presets](#17-presets)
18. [Gallery](#18-gallery)
19. [Screens, touch, mouse and keyboard](#19-screens-touch-mouse-and-keyboard)
20. [Command line and settings file](#20-command-line-and-settings-file)
21. [Hardware test and feedback](#21-hardware-test-and-feedback)
22. [Troubleshooting](#22-troubleshooting)
23. [Update and uninstall](#23-update-and-uninstall)
24. [Glossary](#24-glossary)
25. [Credits and licence](#25-credits-and-licence)

---

## 1. What you need

| Item | Notes |
|---|---|
| Raspberry Pi | Pi 5 or Pi 4 recommended. Pi 3 and Zero 2 W work with smaller sizes. |
| Camera | Any Raspberry Pi camera or a third-party camera with a libcamera driver (table below). |
| Cable | Pi 5, Zero and Compute Module IO boards use the 22-pin mini connector (Standard–Mini cable); Pi 4 and older use the 15-pin connector. |
| Operating system | Raspberry Pi OS Bookworm or newer, with the desktop. |
| Screen | Anything: 800×480 or 1024×600 touch screen, a monitor with mouse and keyboard, or both. |
| Storage | A few GB free. Videos and RAW files are large. |

**Supported cameras**

| Camera | Sensor | Photo | Video modes | Focus |
|---|---|---|---|---|
| Camera Module 1 (legacy) | OV5647 | 5 MP | up to 1080p | fixed |
| Camera Module 2 / NoIR | IMX219 (IMX355 from Nov 2026) | 8 MP | 1080p47, 1640×1232p41, 640×480 | adjustable |
| Camera Module 3 / Wide / NoIR | IMX708 | 12 MP | 2304×1296p56, 1536×864p120 | **autofocus** |
| HQ Camera | IMX477 | 12.3 MP | 2028×1080p50, 2028×1520p40, 1332×990p120 | lens (C/CS, M12) |
| Global Shutter Camera | IMX296 | 1.6 MP | 1456×1088p60 | lens (C/CS) |
| AI Camera | IMX500 | 12.3 MP | 2028×1520p30 | adjustable |
| Third-party | IMX290, IMX327, IMX378, IMX519, Arducam 64MP, OV9281, ST VD55G1/VD56G3 … | – | – | – |

The app reads the controls and sensor modes from the camera itself, so it shows only the settings your
camera really has (for example, focus controls appear only on autofocus cameras).

## 2. Connect the camera

1. Shut down the Pi and unplug the power.
2. Lift the connector latch, insert the ribbon cable with the contacts facing the contacts of the
   connector, and press the latch down. On the camera board do the same.
3. **Raspberry Pi 5** has two camera connectors (CAM/DISP 0 and 1); either works. The app can switch
   between two cameras (*Tools → Camera*).
4. Power on. Official cameras are detected automatically.
5. Check in a terminal (once): `rpicam-hello --list-cameras` – your camera must be listed.

**Third-party cameras** need a line in `/boot/firmware/config.txt`, for example `dtoverlay=imx290,clock-frequency=37125000`,
plus `camera_auto_detect=0`. On boards with two connectors add `,cam0` for connector 0. Follow the
camera maker's instructions, then check with `rpicam-hello --list-cameras`.

## 3. Install

Download `PiCamVision_v.1.0.1.zip` (or clone the GitHub repository), then in a terminal:

```bash
unzip PiCamVision_v.1.0.1.zip
cd PiCamVision_v.1.0.1
bash install.sh
```

The installer:

- installs the system packages `python3-picamera2 python3-pyqt5 python3-opencv python3-numpy python3-pil python3-av ffmpeg fonts-thai-tlwg` (asks for your password once),
- copies the app to `~/PiCamVision`,
- adds **PiCamVision** to the menu (Graphics / Sound & Video) and, if you agree, to the desktop,
- lists the cameras it finds.

Options: `--dir PATH` (install somewhere else), `--autostart` (start after login, good for a kiosk or
lab station), `--yes` (no questions), `--no-apt` (skip system packages).

Upgrading: run the new `install.sh` again. The old copy is kept in `~/PiCamVision.prev`; your settings
and pictures are never touched.

> **Try it without a camera.** On any Linux PC with Python 3, PyQt5, NumPy, Pillow and OpenCV:
> `python3 picamvision.py --demo` shows a simulated microscope picture with every control working.

## 4. Start the app

- From the menu: **PiCamVision**.
- From a terminal: `~/PiCamVision/run.sh` (add `--demo`, `--lang th`, `--fullscreen`, `--camera 1`).

If the camera is not found or is busy, a message explains what to check and offers **Try again** or
**Use demo camera**. Only one program can use a camera at a time: close CiliaScope, `rpicam-hello` or any
other camera program first.

## 5. The screen

![Screen tour](../assets/img/tour_en.png)

| # | Part | What it does |
|---|---|---|
| 1 | Camera | The camera in use (name · sensor · megapixels). Hidden on narrow screens. |
| 2 | State | **LIVE**, **● REC** (recording), **⏱ Time-lapse**, **DEMO** (simulated camera). |
| 3 | ⚙ | Show or hide the settings panel (key **H**). |
| 4 | Language | Switch between English and Thai. |
| 5 | ☰ Menu | Gallery, open folder, full screen, picture only, reconnect camera, demo camera, reset, keyboard help, about, quit. |
| 6 | Live view | The camera picture. Double-click/double-tap for picture only; mouse wheel zooms; right-click opens a quick menu. |
| 7 | Histogram | Brightness distribution; a "too bright" warning appears when highlights clip. |
| 8 | Info line | Shutter, ISO, colour temperature, lens position (AF cameras), frame rate, zoom. |
| 9 | Modes | **Photo**, **Video**, **Time-lapse** (keys **1 2 3**). |
| 10 | Last capture | Thumbnail of the last file; tap to open the gallery (key **G**). |
| 11 | Shutter | Take a photo; start/stop recording; start/stop a time-lapse (**Space** or **Enter**). |
| 12 | Side button | Photo: **Focus** (AF cameras) or **Folder** · Video: **Snap** (photo while recording) · Time-lapse: **Folder**. |
| 13 | Summary | What the shutter will save: format, size, frame rate, estimated MB per minute, time-lapse length. |
| 14 | Tabs | **Camera** (exposure, colour, focus), **Image** (look, zoom, flip, tuning), **Save** (formats, names, folder), **Tools** (helpers, presets, screen size, camera info, about). |
| 15 | Settings | Scroll with a finger, the wheel or the scroll bar. |

## 6. Taking photos in Auto

1. Choose **Photo**.
2. Make sure **Auto (recommended)** is on (*Camera* tab). The camera chooses the exposure, the colour
   balance and, on autofocus cameras, the focus.
3. Press the shutter (or **Space**). The picture flashes and the thumbnail updates; a message shows the
   file name.

Photos are taken at full sensor resolution by default (for example 4056×3040 on the HQ Camera), even
though the live view is smaller. Taking a full-resolution photo pauses the live view for a moment while
the camera switches mode; this is normal.

## 7. Manual exposure

Turn **Auto** off, then turn **Auto exposure** off. The sliders start at the values Auto was using, so
the picture does not jump.

| Control | What it does | Tips |
|---|---|---|
| **Shutter speed** | How long the sensor collects light (1/10000 s … the sensor maximum). | Fast (1/500 s) freezes motion; slow lets in more light. Maximum depends on the camera: about 1 s (Camera Module 1), 11 s (Camera Module 2), 112 s (Camera Module 3), over 10 minutes (HQ Camera). |
| **Gain (ISO)** | Electronic amplification. 1.0× ≈ ISO 100. | Higher gain = brighter but more noise. Prefer a longer shutter if the subject is still. |
| **EV compensation** | Only with Auto exposure: makes Auto aim brighter (+) or darker (−). | +1 EV = twice as bright. |
| **Metering** | Where Auto measures: centre-weighted, spot (small centre area), matrix (whole picture). | Spot is good for a small bright subject on a dark background. |
| **Exposure mode** | Normal, Short (prefers fast shutter for movement), Long (prefers long shutter in low light). | – |

**Live view and long exposures.** The live picture never waits more than 1 second per frame, so with a
shutter longer than 1 s the preview is shown with 1 s while the photo uses your full value. A message
"Capturing… (8 s)" is shown during long captures.

**Video limit.** In video the shutter cannot be longer than one frame (1/30 s at 30 fps); longer values
are limited automatically and a hint says so.

### Lock current exposure and colour

**Lock current exposure and colour** (*Camera* tab, key **L**) copies what Auto is using now – shutter,
gain, colour gains and lens position – into the manual settings and turns Auto off. Every following photo
then has exactly the same exposure, colour and focus. Use it for datasets, comparisons and time-lapses
where the light must not "pump".

## 8. White balance (colour)

White balance makes white things look white under different light.

- **Auto white balance** with a **Light source** preset: Auto, Incandescent, Tungsten/halogen,
  Fluorescent, Indoor, Daylight, Cloudy.
- Turn **Auto white balance** off to set **Red gain** and **Blue gain** yourself (typical values 1.2–3.0).
  The sliders start at the values Auto was using.

Tip for microscopes: point at an empty, evenly lit area, let Auto settle, then press **Lock**.

## 9. Focus

**Autofocus cameras (Camera Module 3, Arducam 16/64 MP):** the *Focus* section appears in the *Camera* tab.

| Setting | Meaning |
|---|---|
| Focus mode | **Continuous** (keeps focusing), **Auto (once)** (focuses when you press Focus or before each photo), **Manual** (you set the lens). |
| Lens position | In dioptres (1/metres): 0 = infinity, 1 = 1 m, 2 = 50 cm, 10 = 10 cm. Camera Module 3 Wide focuses down to about 5 cm. |
| Focus range | Normal, Macro (close), Full. |
| Focus before each photo | In Auto (once), runs a focus cycle before every photo. |
| Focus now | Runs one focus cycle (also the **Focus** side button and key **F**). |

**Cameras with a lens you turn by hand (HQ, Global Shutter, Camera Module 2):** use the **focus meter** and
**focus peaking** (*Tools* tab) while you turn the lens: the meter shows a bar that is fullest at the
sharpest point; peaking paints sharp edges red. Both are shown on the screen only, never in saved files.

## 10. Picture look, zoom, flip, HDR and tuning

*Image* tab:

- **Brightness, Contrast, Colour saturation, Sharpness.** Saturation 0 gives black-and-white.
  **Reset picture look** returns to neutral.
- **Noise reduction:** Default (the camera chooses per mode), Off, Fast, High quality, Minimal.
- **HDR** (Raspberry Pi 5 only, when offered): Off, Single exposure, Multi-exposure, Night.
- **Mirror left–right / Flip upside down:** for cameras mounted sideways or upside down (the camera restarts).
- **Digital zoom (1–8×):** crops the centre of the sensor; saved photos and videos are cropped the same way.
  Also the mouse wheel on the picture, or **+ / − / 0**.
- **Colour tuning:** alternative tuning files installed for your sensor, for example
  `imx477_scientific.json` (HQ Camera, more accurate and less "pretty" colours – good for microscopy) or
  `imx219_noir.json` (Camera Module 2 NoIR). The camera restarts with the new tuning.

### Even background (optional)

Off by default; ordinary photos do not need it. On a microscope the edges of the picture are often darker or
tinted (for example pink). To correct that in photos and time-lapse:

1. Choose **Photo**, focus, and let Auto settle (or press **Lock**).
2. Move to an empty, evenly lit area: no cells, dust or scale.
3. *Image → Even background → Take background picture…*, then **OK**. The correction switches on.

The centre of the picture keeps its brightness and colour. The app refuses a background picture that is too dark,
too bright or not empty. Take a new one after changing the objective or the light; one is kept per camera type.
Switch it off at any time with **Correct uneven light and colour**. Videos, snapshots during video and RAW (DNG)
files are not corrected. The JSON file of each corrected photo contains `"flat_field": {"applied": true, …}`.
The correction is meant for even-looking pictures, not for measuring light intensity.

## 11. Photo files

*Save → Photos*:

| Format | Use |
|---|---|
| **JPEG** (.jpg) | Small files; quality 50–100 (default 93). Everyday photos. |
| **PNG** (.png) | Lossless, larger. Good for datasets and measurements. |
| **TIFF** (.tif) | Lossless, opens in image-analysis software (ImageJ/Fiji). |
| **BMP** (.bmp) | Uncompressed, for old software. |
| **DNG** (.dng) | RAW sensor data for editing (darktable, RawTherapee, Lightroom). |
| **JPEG + DNG** | Both at once. |

**Resolution:** Full sensor, Half (faster, smaller) or common sizes (3840×2160, 1920×1080, 1280×720, 640×480)
that fit the sensor.

## 12. Video

Choose **Video**, then press the shutter to start and again to stop (**Space**). The **Snap** button saves a
JPEG photo from the video stream while recording.

| Format | Codec | Notes |
|---|---|---|
| **MP4** (.mp4) | H.264 | Plays everywhere. Recommended. |
| **MKV** (.mkv) | H.264 | Robust if power is lost while recording. |
| **Raw H.264** (.h264) | H.264 | Stream without a container; some players play it at the wrong speed. |
| **AVI** (.avi) | MJPEG | Every frame is a JPEG: easy frame-by-frame analysis, large files. |
| **MKV** (.mkv) | MJPEG | Same as AVI in a robust container. |
| **Raw MJPEG** (.mjpeg) | MJPEG | Stream without a container. |

- **Resolution:** H.264 up to 1920×1080. MJPEG can record larger sizes (for example 2028×1520 on the HQ Camera).
- **Frame rate:** only rates the sensor can deliver at that size are offered (for example 120 fps at 1332×990 on the HQ Camera, 1536×864 on Camera Module 3).
- **Quality / bit rate:** quality from Very low to Very high, or a fixed bit rate (2–40 Mbit/s) that overrides the quality. The summary line estimates MB per minute.
- **Stop recording after:** 10 s … 1 h, or no limit.
- **Raspberry Pi 5** has no hardware H.264 encoder; the app encodes in software, which is smooth up to
  1080p30. Use MJPEG for higher resolutions or frame rates. Pi 4 uses its hardware encoder.
- Recording stops (with a message) if free space falls below 300 MB.

## 13. Time-lapse

Choose **Time-lapse** and set in *Save → Time-lapse*:

- **Interval between photos:** 1 s … 1 h.
- **Number of photos:** 5 … 10 000, or *until stopped*.
- **File type:** any photo format.
- **Make a video when finished:** joins the photos into an MP4 at 5–30 fps.

Press the shutter to start; the screen shows the count and the time to the next photo. Press again to stop
early. Photos go into a folder `timelapse_YYYYmmdd_HHMMSS` inside the day folder.
Tip: press **Lock** first so the brightness does not change between photos.

## 14. Where files go: names, JSON and CSV

- **Folder:** `~/PiCamVision_data/YYYY-MM-DD/` (a new folder every day; can be turned off). Change it with
  *Save → Change folder…*; **Open folder** opens it in the file manager.
- **Names:** `PREFIX_SAMPLE_YYYYmmdd_HHMMSS_0001.ext`. *Photo name starts with* (default IMG),
  *Video name starts with* (default VID), *Sample / label* (optional, for example `paramecium_A1`). The
  counter continues from the highest number in the folder, so names never repeat. Time-lapse photos start with TL.
- **JSON sidecar** (`same_name.json`, on by default): app version, time, camera model and sensor, size,
  sample and note, all settings, the controls sent to the camera and the camera's metadata for that frame:

```json
{
  "app": "PiCamVision", "version": "1.0.1", "kind": "photo",
  "files": ["IMG_paramecium_A1_20261218_101530_0007.png"],
  "camera": {"model": "imx477", "name": "HQ Camera", "sensor_size": [4056, 3040], "tuning": "imx477_scientific.json"},
  "sample": "paramecium_A1", "note": "10x objective, 25 °C",
  "metadata": {"ExposureTime": 9992, "AnalogueGain": 1.0, "ColourGains": [2.1, 1.7],
               "ColourTemperature": 5100, "Lux": 310.2, "SensorTemperature": 41.0}
}
```

- **captures.csv** (one per folder, on by default): one row per capture with time, file, kind, format, size,
  camera, sample, note, exposure, gain, colour gains, colour temperature, lens position and Auto on/off.
  Open it in a spreadsheet.

## 15. Making a dataset (microscope example)

A typical session with an HQ Camera on a microscope (also useful for CiliaScope training data):

1. Close CiliaScope (one program per camera), start PiCamVision.
2. *Image → Colour tuning → Scientific* (if installed).
3. Focus with the microscope, using **focus meter** / **focus peaking** to help.
4. Let Auto settle on a typical field, then press **Lock current exposure and colour**.
5. *Save → Photos*: **PNG** or **TIFF**, Full resolution.
6. Fill **Sample / label** (for example `paramecium_A1`) and **Note** (objective, temperature, culture).
7. Take photos (Space); for motion, record **AVI (MJPEG)** or **MP4** clips, or use **Time-lapse**.
8. Save these settings as a **preset** (for example *10× objective*) for next time.

Every file then has identical exposure and colour, and its JSON records exactly how it was taken.

## 16. Live view helpers

*Tools → Live view helpers* (screen only, never saved):

- **Guide lines:** rule of thirds, fine grid, centre cross.
- **Histogram:** red, green, blue and brightness; warns when highlights clip.
- **Focus meter:** sharpness of the centre of the picture, with the best value seen so far.
- **Focus peaking:** sharp edges painted red.
- **Info line:** shutter, ISO, colour temperature, focus, fps, zoom.

The right-click menu on the picture toggles these quickly.

## 17. Presets

*Tools → Presets* stores all camera, picture and file-type settings under a name:
**Save…** (type a name), **Load**, **Delete**. Folder, language and screen size are not part of a preset.

## 18. Gallery

Tap the thumbnail (or **G**, or *☰ → Gallery*) to see the files of the current folder, newest first,
including time-lapse videos. Select a file for a large preview; **Open** opens it in the system viewer or
video player; **Delete** removes it (and its JSON); **Open folder** opens the file manager.

![Gallery](../assets/img/gallery_en.png)

## 19. Screens, touch, mouse and keyboard

**Any screen size.** The window adapts from 800×480 touch screens to 4K monitors.
*Tools → Screen → Text and button size*: **Auto** (chosen from your screen size) or 85 %, 100 %, 115 %, 130 %, 150 %.
On a tall (portrait) screen the settings move below the picture. ⚙ (or **H**) hides the settings;
double-click the picture to see the picture only; **F11** for full screen; **Esc** brings everything back.

| 800×480 touch screen | Portrait screen |
|---|---|
| ![800x480](../assets/img/screen_800x480.png) | ![portrait](../assets/img/screen_portrait.png) |

**Touch:** tap buttons, drag sliders, scroll lists with a finger, double-tap the picture.

**Mouse:** hover a button for a tip; the wheel over the picture zooms; right-click the picture for the quick
menu. The wheel moves a slider or list only after you click it, so scrolling the settings never changes a
value by accident. Clicked sliders also move with the arrow keys.

**Keyboard shortcuts** (also *☰ → Keyboard and mouse*, or **F1**):

| Key | Action |
|---|---|
| Space / Enter | Take photo / start-stop recording or time-lapse |
| 1 · 2 · 3 | Photo · Video · Time-lapse |
| F | Focus now (autofocus cameras) |
| A | Auto on / off |
| L | Lock exposure and colour |
| + / − / 0 | Zoom in / out / back to 1× |
| G / O | Gallery / open folder |
| H | Show / hide settings |
| F11 / Esc | Full screen / back |
| F1 or ? | Shortcut list |
| Ctrl+Q | Quit |

Shortcuts are ignored while you type in a text box (file names, sample, note).

## 20. Command line and settings file

```text
picamvision.py [--demo] [--camera N] [--lang en|th] [--fullscreen] [--window] [--reset]
               [--list-cameras] [--verbose] [--version]
```

| Option | Meaning |
|---|---|
| `--demo` | Simulated camera (no hardware). |
| `--camera N` | Camera number (0 or 1 on a Pi 5). |
| `--lang en\|th` | Interface language. |
| `--fullscreen` / `--window` | Start full screen / in a normal window. |
| `--reset` | Start with default settings. |
| `--list-cameras` | Print the cameras found and exit. |
| `--verbose` | Print the log in the terminal. |

Files: settings `~/.config/picamvision.json` (presets included), log `~/.picamvision.log`, pictures
`~/PiCamVision_data/`. *☰ → Reset all settings* restores the defaults (presets and folder are kept).

## 21. Hardware test and feedback

The repository contains a test that checks the app with your real camera and writes a report you can send
back so the app can be improved:

```bash
cd ~/PiCamVision            # or the cloned repository
python3 tools/pcv_hwtest.py --gui --ask
```

It checks: system and packages, camera detection, live-view speed, manual shutter/gain/white balance
reaching the sensor, image controls, zoom, HDR, autofocus and lens positions, photos in every format and
resolution (files opened and measured), a 1 s exposure, alternative tunings, every video format (frames,
size and frame rate measured with ffprobe), the app's own photo/JSON/CSV, video and time-lapse flow,
and – with `--gui` – the app window itself. `--ask` asks a few questions about your experience.

Options: `--quick` (1–2 min), `--full` (adds a 10 s exposure and a 60 s stress test), `--camera N`, `--keep`
(keep test videos). Close other camera programs first and run it from the Pi desktop for `--gui`.

Result: `~/PiCamVision_hwtest_<date>/report.md` (readable summary) and
`picamvision_hwtest_<host>_<date>.tar.gz` (small archive with the report, the log and reduced sample photos).
Send the archive, or open a GitHub issue with the **Hardware test report** template and attach it.

## 22. Troubleshooting

| Problem | What to do |
|---|---|
| "No camera found" | Power off, reseat the cable (contacts to contacts, latch closed, correct port), check `rpicam-hello --list-cameras`. Third-party cameras need their `dtoverlay`. |
| "Camera is busy" | Another program uses the camera: close CiliaScope, `rpicam-*`, browser camera pages, then **Try again**. |
| The window does not open (Qt "xcb" plugin error) | OpenCV from pip ships its own Qt. Remove it: `pip uninstall opencv-python` and use `sudo apt install python3-opencv`. |
| Video formats missing | Install `python3-av` and `ffmpeg` (the installer does this). |
| Live view slow | Use a Pi 4/5, close other programs, turn off focus peaking, check the temperature (*report* of the hardware test). |
| Video drops frames on Pi 5 | Use 1080p30 or lower for H.264, or MJPEG. Use a fast SD card or SSD. |
| Photo too dark / bright in manual | Change shutter first, then gain. Watch the histogram. |
| Colours wrong under the microscope lamp | Use a white-balance preset or manual gains, or Scientific tuning, then **Lock**. |
| Thai text shows boxes | `sudo apt install fonts-thai-tlwg` |
| Settings got strange | *☰ → Reset all settings*, or start with `--reset`. |
| Something else | Run the hardware test and send the archive; the log is in `~/.picamvision.log`. |

## 23. Update and uninstall

- **Update:** download the new version and run its `install.sh`; the previous version stays in `~/PiCamVision.prev`.
- **Uninstall:** `bash ~/PiCamVision/uninstall.sh` removes the app and its menu entries. Pictures in
  `~/PiCamVision_data` are never deleted; add `--purge-settings` to remove the settings file too.

## 24. Glossary

| Term | Meaning |
|---|---|
| Exposure / shutter | How long the sensor collects light for one picture. |
| Gain / ISO | Amplification of the sensor signal; more gain = brighter and noisier. |
| EV | Exposure value; +1 EV doubles the brightness Auto aims for. |
| White balance | Correction so that white looks white under the current light. |
| Dioptre | 1 / distance in metres; the lens position unit of autofocus cameras. |
| RAW / DNG | Unprocessed sensor data; maximum editing freedom. |
| H.264 / MJPEG | Video compression: H.264 small files, MJPEG every frame a JPEG. |
| Sensor mode | A size/frame-rate combination the sensor can read out; some modes crop the field of view. |
| Tuning file | Camera calibration used by libcamera for colour, noise and lens shading. |
| Sidecar | A small file next to a photo that describes it (here JSON). |

## 25. Credits and licence

Engineered by Dr. Natthakorn Kasamsumran (NKR), Embedded Systems and IC Design (ESID) Research Laboratory,
Department of Electrical Engineering, Faculty of Engineering, Chulalongkorn University.

Built on Picamera2 and libcamera by Raspberry Pi. Ideas from RPiCamGUI (Gordon999), raspiCam (Lillifee) and
RPi_Cam_Web_Interface (Silvan Melchior, Robert Tidey) – all MIT licensed; no code was copied.

MIT License – free to use, copy, modify and share. Raspberry Pi is a trademark of Raspberry Pi Ltd.
PiCamVision is not affiliated with or endorsed by Raspberry Pi Ltd.
