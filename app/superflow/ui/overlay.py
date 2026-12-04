"""The recording overlay. Never takes focus, so the paste lands in the user's app.

Large: wide waveform with a footer "Recording 0:04 | Stop [key] | Cancel [Esc]".
Mini:  a compact black bar with a blinking square, small waveform and timer.
"""

from __future__ import annotations

import sys
import time

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import controller as c
from . import theme
from .widgets import KeyCap, Square, Waveform


def _no_activate(widget: QWidget) -> None:
    """WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW so clicking/showing never steals focus."""
    if sys.platform != "win32":
        return
    import ctypes

    hwnd = int(widget.winId())
    GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST = -20, 0x08000000, 0x00000080, 0x00000008
    user32 = ctypes.windll.user32
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)


def _label(text: str, *, color: str = theme.PAPER, px: int = 14, pixel: bool = False,
           weight: QFont.Weight = QFont.Weight.Normal) -> QLabel:
    lab = QLabel(text)
    lab.setFont(theme.pixel_font(px) if pixel else theme.ui_font(px, weight))
    lab.setStyleSheet(f"color: {color}; background: transparent;")
    return lab


class Overlay(QWidget):
    def __init__(self, ctrl: c.Controller) -> None:
        super().__init__(None)
        self.ctrl = ctrl
        self.view = ctrl.settings.overlay
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.mode = "recording"  # recording | transcribing | ok | info | error
        self.message = ""
        self._started = 0.0

        self.tick = QTimer(self)
        self.tick.setInterval(40)
        self.tick.timeout.connect(self._on_tick)
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide)

        self._build()
        ctrl.state_changed.connect(self._on_state)
        ctrl.notice.connect(self._on_notice)

    # -- layout ---------------------------------------------------------------------
    def _build(self) -> None:
        for child in self.findChildren(QWidget):
            child.deleteLater()
        if self.layout() is not None:
            QWidget().setLayout(self.layout())

        large = self.view == "large"
        self.wave = Waveform(48 if large else 22, inverted=True, step=3 if large else 2)
        self.dot = Square(10 if large else 8, theme.PAPER)
        self.title = _label("Recording", px=15 if large else 13, weight=QFont.Weight.Medium)
        self.timer_label = _label("0:00", px=15 if large else 13, pixel=True)
        self.msg = _label("", px=14)
        self.msg.setWordWrap(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        if large:
            self.setFixedSize(600, 152)
            wave_box = QWidget()
            self.wave_box = wave_box
            wl = QVBoxLayout(wave_box)
            wl.setContentsMargins(36, 18, 36, 10)
            wl.addWidget(self.wave)
            outer.addWidget(wave_box, 1)
            footer = QWidget()
            footer.setObjectName("footer")
            fl = QHBoxLayout(footer)
            fl.setContentsMargins(20, 10, 16, 12)
            fl.setSpacing(10)
            fl.addWidget(self.dot)
            fl.addWidget(self.title)
            fl.addWidget(self.timer_label)
            fl.addWidget(self.msg, 1)
            fl.addStretch(0)
            stop_key = "Release" if self.ctrl.settings.activation == "hold" else self.ctrl.hotkey_label()
            self.hints = QWidget()
            hl = QHBoxLayout(self.hints)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(8)
            hl.addWidget(_label("Stop", color="#BDBDBD"))
            hl.addWidget(KeyCap(stop_key, px=12, inverted=True))
            hl.addSpacing(10)
            hl.addWidget(_label("Cancel", color="#BDBDBD"))
            hl.addWidget(KeyCap("Esc", px=12, inverted=True))
            fl.addWidget(self.hints)
            outer.addWidget(footer)
        else:
            self.setFixedSize(300, 52)
            row = QHBoxLayout()
            row.setContentsMargins(16, 0, 16, 0)
            row.setSpacing(12)
            row.addWidget(self.dot)
            row.addWidget(self.wave, 1)
            row.addWidget(self.msg, 1)
            row.addWidget(self.timer_label)
            outer.addLayout(row)
            self.title.hide()
            self.hints = None
            self.wave_box = None
        self.msg.hide()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        w, h = self.width(), self.height()
        if self.mode == "error":
            # inverted: white box with a heavy black frame
            p.fillRect(0, 0, w, h, QColor(theme.INK))
            p.fillRect(3, 3, w - 6, h - 6, QColor(theme.PAPER))
        else:
            # black body with notched pixel corners
            p.fillRect(2, 0, w - 4, h, QColor(theme.INK))
            p.fillRect(0, 2, w, h - 4, QColor(theme.INK))
            if self.view == "large" and h > 100:
                p.fillRect(0, h - 50, w, 1, QColor("#2E2E2E"))
        p.end()

    # -- placement ------------------------------------------------------------------
    def _place(self) -> None:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + geo.height() - self.height() - (48 if self.view == "mini" else 64)
        self.move(QPoint(x, y))

    def _show(self) -> None:
        if self.ctrl.settings.overlay == "off":
            return
        layout_key = (self.ctrl.settings.overlay, self.ctrl.settings.activation, self.ctrl.hotkey_label())
        if layout_key != getattr(self, "_layout_key", None):
            self.view = self.ctrl.settings.overlay
            self._build()
            self._layout_key = layout_key
        self._place()
        if not self.isVisible():
            self.show()
            _no_activate(self)
        self.raise_()

    # -- state ----------------------------------------------------------------------
    def _set_mode(self, mode: str, message: str = "") -> None:
        self.mode, self.message = mode, message
        is_msg = mode in ("ok", "info", "error")
        dark = mode != "error"
        fg = theme.PAPER if dark else theme.INK
        self.wave.setVisible(not is_msg)
        self.msg.setVisible(is_msg)
        self.msg.setText(message)
        self.msg.setStyleSheet(f"color: {fg}; background: transparent;")
        self.dot.color = fg
        self.dot.set_on(True)
        self.timer_label.setVisible(mode == "recording")
        if self.hints is not None:
            self.hints.setVisible(mode == "recording")
        if self.view == "large":
            self.title.setVisible(not is_msg)
            self.title.setText({"recording": "Recording", "transcribing": "Writing"}.get(mode, ""))
        self.wave.set_busy(mode == "transcribing")
        if self.view == "large" and self.wave_box is not None:
            # messages collapse the large overlay to a single bar
            self.wave_box.setVisible(not is_msg)
            self.setFixedSize(600, 60 if is_msg else 152)
            if self.isVisible():
                self._place()
        self.update()

    def _on_state(self, state: str, _message: str) -> None:
        if state == c.RECORDING:
            self.hide_timer.stop()
            self._started = time.monotonic()
            self._set_mode("recording")
            self.wave.history = [0.0] * self.wave.bars
            self._show()
            self.tick.start()
        elif state == c.TRANSCRIBING:
            self._set_mode("transcribing")
            self._show()
            self.tick.start()
        elif state == c.READY and self.mode in ("recording", "transcribing") and self.isVisible():
            # stays up until the notice (Pasted / error) arrives; safety hide otherwise
            self.hide_timer.start(1500)

    def _on_notice(self, kind: str, message: str) -> None:
        if self.ctrl.settings.overlay == "off" and kind != "error":
            return
        self.tick.stop()
        if kind == "ok":
            message = "Pasted"
        self._set_mode(kind, message)
        self._show()
        self.hide_timer.start(900 if kind == "ok" else 1800 if kind == "info" else 4500)

    def _on_tick(self) -> None:
        if self.mode == "recording":
            self.wave.push(self.ctrl.recorder.level)
            secs = int(time.monotonic() - self._started)
            self.timer_label.setText(f"{secs // 60}:{secs % 60:02d}")
            self.dot.set_on(int(time.monotonic() * 2) % 2 == 0)
        elif self.mode == "transcribing":
            self.wave.update()
            self.dot.set_on(True)
        else:
            self.tick.stop()

    def hideEvent(self, e) -> None:
        self.tick.stop()
        super().hideEvent(e)
