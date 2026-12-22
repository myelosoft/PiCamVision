"""Qt style sheet (dark). Every size is multiplied by the UI scale, so the same app
fits a 800x480 touch screen and a 4K monitor."""
from .brand import C

UI = {"s": 1.0}


def px(v):
    return max(1, int(round(v * UI["s"])))


def pt(v):
    return f"{v * UI['s']:.1f}pt"


def auto_scale(screen_w, screen_h):
    """UI scale from the screen's logical size (Qt already handles HiDPI)."""
    short = min(screen_w, screen_h)
    if short < 560:
        return 0.85
    if short < 800:
        return 1.0
    if short < 1100:
        return 1.1
    if short < 1500:
        return 1.25
    return 1.4


def make_qss():
    s = px
    return f"""
QWidget {{ background: {C['bg']}; color: {C['text']}; font-size: {pt(10.5)}; }}
QLabel, QCheckBox {{ background: transparent; }}
QToolTip {{ background: {C['panel2']}; color: {C['text']}; border: 1px solid {C['line']}; padding: {s(4)}px; }}
QFrame#topbar {{ background: {C['panel']}; border-bottom: 1px solid {C['line']}; }}
QLabel#apptitle {{ font-size: {pt(14)}; color: {C['accent']}; }}
QLabel#chip {{ background: {C['panel2']}; border: 1px solid {C['line']}; border-radius: {s(12)}px;
               padding: {s(3)}px {s(10)}px; }}
QLabel#state {{ padding: 0 {s(6)}px; }}
QToolButton#topbtn {{ background: {C['panel2']}; border: 1px solid {C['line']}; border-radius: {s(8)}px;
                      min-width: {s(40)}px; min-height: {s(32)}px; padding: 0 {s(8)}px; font-weight: bold; }}
QToolButton#topbtn:hover {{ border-color: {C['accent']}; }}
QToolButton#topbtn:checked {{ background: {C['accent_dark']}; }}
QToolButton#topbtn::menu-indicator {{ image: none; }}
QFrame#panel {{ background: {C['panel']}; border-left: 1px solid {C['line']}; border-top: 1px solid {C['line']}; }}
QWidget#panelinner, QWidget#page, QWidget#pane {{ background: {C['panel']}; }}
QPushButton#modebtn {{ background: {C['panel2']}; border: 1px solid {C['line']}; border-radius: {s(8)}px;
                       font-weight: bold; min-height: {s(34)}px; }}
QPushButton#modebtn:hover {{ border-color: {C['accent']}; }}
QPushButton#modebtn:checked {{ background: {C['accent']}; color: #04121e; border-color: {C['accent']}; }}
QPushButton#modebtn:disabled {{ color: {C['muted']}; }}
QPushButton#modebtn:checked:disabled {{ color: #04121e; background: {C['accent_dark']}; }}
QToolButton#thumb {{ background: {C['panel2']}; border: 1px solid {C['line']}; border-radius: {s(10)}px; }}
QToolButton#sidebtn {{ background: {C['panel2']}; border: 1px solid {C['line']}; font-size: {pt(9)};
                       font-weight: bold; }}
QToolButton#thumb:hover, QToolButton#sidebtn:hover {{ border-color: {C['accent']}; }}
QToolButton#sidebtn:pressed, QToolButton#thumb:pressed {{ background: {C['line']}; }}
QLabel#info {{ color: {C['muted']}; font-size: {pt(9.5)}; }}
QTabWidget::pane {{ border: 1px solid {C['line']}; border-radius: {s(8)}px; top: -1px; }}
QTabBar::tab {{ background: {C['panel2']}; color: {C['muted']}; padding: {s(8)}px {s(2)}px; min-width: {s(64)}px;
               border: 1px solid {C['line']}; border-bottom: none; border-top-left-radius: {s(8)}px;
               border-top-right-radius: {s(8)}px; margin-right: {s(2)}px; font-weight: bold; }}
QTabBar::tab:hover {{ color: {C['text']}; }}
QTabBar::tab:selected {{ background: {C['panel']}; color: {C['text']}; border-color: {C['accent']}; }}
QFrame#section {{ background: {C['panel2']}; border: 1px solid {C['line']}; border-radius: {s(10)}px; }}
QWidget#row {{ background: transparent; }}
QLabel#sectiontitle {{ color: {C['accent']}; font-weight: bold; font-size: {pt(10.5)}; }}
QLabel#rowvalue {{ color: {C['accent']}; font-weight: bold; }}
QLabel#hint {{ color: {C['muted']}; font-size: {pt(9)}; }}
QLabel#path {{ font-family: monospace; font-size: {pt(9)}; }}
QLabel#bigpreview {{ background: #05080b; border: 1px solid {C['line']}; border-radius: {s(8)}px; }}
QLabel#bigswitch {{ font-size: {pt(12)}; font-weight: bold; }}
QLabel:disabled {{ color: {C['muted']}; }}
QToolButton#step {{ background: {C['bg']}; border: 1px solid {C['line']}; border-radius: {s(8)}px;
                    min-width: {s(34)}px; min-height: {s(30)}px; font-size: {pt(13)}; font-weight: bold; }}
QToolButton#step:hover {{ border-color: {C['accent']}; }}
QToolButton#step:disabled {{ color: #4a5866; }}
QSlider {{ min-height: {s(28)}px; }}
QSlider::groove:horizontal {{ height: {s(6)}px; background: {C['line']}; border-radius: {s(3)}px; }}
QSlider::sub-page:horizontal {{ background: {C['accent_dark']}; border-radius: {s(3)}px; }}
QSlider::handle:horizontal {{ background: {C['accent']}; width: {s(22)}px; height: {s(22)}px;
                              margin: -{s(9)}px 0; border-radius: {s(11)}px; }}
QSlider::handle:horizontal:hover {{ background: #6cc4ff; }}
QSlider::handle:horizontal:disabled {{ background: #4a5866; }}
QSlider::sub-page:horizontal:disabled {{ background: #34414e; }}
QComboBox {{ background: {C['bg']}; border: 1px solid {C['line']}; border-radius: {s(8)}px;
             padding: {s(4)}px {s(10)}px; min-height: {s(28)}px; }}
QComboBox:hover, QComboBox:focus {{ border-color: {C['accent']}; }}
QComboBox:disabled {{ color: {C['muted']}; }}
QComboBox QAbstractItemView {{ background: {C['panel2']}; selection-background-color: {C['accent_dark']}; }}
QLineEdit {{ background: {C['bg']}; border: 1px solid {C['line']}; border-radius: {s(8)}px;
             padding: {s(4)}px {s(8)}px; min-height: {s(26)}px; }}
QLineEdit:focus {{ border-color: {C['accent']}; }}
QCheckBox {{ spacing: {s(10)}px; }}
QCheckBox::indicator {{ width: {s(42)}px; height: {s(22)}px; border-radius: {s(11)}px; background: {C['line']}; image: none; }}
QCheckBox::indicator:checked {{ background: {C['accent']}; }}
QCheckBox::indicator:disabled {{ background: #2a333c; }}
QCheckBox::indicator:checked:disabled {{ background: {C['accent_dark']}; }}
QCheckBox:focus {{ outline: none; }}
QPushButton {{ background: {C['panel2']}; border: 1px solid {C['line']}; border-radius: {s(8)}px;
               padding: {s(4)}px {s(10)}px; min-height: {s(30)}px; }}
QPushButton:hover {{ border-color: {C['accent']}; }}
QPushButton#secondary {{ background: {C['bg']}; border: 1px solid {C['accent_dark']}; }}
QPushButton#secondary:hover, QPushButton#secondary:focus {{ border-color: {C['accent']}; }}
QPushButton#secondary:pressed {{ background: {C['accent_dark']}; }}
QPushButton#secondary:disabled {{ color: {C['muted']}; border-color: {C['line']}; }}
QPushButton#danger {{ background: {C['danger_fill']}; color: white; border: none; }}
QPushButton#primary {{ background: {C['accent']}; color: #04121e; border: none; font-weight: bold; }}
QScrollBar:vertical {{ background: {C['panel']}; width: {s(10)}px; }}
QScrollBar::handle:vertical {{ background: {C['line']}; border-radius: {s(5)}px; min-height: {s(30)}px; }}
QScrollBar::handle:vertical:hover {{ background: {C['muted']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QMenu {{ background: {C['panel2']}; border: 1px solid {C['line']}; }}
QMenu::item {{ padding: {s(8)}px {s(24)}px; }}
QMenu::item:selected {{ background: {C['accent_dark']}; }}
QMenu::separator {{ height: 1px; background: {C['line']}; margin: {s(4)}px {s(8)}px; }}
QListWidget {{ background: {C['bg']}; border: 1px solid {C['line']}; border-radius: {s(8)}px; }}
QListWidget::item:selected {{ background: {C['accent_dark']}; }}
QMessageBox QLabel {{ min-width: {s(300)}px; }}
QPushButton#shutter {{ background: transparent; border: none; padding: 0; min-width: {s(78)}px; max-width: {s(78)}px;
                       min-height: {s(78)}px; max-height: {s(78)}px; }}
"""


QSS = make_qss()
