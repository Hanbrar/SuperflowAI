"""Reusable 1-bit widgets: pixel icons, keycaps, waveform, meter, switch, segmented control."""

from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QHBoxLayout, QPushButton, QSizePolicy, QWidget

from . import theme

# 12x12 pixel icons, 1px strokes. '#' = ink.
ICONS: dict[str, list[str]] = {
    "home": [
        ".....##.....",
        "....#..#....",
        "...#....#...",
        "..#......#..",
        ".#........#.",
        "###......###",
        "..#......#..",
        "..#.####.#..",
        "..#.#..#.#..",
        "..#.#..#.#..",
        "..#.#..#.#..",
        "..###..###..",
    ],
    "history": [
        "....####....",
        "..##....##..",
        ".#........#.",
        ".#...#....#.",
        "#....#.....#",
        "#....#.....#",
        "#....###...#",
        "#..........#",
        ".#........#.",
        ".#........#.",
        "..##....##..",
        "....####....",
    ],
    "dictionary": [
        "............",
        "#####..#####",
        "#....##....#",
        "#.##.##.##.#",
        "#....##....#",
        "#.##.##.##.#",
        "#....##....#",
        "#.##.##.##.#",
        "#....##....#",
        "#....##....#",
        "#####..#####",
        ".....##.....",
    ],
    "settings": [
        "..##........",
        "############",
        "..##........",
        "............",
        "........##..",
        "############",
        "........##..",
        "............",
        ".....##.....",
        "############",
        ".....##.....",
        "............",
    ],
    "copy": [
        "............",
        "...#######..",
        "...#.....#..",
        "#######..#..",
        "#.....#..#..",
        "#.....#..#..",
        "#.....#..#..",
        "#.....####..",
        "#.....#.....",
        "#.....#.....",
        "#######.....",
        "............",
    ],
    "trash": [
        "....####....",
        "############",
        ".#........#.",
        ".#..#..#..#.",
        ".#..#..#..#.",
        ".#..#..#..#.",
        ".#..#..#..#.",
        ".#..#..#..#.",
        ".#..#..#..#.",
        ".#........#.",
        ".#........#.",
        ".##########.",
    ],
    "search": [
        "............",
        "..####......",
        ".#....#.....",
        "#......#....",
        "#......#....",
        "#......#....",
        "#......#....",
        ".#....#.....",
        "..####.#....",
        ".......##...",
        "........##..",
        ".........##.",
    ],
    "check": [
        "............",
        "............",
        "..........##",
        ".........##.",
        "........##..",
        "##.....##...",
        ".##...##....",
        "..##.##.....",
        "...###......",
        "....#.......",
        "............",
        "............",
    ],
    "download": [
        ".....##.....",
        ".....##.....",
        ".....##.....",
        ".....##.....",
        "..#..##..#..",
        "..##.##.##..",
        "...######...",
        "....####....",
        ".....##.....",
        "............",
        "#..........#",
        "############",
    ],
    "arrow-down": [
        "............",
        "............",
        "............",
        "............",
        "##........##",
        ".##......##.",
        "..##....##..",
        "...##..##...",
        "....####....",
        ".....##.....",
        "............",
        "............",
    ],
    "plus": [
        "............",
        ".....##.....",
        ".....##.....",
        ".....##.....",
        ".....##.....",
        "############",
        "############",
        ".....##.....",
        ".....##.....",
        ".....##.....",
        ".....##.....",
        "............",
    ],
}


def icon_image(name: str, color: str = theme.INK, scale: int = 1) -> QImage:
    rows = ICONS[name]
    img = QImage(12 * scale, 12 * scale, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    c = QColor(color)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == "#":
                p.fillRect(x * scale, y * scale, scale, scale, c)
    p.end()
    return img


def icon(name: str, color: str = theme.INK) -> QIcon:
    ic = QIcon()
    for scale in (1, 2, 3):
        ic.addPixmap(QPixmap.fromImage(icon_image(name, color, scale)))
    return ic


def icon_button(name: str, tooltip: str) -> QPushButton:
    b = QPushButton()
    b.setObjectName("icon")
    b.setIcon(icon(name))
    b.setIconSize(QSize(12, 12))
    b.setToolTip(tooltip)
    b.setAccessibleName(tooltip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFixedSize(28, 28)
    return b


class KeyCap(QWidget):
    """A keyboard key drawn as a 1-bit pixel keycap. inverted=True for black backgrounds."""

    def __init__(self, text: str, *, px: int = 14, inverted: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.text = text
        self.inverted = inverted
        self.font_ = theme.pixel_font(px)
        m = QFontMetrics(self.font_)
        pad = max(8, px // 2 + 2)
        self._w = max(m.horizontalAdvance(text) + pad * 2, m.height() + pad)
        self._h = m.height() + pad // 2 + 10
        self.setFixedSize(self._w, self._h)
        self.setAccessibleName(text)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        ink = QColor(theme.PAPER if self.inverted else theme.INK)
        paper = QColor(theme.INK if self.inverted else theme.PAPER)
        w, h = self._w, self._h
        # 1-bit keycap: notched corners, 2px frame, 4px "depth" at the bottom
        p.fillRect(2, 0, w - 4, h, ink)
        p.fillRect(0, 2, w, h - 4, ink)
        p.fillRect(1, 1, w - 2, h - 2, ink)
        p.fillRect(2, 2, w - 4, h - 7, paper)
        p.setPen(ink)
        p.setFont(self.font_)
        p.drawText(QRectF(0, 0, w, h - 4), Qt.AlignmentFlag.AlignCenter, self.text)
        p.end()


class Waveform(QWidget):
    """Stepped pixel bars driven by a live level (0..1)."""

    def __init__(self, bars: int = 40, *, inverted: bool = True, step: int = 3, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.bars = bars
        self.inverted = inverted
        self.step = step
        self.history = [0.0] * bars
        self.mode = "level"  # "level" | "busy"
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def push(self, level: float) -> None:
        # perceptual curve so quiet speech still moves the bars
        v = min(1.0, math.sqrt(max(0.0, level)) * 1.1)
        self.history = self.history[1:] + [v]
        self.update()

    def set_busy(self, busy: bool) -> None:
        self.mode = "busy" if busy else "level"
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        fg = QColor(theme.PAPER if self.inverted else theme.INK)
        w, h = self.width(), self.height()
        n = self.bars
        gap = 3
        bw = max(2, int((w - gap * (n - 1)) / n))
        total = n * bw + (n - 1) * gap
        x0 = (w - total) // 2
        mid = h // 2
        s = self.step
        t = time.monotonic()
        for i in range(n):
            if self.mode == "busy":
                # a travelling dither wave while the model is writing
                phase = (math.sin(t * 6 - i * 0.45) + 1) / 2
                v = 0.15 + 0.35 * phase
            else:
                v = self.history[i]
                v = max(v, 0.06 + 0.04 * math.sin(t * 3 + i * 0.7))
                v *= 0.85 + 0.3 * random.random() if v > 0.12 else 1.0
            half = max(s, int(v * (h / 2 - 2) / s) * s)
            x = x0 + i * (bw + gap)
            if self.mode == "busy":
                # checkerboard fill reads as "in progress" in 1-bit
                for yy in range(mid - half, mid + half, s):
                    if ((yy // s) + i) % 2 == 0:
                        p.fillRect(x, yy, bw, s, fg)
            else:
                p.fillRect(x, mid - half, bw, half * 2, fg)
        p.end()


class PixelMeter(QWidget):
    """Input level meter made of square segments."""

    def __init__(self, segments: int = 24, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.segments = segments
        self.level = 0.0
        self.setFixedHeight(12)
        self.setMinimumWidth(segments * 8)

    def set_level(self, level: float) -> None:
        self.level = min(1.0, math.sqrt(max(0.0, level)) * 1.15)
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        n = self.segments
        seg = (self.width() - (n - 1) * 2) / n
        lit = round(self.level * n)
        for i in range(n):
            x = int(i * (seg + 2))
            r = QRectF(x, 0, int(seg), 12)
            if i < lit:
                p.fillRect(r, QColor(theme.INK))
            else:
                p.fillRect(r, QColor(theme.RULE))
        p.end()


class PixelProgress(QWidget):
    """Determinate progress bar in square blocks."""

    def __init__(self, blocks: int = 40, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.blocks = blocks
        self.value = 0.0
        self.setFixedHeight(14)

    def set_value(self, v: float) -> None:
        self.value = max(0.0, min(1.0, v))
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        w = self.width()
        p.fillRect(0, 0, w, 14, QColor(theme.INK))
        p.fillRect(1, 1, w - 2, 12, QColor(theme.PAPER))
        inner = w - 6
        n = self.blocks
        bw = inner / n
        lit = int(self.value * n)
        for i in range(lit):
            p.fillRect(QRectF(3 + i * bw, 3, max(1.0, bw - 2), 8), QColor(theme.INK))
        p.end()


class Switch(QAbstractButton):
    """Square 1-bit toggle."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 22)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        ink, paper = QColor(theme.INK), QColor(theme.PAPER)
        on = self.isChecked()
        p.fillRect(0, 0, 40, 22, ink)
        p.fillRect(2, 2, 36, 18, ink if on else paper)
        knob_x = 22 if on else 4
        p.fillRect(knob_x, 4, 14, 14, paper if on else ink)
        if self.hasFocus():
            p.setPen(ink)
            p.drawRect(-1, -1, 41, 23)
        p.end()

    def sizeHint(self) -> QSize:
        return QSize(40, 22)


class Segmented(QWidget):
    """Joined square buttons; the selected one is inverted."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        for i, (value, label) in enumerate(options):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setProperty("value", value)
            b.setStyleSheet(
                "QPushButton { border: 1px solid #000; min-height: 34px; padding: 0 16px; font-weight: 500;"
                + ("" if i == 0 else " border-left: 0;")
                + " } QPushButton:checked { background: #000; color: #fff; }"
                " QPushButton:focus { text-decoration: underline; }"
            )
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[value] = b
        lay.addStretch(1)
        self.group.buttonClicked.connect(lambda b: self.changed.emit(b.property("value")))

    def set_value(self, value: str) -> None:
        if value in self.buttons:
            self.buttons[value].setChecked(True)

    def value(self) -> str:
        b = self.group.checkedButton()
        return b.property("value") if b else ""


class Square(QWidget):
    """A small solid square used as a status/recording indicator; can blink."""

    def __init__(self, size: int = 10, color: str = theme.INK, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.color = color
        self.visible_ = True
        self.setFixedSize(size, size)

    def set_on(self, on: bool) -> None:
        self.visible_ = on
        self.update()

    def paintEvent(self, _e) -> None:
        if not self.visible_:
            return
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(self.color))
        p.end()


def logo_pixmap(size: int, device_ratio: float = 1.0) -> QPixmap:
    from .. import config

    src = QPixmap(str(config.asset("brand/fox.png")))
    target = int(size * device_ratio)
    pm = src.scaled(target, target, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    pm.setDevicePixelRatio(device_ratio)
    return pm

