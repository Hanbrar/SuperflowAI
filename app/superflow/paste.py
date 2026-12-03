"""Paste text at the cursor, then put the user's clipboard back the way it was."""

from __future__ import annotations

import logging

from PySide6.QtCore import QMimeData, QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

_MODIFIERS = ("ctrl", "alt", "shift", "windows")
log = logging.getLogger("superflow.paste")


def _copy_mime(src: QMimeData | None) -> QMimeData | None:
    if src is None:
        return None
    dst = QMimeData()
    for fmt in src.formats():
        dst.setData(fmt, src.data(fmt))
    return dst


class Paster(QObject):
    finished = Signal(bool, str)  # ok, message

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._saved: QMimeData | None = None
        self._text = ""
        self._restore = True
        self._waited = 0.0

    def paste(self, text: str, restore_clipboard: bool = True) -> None:
        clipboard = QGuiApplication.clipboard()
        self._restore = restore_clipboard
        self._saved = _copy_mime(clipboard.mimeData()) if restore_clipboard else None
        self._text = text
        clipboard.setText(text)
        self._waited = 0.0
        QTimer.singleShot(40, self._send_when_keys_up)

    def _send_when_keys_up(self) -> None:
        import keyboard

        # In hold mode the user may still be lifting Ctrl/Alt. Sending Ctrl+V while Alt is
        # down would become Ctrl+Alt+V, so wait (up to 1.5 s) for the modifiers to be released.
        held = any(keyboard.is_pressed(k) for k in _MODIFIERS)
        if held and self._waited < 1.5:
            self._waited += 0.05
            QTimer.singleShot(50, self._send_when_keys_up)
            return
        log.info("sending ctrl+v after %.2fs wait (modifiers held: %s)", self._waited, held)
        try:
            keyboard.send("ctrl+v")
        except Exception as exc:
            self.finished.emit(False, f"Paste failed: {exc}. The text is on your clipboard.")
            return
        if self._restore:
            QTimer.singleShot(450, self._restore_clipboard)
        self.finished.emit(True, "Pasted")

    def _restore_clipboard(self) -> None:
        clipboard = QGuiApplication.clipboard()
        # Only restore if nothing else has replaced our text in the meantime.
        if clipboard.text() == self._text and self._saved is not None:
            clipboard.setMimeData(self._saved)
        self._saved = None


def copy_text(text: str) -> None:
    QGuiApplication.clipboard().setText(text)

