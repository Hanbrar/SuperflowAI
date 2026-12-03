"""Design tokens for the 1-bit look: pure black and white, square corners, pixel accents.
The fox logo keeps its original colours and is the only colour in the product."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase

from .. import config

INK = "#000000"
PAPER = "#FFFFFF"
GRAPHITE = "#5C5C5C"  # secondary text, 6.9:1 on white
RULE = "#E3E3E3"  # hairlines
WASH = "#F4F4F4"  # hover / selected rows
MUTED = "#9A9A9A"  # disabled only

UI_FAMILY = "Instrument Sans"
PIXEL_FAMILY = "Pixelify Sans"

_loaded = False


def load_fonts() -> None:
    global _loaded
    if _loaded:
        return
    for path in sorted(config.asset("fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))
    _loaded = True


def ui_font(px: int = 14, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(UI_FAMILY)
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def pixel_font(px: int = 14, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(PIXEL_FAMILY)
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setStyleStrategy(QFont.StyleStrategy.NoAntialias if px <= 12 else QFont.StyleStrategy.PreferAntialias)
    return f


def color(hex_: str) -> QColor:
    return QColor(hex_)


def stylesheet(arrow_png: str) -> str:
    return f"""
    * {{ font-family: "{UI_FAMILY}"; font-size: 14px; color: {INK}; }}
    QMainWindow, QDialog, #page, #content {{ background: {PAPER}; }}
    QToolTip {{ background: {INK}; color: {PAPER}; border: 0; padding: 4px 6px; }}

    #sidebar {{ background: {PAPER}; border-right: 1px solid {RULE}; }}
    #wordmark {{ font-family: "{PIXEL_FAMILY}"; font-size: 22px; }}
    #navButton {{
        text-align: left; padding: 0 12px; border: 0; background: transparent;
        font-size: 14px; min-height: 36px; max-height: 36px;
    }}
    #navButton:hover {{ background: {WASH}; }}
    #navButton:checked {{ background: {INK}; color: {PAPER}; }}
    #navButton:focus {{ outline: none; }}

    #pageTitle {{ font-size: 26px; font-weight: 600; }}
    #sectionTitle {{ font-size: 13px; font-weight: 600; color: {GRAPHITE}; }}
    #meta, #hint {{ color: {GRAPHITE}; font-size: 13px; }}
    #rowTime {{ color: {GRAPHITE}; font-size: 13px; }}
    #rowText {{ font-size: 15px; }}
    #settingLabel {{ font-weight: 600; }}
    #settingHelp {{ color: {GRAPHITE}; font-size: 13px; }}
    #empty {{ color: {GRAPHITE}; font-size: 15px; }}

    QPushButton {{
        background: {PAPER}; border: 1px solid {INK}; padding: 0 14px;
        min-height: 34px; font-weight: 500;
    }}
    QPushButton:hover {{ background: {WASH}; }}
    QPushButton:pressed {{ background: {RULE}; }}
    QPushButton:focus {{ border: 2px solid {INK}; padding: 0 13px; }}
    QPushButton:disabled {{ color: {MUTED}; border-color: {RULE}; }}
    QPushButton#primary {{ background: {INK}; color: {PAPER}; }}
    QPushButton#primary:hover {{ background: #262626; }}
    QPushButton#primary:disabled {{ background: {RULE}; color: {GRAPHITE}; }}
    QPushButton#link {{
        border: 0; background: transparent; padding: 0; min-height: 20px;
        color: {INK}; text-decoration: underline; font-weight: 400;
    }}
    QPushButton#link:hover {{ color: {GRAPHITE}; }}
    QPushButton#icon {{ border: 0; background: transparent; padding: 0; min-height: 28px; min-width: 28px; }}
    QPushButton#icon:hover {{ background: {RULE}; }}

    QLineEdit {{
        border: 1px solid {INK}; padding: 0 10px; min-height: 34px; background: {PAPER};
        selection-background-color: {INK}; selection-color: {PAPER};
    }}
    QLineEdit:focus {{ border: 2px solid {INK}; padding: 0 9px; }}

    QComboBox {{
        border: 1px solid {INK}; padding: 0 34px 0 10px; min-height: 34px; background: {PAPER};
    }}
    QComboBox:focus {{ border: 2px solid {INK}; padding: 0 33px 0 9px; }}
    QComboBox::drop-down {{ border: 0; width: 30px; }}
    QComboBox::down-arrow {{ image: url("{arrow_png}"); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{
        border: 1px solid {INK}; background: {PAPER}; outline: 0; padding: 0;
        selection-background-color: {INK}; selection-color: {PAPER};
    }}

    QScrollArea {{ border: 0; background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {INK}; min-height: 32px; margin: 0 2px 0 3px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}

    QMenu {{ background: {PAPER}; border: 1px solid {INK}; padding: 4px 0; }}
    QMenu::item {{ padding: 6px 18px; }}
    QMenu::item:selected {{ background: {INK}; color: {PAPER}; }}
    QMenu::separator {{ height: 1px; background: {RULE}; margin: 4px 0; }}
    QMessageBox QLabel {{ font-size: 14px; }}
    """
