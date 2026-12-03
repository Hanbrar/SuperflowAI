"""Global Ctrl+Alt+Space hotkey (hold or toggle) and Esc, via the `keyboard` library.

Callbacks run on the keyboard hook thread; the controller turns them into Qt signals.
"""

from __future__ import annotations

from typing import Callable

from .config import HOTKEY

_SIDES = {"ctrl": ("ctrl", "left ctrl", "right ctrl"), "alt": ("alt", "left alt", "right alt", "alt gr"),
          "shift": ("shift", "left shift", "right shift"), "windows": ("windows", "left windows", "right windows")}
_COMBO_KEYS = {name for key in HOTKEY for name in _SIDES.get(key, (key,))}


class HotkeyListener:
    def __init__(
        self,
        *,
        on_start: Callable[[], None],
        on_stop: Callable[[], None],
        on_cancel: Callable[[], None],
        mode: Callable[[], str],
    ) -> None:
        self.on_start = on_start
        self.on_stop = on_stop
        self.on_cancel = on_cancel
        self.mode = mode
        self.paused = False
        self.recording = False
        self._combo_down = False
        self._hook = None

    def start(self) -> None:
        import keyboard

        self._hook = keyboard.hook(self._on_event)

    def stop(self) -> None:
        if self._hook is None:
            return
        import keyboard

        try:
            keyboard.unhook(self._hook)
        except Exception:
            pass
        self._hook = None

    @staticmethod
    def _combo_pressed() -> bool:
        import keyboard

        return all(keyboard.is_pressed(k) for k in HOTKEY)

    def _on_event(self, event) -> None:
        if self.paused:
            return
        name = (event.name or "").lower()
        if name in {"esc", "escape"} and event.event_type == "down":
            if self.recording:
                self.on_cancel()
            return
        if name not in _COMBO_KEYS:
            return

        down = self._combo_pressed()
        if down and not self._combo_down:
            self._combo_down = True
            if self.mode() == "toggle":
                (self.on_stop if self.recording else self.on_start)()
            else:
                self.on_start()
        elif not down and self._combo_down:
            self._combo_down = False
            if self.mode() != "toggle":
                self.on_stop()
