"""Main window: live view on the left, controls on the right (1024x600 and up)."""
import os
import subprocess
import time

from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtGui import QIcon, QKeySequence
from PyQt5.QtWidgets import (QApplication, QBoxLayout, QButtonGroup, QFileDialog, QFrame, QHBoxLayout,
                             QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
                             QPushButton, QScrollArea, QShortcut, QTabWidget, QToolButton,
                             QVBoxLayout, QWidget)

from . import config as cfgmod
from .brand import APP_NAME, C, CREDIT, LICENSE, VERSION, TAGLINE_EN, TAGLINE_TH, COPYRIGHT
from .controls import (AF_MODES, AF_RANGES, AWB_MODES, DENOISE, EXPOSURE_MODES,
                       METERING, ctrl_range, has, iso_label, shutter_label, shutter_stops)
from .formats import (QUALITY_ORDER, STILL_FORMATS, VIDEO_FORMATS, VIDEO_FPS,
                      estimate_video_mb_per_min, free_bytes, human_bytes, max_fps_for, parse_size,
                      size_text, still_sizes_for, video_sizes_for)
from .gallery import GalleryDialog
from .i18n import get_lang, set_lang, tr
from .touch import TouchScroll
from .theme import UI, auto_scale, make_qss, px
from .widgets import (ComboRow, PreviewView, Section, ShutterButton, SliderRow, Switch, big_button,
                      rgb_to_pixmap)
from .worker import CameraWorker, still_size, stream_mode

UI_SCALES = ["auto", "0.85", "1.0", "1.15", "1.3", "1.5"]
SHORTCUTS = [  # (keys, i18n key)
    ("Space / Enter", "sc_shutter"), ("1 · 2 · 3", "sc_modes"), ("F", "sc_focus"), ("A", "sc_auto"),
    ("L", "sc_lock"), ("+ / −  ·  " + "wheel", "sc_zoom"), ("0", "sc_zoom_reset"), ("G", "sc_gallery"),
    ("O", "sc_folder"), ("H / double-click", "sc_panel"), ("F11", "sc_fullscreen"), ("Esc", "sc_escape"),
    ("Right-click", "sc_menu"), ("F1 / ?", "sc_help"), ("Ctrl+Q", "sc_quit"),
]
TL_INTERVALS = [1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 300, 600, 900, 1800, 3600]
TL_COUNTS = [0, 5, 10, 20, 30, 50, 60, 100, 120, 150, 200, 300, 500, 1000, 2000, 5000, 10000]
MAX_LENGTHS = [0, 10, 30, 60, 120, 300, 600, 1200, 1800, 3600]
BITRATES = [0, 2, 4, 6, 10, 15, 20, 25, 40]


def secs_text(s):
    s = float(s)
    if s <= 0:
        return tr("unlimited")
    if s < 60:
        return f"{s:g} {tr('sec')}"
    if s < 3600:
        return f"{s / 60:g} {tr('min')}"
    return f"{s / 3600:g} {tr('hour')}"


class MainWindow(QMainWindow):
    def __init__(self, cfg, demo=False, log=print):
        super().__init__()
        self.cfg = cfg
        self.log = log
        self.caps = None
        self.last_md = {}
        self.recording = False
        self.tl = {"running": False}
        self.busy = False
        self.last_folder = None
        self.last_files = []
        self.last_thumb = None
        self.flat_when = ""
        self._nframe = 0
        self.rows = {}
        set_lang(cfg.get("lang", "en"))
        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        self._portrait = None
        self._apply_scale()
        icon = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "picamvision.png")
        if os.path.exists(icon):
            self.setWindowIcon(QIcon(icon))

        root = QWidget()
        self.setCentralWidget(root)
        self.vroot = QVBoxLayout(root)
        self.vroot.setContentsMargins(0, 0, 0, 0)
        self.vroot.setSpacing(0)
        self.topbar = None
        body = QBoxLayout(QBoxLayout.LeftToRight)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.preview = PreviewView()
        self.preview.cfg = self.cfg
        self.preview.double_clicked.connect(self.toggle_panel)
        self.preview.wheel_zoom.connect(self.zoom_step)
        self.preview.context_menu.connect(self.show_context_menu)
        body.addWidget(self.preview, 1)
        self.panel_holder = QFrame()
        self.panel_holder.setObjectName("panel")
        self.panel_lay = QVBoxLayout(self.panel_holder)
        self.panel_lay.setContentsMargins(0, 0, 0, 0)
        self.panel = None
        body.addWidget(self.panel_holder)
        self.body = body
        self._rebuild()
        self.vroot.addLayout(body, 1)

        self._ctl_timer = QTimer(self, singleShot=True, interval=70, timeout=self._send_settings)
        self._reconf_timer = QTimer(self, singleShot=True, interval=250, timeout=self._send_reconfigure)
        self._save_timer = QTimer(self, singleShot=True, interval=1200, timeout=self._save_cfg)
        self._space_timer = QTimer(self, interval=15000, timeout=self._update_space)
        self._space_timer.start()

        self._make_shortcuts()

        self.worker = CameraWorker(cfg, demo=demo, log=log)
        self.worker.opened.connect(self.on_opened)
        self.worker.failed.connect(self.on_failed)
        self.worker.frame.connect(self.on_frame)
        self.worker.captured.connect(self.on_captured)
        self.worker.rec_state.connect(self.on_rec_state)
        self.worker.tl_state.connect(self.on_tl_state)
        self.worker.message.connect(self.on_message)
        self.worker.busy.connect(self.on_busy)
        self.worker.flat_state.connect(self.on_flat_state)
        self.worker.start()

    # ================================================================== layout
    def _rebuild(self):
        """(Re)build top bar and panel – used at start, when the camera opens and on language change."""
        tab = self.tabs.currentIndex() if getattr(self, "tabs", None) is not None else 0
        if self.topbar is not None:
            self.vroot.removeWidget(self.topbar)
            self.topbar.hide()
            self.topbar.setParent(None)
            self.topbar.deleteLater()
        self.topbar = self._build_topbar()
        self.vroot.insertWidget(0, self.topbar)
        if self.panel is not None:
            self.panel_lay.removeWidget(self.panel)
            self.panel.hide()
            self.panel.setParent(None)
            self.panel.deleteLater()
        self.rows = {}
        self.panel = self._build_panel()
        self.panel_lay.addWidget(self.panel)
        self.tabs.setCurrentIndex(tab)
        self._update_enables()
        self._update_mode_ui()
        self.preview.caps = self.caps
        if hasattr(self, "body"):
            self._apply_layout(force=True)

    def _build_topbar(self):
        bar = QFrame()
        bar.setObjectName("topbar")
        bar.setFixedHeight(px(46))
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 4, 8, 4)
        lay.setSpacing(10)
        title = QLabel(f"<b>{APP_NAME}</b>")
        title.setObjectName("apptitle")
        lay.addWidget(title)
        self.cam_label = QLabel(self._cam_text())
        self.cam_label.setObjectName("chip")
        lay.addWidget(self.cam_label)
        lay.addStretch(1)
        self.state_label = QLabel("")
        self.state_label.setObjectName("state")
        lay.addWidget(self.state_label)
        self.panel_btn = QToolButton()
        self.panel_btn.setObjectName("topbtn")
        self.panel_btn.setText("⚙")
        self.panel_btn.setCheckable(True)
        self.panel_btn.setChecked(self.panel_holder.isVisibleTo(self) if self.panel is not None else True)
        self.panel_btn.setToolTip(tr("sc_panel") + "  (H)")
        self.panel_btn.clicked.connect(self.toggle_panel_only)
        lay.addWidget(self.panel_btn)
        lang = QToolButton()
        lang.setObjectName("topbtn")
        lang.setText("ไทย" if get_lang() == "en" else "EN")
        lang.setToolTip(tr("language"))
        lang.clicked.connect(self.toggle_lang)
        lay.addWidget(lang)
        menu_btn = QToolButton()
        menu_btn.setObjectName("topbtn")
        menu_btn.setText("☰")
        menu_btn.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(menu_btn)
        m.addAction(tr("menu_gallery"), self.open_gallery)
        m.addAction(tr("menu_open_folder"), self.open_folder)
        m.addSeparator()
        m.addAction(tr("menu_fullscreen"), self.toggle_fullscreen)
        m.addAction(tr("menu_full_view"), self.toggle_panel)
        m.addSeparator()
        m.addAction(tr("menu_reconnect"), lambda: self.worker.post("reopen", self.cfg))
        m.addAction(tr("menu_demo"), lambda: self.worker.post("demo", self.cfg))
        m.addAction(tr("menu_reset"), self.reset_settings)
        m.addSeparator()
        m.addAction(tr("menu_shortcuts"), self.show_shortcuts)
        m.addAction(tr("menu_about"), self.show_about)
        m.addAction(tr("menu_quit"), self.close)
        menu_btn.setMenu(m)
        lay.addWidget(menu_btn)
        return bar

    def _cam_text(self):
        if self.caps is None:
            return tr("no_camera_yet")
        if self.caps.is_mock:
            return "DEMO · " + tr("demo_camera")
        return self.caps.summary()

    def _build_panel(self):
        w = QWidget()
        w.setObjectName("panelinner")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 4)
        lay.setSpacing(6)
        # mode switch
        modes = QHBoxLayout()
        modes.setSpacing(4)
        self.mode_group = QButtonGroup(w)
        self.mode_btns = {}
        for key in ("photo", "video", "timelapse"):
            b = QPushButton(tr("mode_" + key))
            b.setObjectName("modebtn")
            b.setCheckable(True)
            b.setToolTip(f"{tr('mode_' + key)}  ({('photo', 'video', 'timelapse').index(key) + 1})")
            b.clicked.connect(lambda _=False, k=key: self.set_mode(k))
            self.mode_group.addButton(b)
            self.mode_btns[key] = b
            modes.addWidget(b)
        lay.addLayout(modes)
        # shutter row
        row = QHBoxLayout()
        row.setSpacing(10)
        self.thumb_btn = QToolButton()
        self.thumb_btn.setObjectName("thumb")
        self.thumb_btn.setFixedSize(px(64), px(64))
        self.thumb_btn.setIconSize(QSize(px(60), px(60)))
        self.thumb_btn.setToolTip(tr("menu_gallery") + "  (G)")
        self.thumb_btn.clicked.connect(self.open_gallery)
        if self.last_thumb is not None:
            self.thumb_btn.setIcon(QIcon(rgb_to_pixmap(self.last_thumb, 60)))
        self.shutter = ShutterButton()
        self.shutter.setToolTip(tr("sc_shutter") + "  (Space)")
        self.shutter.clicked.connect(self.on_shutter)
        self.side_btn = QToolButton()
        self.side_btn.setObjectName("sidebtn")
        self.side_btn.setFixedSize(px(64), px(64))
        self.side_btn.setStyleSheet(f"border-radius: {px(32)}px;")
        self.side_btn.clicked.connect(self.on_side)
        row.addStretch(1)
        row.addWidget(self.thumb_btn)
        row.addWidget(self.shutter)
        row.addWidget(self.side_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.info_label = QLabel("")
        self.info_label.setObjectName("info")
        self.info_label.setAlignment(Qt.AlignCenter)
        self.info_label.setWordWrap(True)
        lay.addWidget(self.info_label)
        # tabs
        self.tabs = QTabWidget()
        self.tabs.setObjectName("tabs")
        self.tabs.tabBar().setExpanding(True)
        self.tabs.tabBar().setUsesScrollButtons(False)
        self.tabs.tabBar().setElideMode(Qt.ElideNone)
        self.tabs.addTab(self._scroll(self._tab_camera()), tr("tab_camera"))
        self.tabs.addTab(self._scroll(self._tab_image()), tr("tab_image"))
        self.tabs.addTab(self._scroll(self._tab_save()), tr("tab_save"))
        self.tabs.addTab(self._scroll(self._tab_tools()), tr("tab_tools"))
        lay.addWidget(self.tabs, 1)
        if self.caps is None:
            self.tabs.setEnabled(False)
            self.shutter.setEnabled(False)
        return w

    def _scroll(self, inner):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.viewport().setObjectName("pane")
        inner.setObjectName("page")
        sa.setWidget(inner)
        TouchScroll(sa)
        return sa

    # ------------------------------------------------------------------ tabs
    def _page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 6, 6, 6)
        lay.setSpacing(8)
        return w, lay

    def _tab_camera(self):
        w, lay = self._page()
        caps, cfg = self.caps, self.cfg
        top = Section(tr("auto_title"))
        self.sw_auto = top.add(Switch(tr("auto_all"), cfg["auto"]))
        self.sw_auto.setObjectName("bigswitch")
        self.sw_auto.toggled.connect(self.on_auto)
        top.hint(tr("auto_all_hint"))
        self.btn_lock = top.add(big_button(tr("lock_now"), "secondary"))
        self.btn_lock.clicked.connect(self.lock_current)
        top.hint(tr("lock_hint"))
        lay.addWidget(top)

        ex = Section(tr("exposure"))
        self.sw_ae = ex.add(Switch(tr("auto_exposure"), cfg["ae_auto"]))
        self.sw_ae.toggled.connect(self.on_ae)
        if caps is None or has(caps, "ExposureTime"):
            r = SliderRow(tr("shutter"), values=shutter_stops(caps), value=cfg["shutter_us"], fmt=shutter_label)
            r.changed.connect(lambda v: self.set_key("shutter_us", int(v)))
            self.rows["shutter_us"] = ex.add(r)
        if caps is None or has(caps, "AnalogueGain"):
            lo, hi, _ = ctrl_range(caps, "AnalogueGain", (1.0, 16.0, 1.0))
            r = SliderRow(tr("gain_iso"), max(1.0, lo or 1.0), min(64.0, hi or 16.0), 0.1, cfg["gain"], fmt=iso_label)
            r.changed.connect(lambda v: self.set_key("gain", float(v)))
            self.rows["gain"] = ex.add(r)
        self.video_shutter_hint = ex.hint(tr("video_shutter_hint"))
        if caps is None or has(caps, "ExposureValue"):
            r = SliderRow(tr("ev"), -4.0, 4.0, 0.25, cfg["ev"], fmt=lambda v: f"{v:+.2f} EV")
            r.changed.connect(lambda v: self.set_key("ev", float(v)))
            self.rows["ev"] = ex.add(r)
        if caps is None or has(caps, "AeMeteringMode"):
            r = ComboRow(tr("metering"), [(i, tr("met_" + str(i))) for i in range(len(METERING))], cfg["metering"])
            r.changed.connect(lambda v: self.set_key("metering", int(v)))
            self.rows["metering"] = ex.add(r)
        if caps is None or has(caps, "AeExposureMode"):
            r = ComboRow(tr("exposure_mode"), [(i, tr("expm_" + str(i))) for i in range(len(EXPOSURE_MODES))],
                         cfg["exposure_mode"])
            r.changed.connect(lambda v: self.set_key("exposure_mode", int(v)))
            self.rows["exposure_mode"] = ex.add(r)
        lay.addWidget(ex)

        wb = Section(tr("white_balance"))
        self.sw_awb = wb.add(Switch(tr("auto_wb"), cfg["awb_auto"]))
        self.sw_awb.toggled.connect(self.on_awb)
        if caps is None or has(caps, "AwbMode"):
            r = ComboRow(tr("wb_preset"), [(i, tr("awb_" + str(i))) for i in range(len(AWB_MODES))], cfg["awb_mode"])
            r.changed.connect(lambda v: self.set_key("awb_mode", int(v)))
            self.rows["awb_mode"] = wb.add(r)
        if caps is None or has(caps, "ColourGains"):
            for key, label in (("red_gain", tr("red_gain")), ("blue_gain", tr("blue_gain"))):
                r = SliderRow(label, 0.2, 8.0, 0.02, cfg[key], fmt=lambda v: f"{v:.2f}")
                r.changed.connect(lambda v, k=key: self.set_key(k, float(v)))
                self.rows[key] = wb.add(r)
        lay.addWidget(wb)

        if caps is not None and caps.has_af:
            fo = Section(tr("focus"))
            r = ComboRow(tr("af_mode"), [(i, tr("af_" + str(i))) for i in range(len(AF_MODES))], cfg["af_mode"])
            r.changed.connect(self.on_af_mode)
            self.rows["af_mode"] = fo.add(r)
            lo, hi, _ = ctrl_range(caps, "LensPosition", (0.0, 15.0, 1.0))
            r = SliderRow(tr("lens_pos"), float(lo or 0.0), float(hi or 15.0), 0.05, cfg["lens_pos"],
                          fmt=lambda v: f"{v:.2f} dpt (≈ {100.0 / v:.0f} cm)" if v > 0.05 else "∞")
            r.changed.connect(lambda v: self.set_key("lens_pos", float(v)))
            self.rows["lens_pos"] = fo.add(r)
            if has(caps, "AfRange"):
                r = ComboRow(tr("af_range"), [(i, tr("afr_" + str(i))) for i in range(len(AF_RANGES))], cfg["af_range"])
                r.changed.connect(lambda v: self.set_key("af_range", int(v)))
                self.rows["af_range"] = fo.add(r)
            sw = fo.add(Switch(tr("af_on_capture"), cfg["af_on_capture"]))
            sw.toggled.connect(lambda v: self.set_key("af_on_capture", bool(v), "none"))
            self.rows["af_on_capture"] = sw
            b = fo.add(big_button(tr("focus_now"), "secondary"))
            b.clicked.connect(lambda: self.worker.post("autofocus", self.cfg))
            self.rows["focus_now"] = b
            lay.addWidget(fo)
        lay.addStretch(1)
        return w

    def _tab_image(self):
        w, lay = self._page()
        caps, cfg = self.caps, self.cfg
        s = Section(tr("look"))
        specs = [("brightness", "Brightness", -1.0, 1.0, 0.05), ("contrast", "Contrast", 0.0, 4.0, 0.05),
                 ("saturation", "Saturation", 0.0, 4.0, 0.05), ("sharpness", "Sharpness", 0.0, 8.0, 0.1)]
        for key, ctl, lo, hi, st in specs:
            if caps is None or has(caps, ctl):
                r = SliderRow(tr(key), lo, hi, st, cfg[key], fmt=lambda v: f"{v:.2f}")
                r.changed.connect(lambda v, k=key: self.set_key(k, float(v)))
                self.rows[key] = s.add(r)
        s.hint(tr("saturation_hint"))
        if caps is None or has(caps, "NoiseReductionMode"):
            r = ComboRow(tr("denoise"), [(k, tr("dn_" + str(k))) for k in DENOISE], cfg["denoise"])
            r.changed.connect(lambda v: self.set_key("denoise", int(v)))
            self.rows["denoise"] = s.add(r)
        if caps is not None and len(caps.hdr_modes) > 1:
            r = ComboRow(tr("hdr"), [(k, tr("hdr_" + str(k))) for k in caps.hdr_modes], cfg["hdr"])
            r.changed.connect(lambda v: self.set_key("hdr", int(v)))
            self.rows["hdr"] = s.add(r)
        b = s.add(big_button(tr("reset_look"), "secondary"))
        b.clicked.connect(self.reset_look)
        lay.addWidget(s)

        g = Section(tr("geometry"))
        for key in ("hflip", "vflip"):
            sw = g.add(Switch(tr(key), cfg[key]))
            sw.toggled.connect(lambda v, k=key: self.set_key(k, bool(v), "reconf"))
            self.rows[key] = sw
        if caps is None or has(caps, "ScalerCrop"):
            r = SliderRow(tr("zoom"), 1.0, 8.0, 0.1, cfg["zoom"], fmt=lambda v: f"{v:.1f}×")
            r.changed.connect(lambda v: self.set_key("zoom", float(v)))
            self.rows["zoom"] = g.add(r)
            g.hint(tr("zoom_hint"))
        lay.addWidget(g)

        ff = Section(tr("flat_title"))
        sw = ff.add(Switch(tr("flat_switch"), cfg["flat_field"] and bool(self.flat_when)))
        sw.toggled.connect(lambda v: self.set_key("flat_field", bool(v), "worker"))
        self.rows["flat_field"] = sw
        self.flat_label = ff.hint("")
        b = ff.add(big_button(tr("flat_take"), "secondary"))
        b.clicked.connect(self.take_flat)
        self.rows["flat_take"] = b
        ff.hint(tr("flat_hint"))
        self._show_flat()
        lay.addWidget(ff)

        if caps is not None and caps.tunings:
            sc = Section(tr("tuning_title"))
            items = [("", tr("tuning_default"))] + [(f, f"{lab} ({f})") for f, lab in caps.tunings]
            r = ComboRow(tr("tuning"), items, cfg["tuning"] if cfg["tuning"] in dict(caps.tunings) else "")
            r.changed.connect(lambda v: self.set_key("tuning", v or "", "reopen"))
            self.rows["tuning"] = sc.add(r)
            sc.hint(tr("tuning_hint"))
            lay.addWidget(sc)
        lay.addStretch(1)
        return w

    def _tab_save(self):
        w, lay = self._page()
        caps, cfg = self.caps, self.cfg
        sensor = caps.sensor_size if caps else (1920, 1080)
        # photo
        p = Section(tr("photo_files"))
        fmts = caps.still_formats if caps else ["jpg"]
        r = ComboRow(tr("file_format"), [(k, STILL_FORMATS[k][0]) for k in fmts], cfg["photo_format"])
        r.changed.connect(lambda v: self.set_key("photo_format", v, "none"))
        self.rows["photo_format"] = p.add(r)
        r = SliderRow(tr("jpeg_quality"), 50, 100, 1, cfg["jpeg_quality"], fmt=lambda v: f"{v:.0f}")
        r.changed.connect(lambda v: self.set_key("jpeg_quality", int(v), "none"))
        self.rows["jpeg_quality"] = p.add(r)
        items = []
        for key, sz in still_sizes_for(sensor):
            name = {"max": tr("size_max"), "half": tr("size_half")}.get(key, "")
            items.append((key, f"{name} {sz[0]}×{sz[1]} ({sz[0] * sz[1] / 1e6:.1f} MP)".strip()))
        r = ComboRow(tr("resolution"), items, cfg["photo_size"])
        r.changed.connect(lambda v: self.set_key("photo_size", v, "none"))
        self.rows["photo_size"] = p.add(r)
        p.hint(tr("format_hint"))
        lay.addWidget(p)
        # video
        v = Section(tr("video_files"))
        vf = caps.video_formats if caps else []
        if vf:
            if cfg["video_format"] not in vf:
                cfg["video_format"] = vf[0]
            r = ComboRow(tr("file_format"), [(k, VIDEO_FORMATS[k][0]) for k in vf], cfg["video_format"])
            r.changed.connect(self.on_video_format)
            self.rows["video_format"] = v.add(r)
            r = ComboRow(tr("resolution"), [], None)
            r.changed.connect(lambda val: self.on_video_size(val))
            self.rows["video_size"] = v.add(r)
            r = ComboRow(tr("frame_rate"), [], None)
            r.changed.connect(lambda val: self.set_key("video_fps", int(val), "reconf"))
            self.rows["video_fps"] = v.add(r)
            self._fill_video_choices()
            r = ComboRow(tr("quality"), [(k, tr("q_" + k)) for k in QUALITY_ORDER], cfg["video_quality"])
            r.changed.connect(lambda val: self.set_key("video_quality", val, "none"))
            self.rows["video_quality"] = v.add(r)
            r = ComboRow(tr("bitrate"), [(b, tr("auto_word") if b == 0 else f"{b} Mbit/s") for b in BITRATES],
                         int(cfg["video_bitrate_mbps"]))
            r.changed.connect(lambda val: self.set_key("video_bitrate_mbps", int(val), "none"))
            self.rows["video_bitrate_mbps"] = v.add(r)
            r = ComboRow(tr("max_length"), [(s, secs_text(s)) for s in MAX_LENGTHS], int(cfg["video_max_s"]))
            r.changed.connect(lambda val: self.set_key("video_max_s", int(val), "none"))
            self.rows["video_max_s"] = v.add(r)
            if caps is not None and caps.platform == "pi5":
                v.hint(tr("pi5_h264_hint"))
        else:
            v.hint(tr("no_video_formats"))
        lay.addWidget(v)
        # time-lapse
        t = Section(tr("tl_title"))
        r = SliderRow(tr("tl_interval"), values=TL_INTERVALS, value=cfg["tl_interval_s"], fmt=secs_text)
        r.changed.connect(lambda val: self.set_key("tl_interval_s", float(val), "none"))
        self.rows["tl_interval_s"] = t.add(r)
        r = SliderRow(tr("tl_count"), values=TL_COUNTS, value=cfg["tl_count"],
                      fmt=lambda n: tr("until_stop") if n <= 0 else f"{n:.0f} {tr('shots')}")
        r.changed.connect(lambda val: self.set_key("tl_count", int(val), "none"))
        self.rows["tl_count"] = t.add(r)
        r = ComboRow(tr("file_format"), [(k, STILL_FORMATS[k][0]) for k in fmts], cfg["tl_format"])
        r.changed.connect(lambda val: self.set_key("tl_format", val, "none"))
        self.rows["tl_format"] = t.add(r)
        sw = t.add(Switch(tr("tl_make_video"), cfg["tl_make_video"]))
        sw.toggled.connect(lambda val: self.set_key("tl_make_video", bool(val), "none"))
        r = ComboRow(tr("tl_video_fps"), [(f, f"{f} fps") for f in (5, 10, 15, 24, 25, 30)], int(cfg["tl_video_fps"]))
        r.changed.connect(lambda val: self.set_key("tl_video_fps", int(val), "none"))
        t.add(r)
        lay.addWidget(t)
        # files
        f = Section(tr("files"))
        self.folder_label = f.add(QLabel(self._wrap_path(cfg["save_dir"])))
        self.folder_label.setObjectName("path")
        self.folder_label.setWordWrap(True)
        hb = QHBoxLayout()
        b1 = big_button(tr("change_folder"), "secondary")
        b1.clicked.connect(self.choose_folder)
        b2 = big_button(tr("menu_open_folder"), "secondary")
        b2.clicked.connect(self.open_folder)
        hb.addWidget(b1)
        hb.addWidget(b2)
        f.lay.addLayout(hb)
        sw = f.add(Switch(tr("day_subfolder"), cfg["day_subfolder"]))
        sw.toggled.connect(lambda val: self.set_key("day_subfolder", bool(val), "none"))
        for key in ("prefix", "video_prefix", "sample", "note"):
            lb = QLabel(tr("fld_" + key))
            lb.setObjectName("rowlabel")
            f.add(lb)
            le = QLineEdit(str(cfg.get(key, "")))
            le.setMinimumHeight(36)
            le.setPlaceholderText(tr("ph_" + key))
            le.textChanged.connect(lambda val, k=key: self.set_key(k, val, "worker"))
            self.rows[key] = f.add(le)
        f.hint(tr("name_hint"))
        sw = f.add(Switch(tr("sidecar"), cfg["sidecar"]))
        sw.toggled.connect(lambda val: self.set_key("sidecar", bool(val), "none"))
        sw = f.add(Switch(tr("csv_log"), cfg["csv_log"]))
        sw.toggled.connect(lambda val: self.set_key("csv_log", bool(val), "none"))
        self.space_label = f.hint("")
        self._update_space()
        lay.addWidget(f)
        lay.addStretch(1)
        return w

    def _tab_tools(self):
        w, lay = self._page()
        caps, cfg = self.caps, self.cfg
        o = Section(tr("overlays"))
        r = ComboRow(tr("grid"), [(k, tr("grid_" + k)) for k in ("off", "thirds", "grid", "cross")], cfg["grid"])
        r.changed.connect(lambda v: self.set_key("grid", v, "view"))
        o.add(r)
        for key in ("histogram", "focus_meter", "peaking", "hud"):
            sw = o.add(Switch(tr("ov_" + key), cfg[key]))
            sw.toggled.connect(lambda v, k=key: self.set_key(k, bool(v), "worker"))
        o.hint(tr("overlay_hint"))
        lay.addWidget(o)

        sz = Section(tr("screen"))
        r = ComboRow(tr("ui_size"), [(k, tr("ui_auto") if k == "auto" else f"{float(k) * 100:.0f}%") for k in UI_SCALES],
                     str(cfg.get("ui_scale", "auto")))
        r.changed.connect(self.on_ui_scale)
        sz.add(r)
        sz.hint(tr("ui_size_hint"))
        b = sz.add(big_button(tr("menu_shortcuts"), "secondary"))
        b.clicked.connect(self.show_shortcuts)
        lay.addWidget(sz)

        pr = Section(tr("presets"))
        self.preset_combo = ComboRow(tr("preset_saved"), [(n, n) for n in sorted(cfg["presets"])], None)
        pr.add(self.preset_combo)
        hb = QHBoxLayout()
        for text, fn in ((tr("load"), self.load_preset), (tr("save_as"), self.save_preset),
                         (tr("delete"), self.delete_preset)):
            b = big_button(text, "secondary")
            b.clicked.connect(fn)
            hb.addWidget(b)
        pr.lay.addLayout(hb)
        pr.hint(tr("preset_hint"))
        lay.addWidget(pr)

        cam = Section(tr("camera_info"))
        if caps is not None and len(caps.cameras) > 1:
            r = ComboRow(tr("which_camera"), [(c["num"], f"#{c['num']}: {c['name']} ({c['model']})")
                                               for c in caps.cameras], cfg["camera_num"])
            r.changed.connect(lambda v: self.set_key("camera_num", int(v), "reopen"))
            self.rows["camera_num"] = cam.add(r)
        if caps is not None:
            modes = ", ".join(f"{m['size'][0]}×{m['size'][1]}@{m['fps']:.0f}" for m in caps.modes[:8])
            txt = (f"<b>{caps.name}</b> ({caps.model})<br>{tr('sensor')}: {caps.sensor_size[0]}×{caps.sensor_size[1]}"
                   f" ({caps.megapixels} MP)<br>{tr('autofocus')}: {tr('yes') if caps.has_af else tr('no')}"
                   f" · RAW/DNG: {tr('yes') if caps.has_raw else tr('no')}"
                   f"<br>{tr('sensor_modes')}: {modes or '-'}"
                   f"<br>Raspberry Pi: {caps.platform} · H.264: {caps.encoder}")
            lb = cam.add(QLabel(txt))
            lb.setObjectName("hint")
            lb.setWordWrap(True)
            for n in caps.notes:
                cam.hint(n)
        lay.addWidget(cam)

        ab = Section(tr("about"))
        lb = ab.add(QLabel(self._about_html()))
        lb.setObjectName("hint")
        lb.setWordWrap(True)
        b = ab.add(big_button(tr("menu_reset"), "secondary"))
        b.clicked.connect(self.reset_settings)
        lay.addWidget(ab)
        lay.addStretch(1)
        return w

    @staticmethod
    def _wrap_path(p):
        """Let long paths wrap at every '/' (zero-width space)."""
        return os.path.expanduser(p).replace("/", "/\u200b")

    def _about_html(self):
        tag = TAGLINE_TH if get_lang() == "th" else TAGLINE_EN
        return (f"<b>{APP_NAME} {VERSION}</b> – {tag}<br><br>{CREDIT}<br><br>"
                f"{COPYRIGHT}<br>{LICENSE}")

    # ================================================================== screen size
    def _apply_scale(self):
        v = str(self.cfg.get("ui_scale", "auto"))
        if v == "auto":
            g = QApplication.primaryScreen().availableGeometry()
            UI["s"] = auto_scale(g.width(), g.height())
        else:
            try:
                UI["s"] = max(0.6, min(2.5, float(v)))
            except ValueError:
                UI["s"] = 1.0
        self.setStyleSheet(make_qss())
        self.setMinimumSize(px(480), px(320))

    def on_ui_scale(self, v):
        self.cfg["ui_scale"] = str(v)
        self._save_timer.start()
        self._apply_scale()
        self._rebuild()
        self._apply_layout(force=True)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._apply_layout()

    def _apply_layout(self, force=False):
        """Landscape: settings on the right. Portrait / narrow: settings below the picture."""
        w, h = self.width(), self.height()
        portrait = w < h * 1.05
        if portrait != self._portrait or force:
            self._portrait = portrait
            self.body.setDirection(QBoxLayout.TopToBottom if portrait else QBoxLayout.LeftToRight)
        if portrait:
            self.panel_holder.setMinimumWidth(0)
            self.panel_holder.setMaximumWidth(16777215)
            ph = int(max(px(260), min(h * 0.55, h - px(180))))
            self.panel_holder.setFixedHeight(ph)
        else:
            self.panel_holder.setMinimumHeight(0)
            self.panel_holder.setMaximumHeight(16777215)
            pw = int(max(px(300), min(w * 0.36, px(470))))
            pw = min(pw, max(px(260), w - px(240)))
            self.panel_holder.setFixedWidth(pw)
        if getattr(self, "cam_label", None) is not None:
            self.cam_label.setVisible(w > px(760))

    # ================================================================== keyboard and mouse
    def _make_shortcuts(self):
        keys = [
            ("Space", self.on_shutter), ("Return", self.on_shutter), ("Enter", self.on_shutter),
            ("1", lambda: self.set_mode("photo")), ("2", lambda: self.set_mode("video")),
            ("3", lambda: self.set_mode("timelapse")), ("F", self.focus_now), ("A", self.toggle_auto),
            ("L", self.lock_current), ("+", lambda: self.zoom_step(1)), ("=", lambda: self.zoom_step(1)),
            ("-", lambda: self.zoom_step(-1)), ("0", lambda: self.zoom_set(1.0)), ("G", self.open_gallery),
            ("O", self.open_folder), ("H", self.toggle_panel_only), ("F11", self.toggle_fullscreen),
            ("Esc", self._escape), ("F1", self.show_shortcuts), ("?", self.show_shortcuts),
            ("Ctrl+Q", self.close),
        ]
        self._shortcuts = []
        def guarded(fn, key):
            def run():
                fw = QApplication.focusWidget()
                if isinstance(fw, QLineEdit) and key not in ("F11", "F1", "Esc", "Ctrl+Q"):
                    return  # typing a file name: keys belong to the text box
                fn()
            return run
        for k, fn in keys:
            sc = QShortcut(QKeySequence(k), self)
            sc.activated.connect(guarded(fn, k))
            self._shortcuts.append(sc)

    def focus_now(self):
        if self.caps is not None and self.caps.has_af:
            self.worker.post("autofocus", self.cfg)

    def toggle_auto(self):
        if hasattr(self, "sw_auto"):
            self.sw_auto.setChecked(not self.sw_auto.isChecked())

    def zoom_set(self, z):
        if self.caps is None or not has(self.caps, "ScalerCrop"):
            return
        z = round(max(1.0, min(8.0, z)), 2)
        if "zoom" in self.rows:
            self.rows["zoom"].set_value(z)
        self.set_key("zoom", z)

    def zoom_step(self, d):
        z = float(self.cfg.get("zoom", 1.0))
        self.zoom_set(z * (1.25 if d > 0 else 0.8) if z * (1.25 if d > 0 else 0.8) > 1.04 else 1.0)

    def show_context_menu(self, gpos):
        m = QMenu(self)
        mode = self.cfg["mode"]
        act = {"photo": tr("sc_shutter"), "video": tr("rec_stop") if self.recording else tr("rec_start"),
               "timelapse": tr("tl_stop") if self.tl.get("running") else tr("tl_start")}[mode]
        m.addAction(act + "\tSpace", self.on_shutter).setEnabled(self.caps is not None and not self.busy)
        if self.caps is not None and self.caps.has_af:
            m.addAction(tr("focus_now") + "\tF", self.focus_now)
        m.addAction(tr("lock_now") + "\tL", self.lock_current)
        m.addSeparator()
        gm = m.addMenu(tr("grid"))
        for k in ("off", "thirds", "grid", "cross"):
            a = gm.addAction(tr("grid_" + k), lambda k=k: self.set_key("grid", k, "view"))
            a.setCheckable(True)
            a.setChecked(self.cfg["grid"] == k)
        for k in ("histogram", "focus_meter", "peaking"):
            a = m.addAction(tr("ov_" + k), lambda k=k: self.set_key(k, not self.cfg[k], "worker"))
            a.setCheckable(True)
            a.setChecked(bool(self.cfg[k]))
        if self.caps is not None and has(self.caps, "ScalerCrop"):
            m.addAction(tr("sc_zoom_reset") + "\t0", lambda: self.zoom_set(1.0))
        m.addSeparator()
        m.addAction(tr("menu_gallery") + "\tG", self.open_gallery)
        m.addAction(tr("sc_panel") + "\tH", self.toggle_panel_only)
        m.addAction(tr("menu_fullscreen"), self.toggle_fullscreen)
        m.exec_(gpos)

    def show_shortcuts(self):
        rows = "".join(f"<tr><td style='padding:3px 14px 3px 0'><b>{k}</b></td><td>{tr(v)}</td></tr>"
                       for k, v in SHORTCUTS)
        QMessageBox.information(self, tr("menu_shortcuts"),
                                f"<table>{rows}</table><br>{tr('sc_note')}")

    # ================================================================== state -> UI
    def _update_mode_ui(self):
        mode = self.cfg["mode"]
        for k, b in self.mode_btns.items():
            b.setChecked(k == mode)
            b.setEnabled(not self.recording and not self.tl.get("running") and self.caps is not None)
        active = self.recording if mode == "video" else bool(self.tl.get("running")) if mode == "timelapse" else False
        self.shutter.set_state(mode, active)
        if mode == "photo":
            if self.caps is not None and self.caps.has_af:
                self.side_btn.setText(tr("side_focus"))
            else:
                self.side_btn.setText(tr("side_folder"))
        elif mode == "video":
            self.side_btn.setText(tr("side_snapshot"))
        else:
            self.side_btn.setText(tr("side_folder"))
        self.side_btn.setEnabled(self.caps is not None)
        self.info_label.setText(self._info_text())
        if hasattr(self, "video_shutter_hint"):
            self.video_shutter_hint.setVisible(mode == "video" and not self.cfg["auto"] and not self.cfg["ae_auto"])
        self._update_state_label()

    def _info_text(self):
        cfg, caps = self.cfg, self.caps
        if caps is None:
            return ""
        mode = cfg["mode"]
        if mode == "photo":
            sz = still_size(cfg, caps)
            fmt = cfg["photo_format"] if cfg["photo_format"] in caps.still_formats else "jpg"
            return f"{STILL_FORMATS[fmt][0].split(' (')[0]} · {sz[0]}×{sz[1]} ({sz[0] * sz[1] / 1e6:.1f} MP)"
        if mode == "video":
            key = cfg["video_format"]
            if key not in VIDEO_FORMATS or key not in caps.video_formats:
                return tr("no_video_formats")
            sz = parse_size(cfg["video_size"])
            mb = estimate_video_mb_per_min(sz, cfg["video_fps"], cfg["video_quality"], VIDEO_FORMATS[key][1])
            if cfg.get("video_bitrate_mbps"):
                mb = cfg["video_bitrate_mbps"] * 60 / 8.0
            return (f"{VIDEO_FORMATS[key][0].split(' (')[0]} · {sz[0]}×{sz[1]} · {cfg['video_fps']} fps · "
                    f"≈ {mb:.0f} MB/{tr('min')}")
        n = int(cfg["tl_count"])
        iv = float(cfg["tl_interval_s"])
        total = secs_text(iv * max(0, n - 1)) if n > 0 else tr("until_stop")
        return f"{tr('every')} {secs_text(iv)} × {n if n > 0 else '∞'} → {total}"

    def _update_state_label(self):
        if not hasattr(self, "state_label"):
            return
        if self.caps is None:
            txt, col = tr("state_wait"), C["muted"]
        elif self.recording:
            txt, col = "● REC", C["danger"]
        elif self.tl.get("running"):
            txt, col = "⏱ " + tr("mode_timelapse"), C["accent"]
        elif self.caps.is_mock:
            txt, col = "DEMO", C["warn"]
        else:
            txt, col = "LIVE", C["ok"]
        self.state_label.setText(txt)
        self.state_label.setStyleSheet(f"color:{col}; font-weight:bold;")

    def _update_enables(self):
        cfg = self.cfg
        auto = bool(cfg["auto"])
        ae, awb = bool(cfg["ae_auto"]), bool(cfg["awb_auto"])
        if not hasattr(self, "sw_ae"):
            return
        self.sw_ae.setEnabled(not auto)
        self.sw_awb.setEnabled(not auto)
        self.btn_lock.setEnabled(self.caps is not None)
        en = {
            "shutter_us": not auto and not ae, "gain": not auto and not ae,
            "ev": not auto and ae, "metering": not auto and ae, "exposure_mode": not auto and ae,
            "awb_mode": not auto and awb, "red_gain": not auto and not awb, "blue_gain": not auto and not awb,
            "af_mode": not auto, "lens_pos": not auto and int(cfg["af_mode"]) == 0,
            "af_range": not auto and int(cfg["af_mode"]) != 0,
            "focus_now": auto or int(cfg["af_mode"]) != 0,
        }
        busy_rec = self.recording or bool(self.tl.get("running"))
        for k in ("hflip", "vflip", "tuning", "camera_num", "video_format", "video_size", "video_fps"):
            en[k] = not busy_rec
        for k, on in en.items():
            if k in self.rows:
                self.rows[k].setEnabled(on)

    def _update_space(self):
        if getattr(self, "space_label", None) is None:
            return
        try:
            fb = free_bytes(self.cfg["save_dir"])
            self.space_label.setText(f"{tr('free_space')}: {human_bytes(fb)}" if fb >= 0 else "")
        except RuntimeError:
            self.space_label = None

    def _fill_video_choices(self):
        caps, cfg = self.caps, self.cfg
        if caps is None or "video_size" not in self.rows:
            return
        codec = VIDEO_FORMATS.get(cfg["video_format"], VIDEO_FORMATS["mp4_h264"])[1]
        sizes = video_sizes_for(caps.sensor_size, codec)
        cur = parse_size(cfg["video_size"])
        if cur not in sizes:
            cur = (1920, 1080) if (1920, 1080) in sizes else sizes[-1]
            cfg["video_size"] = size_text(cur)
        self.rows["video_size"].set_items([(size_text(s), f"{s[0]}×{s[1]}") for s in sizes], size_text(cur))
        mx = max_fps_for(cur, caps.modes) if caps.modes else 30
        fpss = [f for f in VIDEO_FPS if f <= mx + 0.5] or [int(mx)]
        if int(cfg["video_fps"]) not in fpss:
            cfg["video_fps"] = max(f for f in fpss if f <= 30) if any(f <= 30 for f in fpss) else fpss[0]
        self.rows["video_fps"].set_items([(f, f"{f} fps") for f in fpss], int(cfg["video_fps"]))

    # ================================================================== settings plumbing
    def set_key(self, key, value, kind="ctl"):
        """kind: ctl (send controls) | reconf (restart streams) | reopen (re-open camera)
        | worker (worker needs the value now) | view (redraw only) | none (used at capture)."""
        if self.cfg.get(key) == value:
            return
        self.cfg[key] = value
        self._save_timer.start()
        if kind == "ctl":
            self._ctl_timer.start()
        elif kind == "reconf":
            self._reconf_timer.start()
        elif kind == "reopen":
            self.worker.post("reopen", self.cfg)
        elif kind == "worker":
            self._ctl_timer.start()
        self.preview.update()
        self._update_enables()
        self._update_mode_ui()

    def _send_settings(self):
        self.worker.post("settings", self.cfg)

    def _send_reconfigure(self):
        self.worker.post("reconfigure", self.cfg)

    def _save_cfg(self):
        cfgmod.save(self.cfg)

    def _prefill_from_live(self, exposure=True, colour=True, lens=True):
        md = self.last_md or {}
        if exposure and md.get("ExposureTime"):
            self.cfg["shutter_us"] = int(md["ExposureTime"])
            self.cfg["gain"] = round(float(md.get("AnalogueGain", 1.0)), 2)
        if colour and md.get("ColourGains"):
            r, b = md["ColourGains"]
            self.cfg["red_gain"], self.cfg["blue_gain"] = round(float(r), 3), round(float(b), 3)
        if lens and md.get("LensPosition") is not None:
            self.cfg["lens_pos"] = round(float(md["LensPosition"]), 2)
        for k in ("shutter_us", "gain", "red_gain", "blue_gain", "lens_pos"):
            if k in self.rows:
                self.rows[k].set_value(self.cfg[k])

    def on_auto(self, on):
        if not on:
            self._prefill_from_live()
        self.set_key("auto", bool(on))
        self._ctl_timer.start()

    def on_ae(self, on):
        if not on:
            self._prefill_from_live(exposure=True, colour=False, lens=False)
        self.set_key("ae_auto", bool(on))
        self._ctl_timer.start()

    def on_awb(self, on):
        if not on:
            self._prefill_from_live(exposure=False, colour=True, lens=False)
        self.set_key("awb_auto", bool(on))
        self._ctl_timer.start()

    def on_af_mode(self, v):
        if int(v) == 0:
            self._prefill_from_live(exposure=False, colour=False, lens=True)
        self.set_key("af_mode", int(v))
        self._ctl_timer.start()

    def lock_current(self):
        if not self.last_md:
            return
        self._prefill_from_live()
        self.cfg.update({"auto": False, "ae_auto": False, "awb_auto": False})
        if self.caps is not None and self.caps.has_af:
            self.cfg["af_mode"] = 0
        self._rebuild()
        self._send_settings()
        self._save_timer.start()
        self.preview.toast(tr("locked"), "ok")

    def reset_look(self):
        for k, v in (("brightness", 0.0), ("contrast", 1.0), ("saturation", 1.0), ("sharpness", 1.0),
                     ("denoise", -1), ("zoom", 1.0)):
            self.cfg[k] = v
        self._rebuild()
        self._send_settings()
        self._save_timer.start()

    def on_video_format(self, key):
        old_codec = VIDEO_FORMATS.get(self.cfg["video_format"], VIDEO_FORMATS["mp4_h264"])[1]
        self.cfg["video_format"] = key
        self._fill_video_choices()
        self._save_timer.start()
        if self.cfg["mode"] == "video" and VIDEO_FORMATS[key][1] != old_codec:
            self._reconf_timer.start()
        self._update_mode_ui()

    def on_video_size(self, val):
        if not val:
            return
        self.cfg["video_size"] = val
        self._fill_video_choices()
        self._save_timer.start()
        if self.cfg["mode"] == "video":
            self._reconf_timer.start()
        self._update_mode_ui()

    def set_mode(self, mode):
        if self.recording or self.tl.get("running"):
            self._update_mode_ui()
            return
        old = stream_mode(self.cfg)
        self.cfg["mode"] = mode
        self._save_timer.start()
        if stream_mode(self.cfg) != old:
            self._send_reconfigure()
        self._update_enables()
        self._update_mode_ui()

    # ================================================================== actions
    def on_shutter(self):
        if self.caps is None or self.busy:
            return
        mode = self.cfg["mode"]
        if mode == "photo":
            self.worker.post("photo", self.cfg)
        elif mode == "video":
            self.worker.post("record_stop" if self.recording else "record_start", self.cfg)
        else:
            self.worker.post("tl_stop" if self.tl.get("running") else "tl_start", self.cfg)

    def on_side(self):
        mode = self.cfg["mode"]
        if mode == "photo" and self.caps is not None and self.caps.has_af:
            self.worker.post("autofocus", self.cfg)
        elif mode == "video":
            self.worker.post("snapshot", self.cfg)
        else:
            self.open_folder()

    def current_folder(self):
        if self.tl.get("folder"):
            return self.tl["folder"]
        if self.last_folder and os.path.isdir(self.last_folder):
            return self.last_folder
        base = os.path.expanduser(self.cfg["save_dir"])
        day = os.path.join(base, time.strftime("%Y-%m-%d")) if self.cfg["day_subfolder"] else base
        return day if os.path.isdir(day) else base

    def open_folder(self):
        folder = self.current_folder()
        os.makedirs(folder, exist_ok=True)
        try:
            subprocess.Popen(["xdg-open", folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            self.preview.toast(f"{tr('cannot_open')}: {e}", "error")

    def open_gallery(self):
        folder = self.current_folder()
        os.makedirs(folder, exist_ok=True)
        dlg = GalleryDialog(folder, self)
        dlg.exec_()

    def choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr("change_folder"), os.path.expanduser(self.cfg["save_dir"]))
        if d:
            self.cfg["save_dir"] = d
            self.folder_label.setText(self._wrap_path(d))
            self._save_timer.start()
            self._send_settings()
            self._update_space()

    def toggle_lang(self):
        set_lang("th" if get_lang() == "en" else "en")
        self.cfg["lang"] = get_lang()
        self._save_timer.start()
        self._rebuild()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def toggle_panel(self):
        """Picture only (hides top bar and settings)."""
        vis = not self.panel_holder.isVisible()
        self.panel_holder.setVisible(vis)
        self.topbar.setVisible(vis)
        self.panel_btn.setChecked(vis)

    def toggle_panel_only(self):
        vis = not self.panel_holder.isVisible()
        self.panel_holder.setVisible(vis)
        self.topbar.setVisible(True)
        self.panel_btn.setChecked(vis)

    def _escape(self):
        if not self.topbar.isVisible() or not self.panel_holder.isVisible():
            self.panel_holder.setVisible(True)
            self.topbar.setVisible(True)
            self.panel_btn.setChecked(True)
        elif self.isFullScreen():
            self.showNormal()

    def reset_settings(self):
        if QMessageBox.question(self, APP_NAME, tr("reset_confirm")) != QMessageBox.Yes:
            return
        new = cfgmod.reset(self.cfg)
        self.cfg.clear()
        self.cfg.update(new)
        set_lang(self.cfg["lang"])
        self._rebuild()
        self._save_cfg()
        self.worker.post("reconfigure", self.cfg)

    def load_preset(self):
        name = self.preset_combo.current()
        if not name or name not in self.cfg["presets"]:
            return
        if self.recording or self.tl.get("running"):
            self.preview.toast(tr("stop_first"), "warn")
            return
        cfgmod.apply_preset(self.cfg, self.cfg["presets"][name])
        self._rebuild()
        self._save_cfg()
        self.worker.post("reconfigure", self.cfg)
        self.preview.toast(f"{tr('preset_loaded')}: {name}", "ok")

    def save_preset(self):
        name, ok = QInputDialog.getText(self, tr("presets"), tr("preset_name"))
        name = (name or "").strip()
        if not ok or not name:
            return
        self.cfg["presets"][name] = cfgmod.make_preset(self.cfg)
        self._save_cfg()
        self.preset_combo.set_items([(n, n) for n in sorted(self.cfg["presets"])], name)
        self.preview.toast(f"{tr('preset_saved_msg')}: {name}", "ok")

    def delete_preset(self):
        name = self.preset_combo.current()
        if not name:
            return
        if QMessageBox.question(self, APP_NAME, f"{tr('delete')} “{name}”?") != QMessageBox.Yes:
            return
        self.cfg["presets"].pop(name, None)
        self._save_cfg()
        self.preset_combo.set_items([(n, n) for n in sorted(self.cfg["presets"])], None)

    def show_about(self):
        QMessageBox.about(self, f"{tr('about')} {APP_NAME}", self._about_html())

    # ================================================================== worker signals
    def on_opened(self, caps):
        self.caps = caps
        if self.cfg["photo_format"] not in caps.still_formats:
            self.cfg["photo_format"] = "jpg"
        if caps.video_formats and self.cfg["video_format"] not in caps.video_formats:
            self.cfg["video_format"] = caps.video_formats[0]
        self.preview.placeholder = ""
        self._rebuild()
        if caps.is_mock:
            self.preview.toast(tr("demo_toast"), "warn", 4)

    def on_failed(self, kind, msg):
        self.caps = None
        self._rebuild()
        self.preview.img = None
        title = {"nocamera": tr("err_nocamera"), "busy": tr("err_busy"), "lost": tr("err_lost")}.get(kind, tr("err_camera"))
        self.preview.placeholder = f"{title}\n\n{msg}"
        self.preview.update()
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Warning)
        box.setText(f"<b>{title}</b>")
        box.setInformativeText(msg + "\n\n" + tr("err_help"))
        retry = box.addButton(tr("retry"), QMessageBox.AcceptRole)
        demo = box.addButton(tr("use_demo"), QMessageBox.ActionRole)
        box.addButton(tr("close"), QMessageBox.RejectRole)
        box.exec_()
        if box.clickedButton() is retry:
            self.worker.post("reopen", self.cfg)
        elif box.clickedButton() is demo:
            self.worker.post("demo", self.cfg)

    def on_frame(self, rgb, md, info):
        self.last_md = md
        self.preview.set_frame(rgb, md, info)
        self.worker.frame_done()
        self._nframe += 1
        if self._nframe % 8 == 0:
            self._follow_live(md)

    def _follow_live(self, md):
        cfg = self.cfg
        try:
            if (cfg["auto"] or cfg["ae_auto"]) and md.get("ExposureTime"):
                if "shutter_us" in self.rows:
                    self.rows["shutter_us"].show_live(md["ExposureTime"])
                if "gain" in self.rows and md.get("AnalogueGain"):
                    self.rows["gain"].show_live(md["AnalogueGain"])
            if (cfg["auto"] or cfg["awb_auto"]) and md.get("ColourGains"):
                r, b = md["ColourGains"]
                if "red_gain" in self.rows:
                    self.rows["red_gain"].show_live(r)
                    self.rows["blue_gain"].show_live(b)
            if "lens_pos" in self.rows and md.get("LensPosition") is not None and \
                    (cfg["auto"] or int(cfg["af_mode"]) != 0):
                self.rows["lens_pos"].show_live(md["LensPosition"])
        except RuntimeError:
            pass  # widget being rebuilt

    def on_captured(self, res):
        files = res.get("files") or []
        self.last_files = files
        self.last_folder = res.get("folder") or self.last_folder
        if res.get("thumb") is not None:
            self.last_thumb = res["thumb"]
            self.thumb_btn.setIcon(QIcon(rgb_to_pixmap(res["thumb"], 60)))
        kind = res.get("kind")
        if kind in ("photo", "snapshot", "timelapse"):
            self.preview.flash()
        names = ", ".join(os.path.basename(f) for f in files)
        if kind == "video":
            self.preview.toast(f"{tr('saved_video')}: {names}  ({res.get('elapsed', 0):.0f} s)", "ok", 4)
        elif kind == "timelapse":
            t = res.get("tl", {})
            n = f"{t.get('done')}/{t.get('count')}" if t.get("count") else str(t.get("done"))
            self.preview.toast(f"⏱ {n}: {names}", "info", 1.5)
        else:
            self.preview.toast(f"{tr('saved')}: {names}", "ok", 3)
        self._update_space()

    def on_rec_state(self, on, path):
        self.recording = on
        if on:
            self.preview.toast(f"{tr('recording')}: {os.path.basename(path)}", "info", 2)
        self._update_enables()
        self._update_mode_ui()

    def on_tl_state(self, st):
        was = self.tl.get("running")
        self.tl = st
        if was and not st.get("running"):
            msg = f"{tr('tl_done')}: {st.get('done', 0)} {tr('shots')}"
            if st.get("video"):
                msg += f" + {os.path.basename(st['video'])}"
            self.last_folder = st.get("folder") or self.last_folder
            self.tl = {"running": False}
            self.preview.toast(msg, "ok", 5)
        self._update_enables()
        self._update_mode_ui()

    def _show_flat(self):
        self.flat_label.setText(f"{tr('flat_ref')}: {self.flat_when}" if self.flat_when else tr("flat_none"))
        self.rows["flat_field"].setEnabled(bool(self.flat_when))

    def on_flat_state(self, when, taken):
        self.flat_when = when
        if taken:                       # a new reference is meant to be used
            self.set_key("flat_field", True, "worker")
        if "flat_field" in self.rows:
            self.rows["flat_field"].setChecked(bool(when) and self.cfg["flat_field"])
            self._show_flat()

    def take_flat(self):
        if self.caps is None or self.busy:
            return
        if self.cfg["mode"] != "photo" or self.tl.get("running"):
            self.preview.toast(tr("flat_photo_mode"), "warn")
            return
        if QMessageBox.question(self, tr("flat_title"), tr("flat_confirm"),
                                QMessageBox.Ok | QMessageBox.Cancel) == QMessageBox.Ok:
            self.worker.post("flat_capture", self.cfg)

    def on_message(self, level, text):
        self.preview.toast(tr(text), level, 4 if level in ("error", "warn") else 2.5)

    def on_busy(self, on, what):
        self.busy = on
        if on:
            txt = {"capture": tr("capturing"), "focus": tr("focusing"), "tl_video": tr("making_video"),
                   "flat": tr("flat_busy")}.get(what, "…")
            if what == "capture" and not (self.cfg["auto"] or self.cfg["ae_auto"]) and self.cfg["shutter_us"] >= 1_000_000:
                txt += f"  ({shutter_label(self.cfg['shutter_us'])})"
            self.preview.busy_text = txt
        else:
            self.preview.busy_text = ""
        self.shutter.setEnabled(not on and self.caps is not None)
        self.preview.update()

    # ================================================================== close
    def closeEvent(self, e):
        self._save_cfg()
        self.worker.stop_thread()
        if not self.worker.wait(6000):
            self.log("[app] camera thread did not stop in time")
        e.accept()
