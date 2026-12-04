"""Global dictation shortcut (hold or toggle, default Ctrl+Windows) and Esc, via `keyboard`.

Callbacks run on the keyboard hook thread; the controller turns them into Qt signals.
"""

from __future__ import annotations

from typing import Callable

from . import shortcut


class HotkeyListener:
    def __init__(
        self,
        *,
        on_start: Callable[[], None],
        on_stop: Callable[[], None],
        on_cancel: Callable[[], None],
        mode: Callable[[], str],
        keys: Callable[[], tuple[str, ...]],
    ) -> None:
        self.on_start = on_start
        self.on_stop = on_stop
        self.on_cancel = on_cancel
        self.mode = mode
        self.keys = keys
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
    def _is_pressed(key: str) -> bool:
        import keyboard

        return keyboard.is_pressed(key)

    def _on_event(self, event) -> None:
        if self.paused:
            self._combo_down = False
            return
        name = (event.name or "").lower()
        if name in {"esc", "escape"} and event.event_type == "down":
            if self.recording:
                self.on_cancel()
            return
        keys = self.keys()
        watched = {n for k in keys for n in shortcut.SIDES.get(k, (k,))}
        if name not in watched:
            return

        down = all(self._is_pressed(k) for k in keys)
        if down and not self._combo_down:
            self._combo_down = True
            if "windows" in keys:
                shortcut.mask_start_menu()
            if self.mode() == "toggle":
                (self.on_stop if self.recording else self.on_start)()
            else:
                self.on_start()
        elif not down and self._combo_down:
            self._combo_down = False
            if self.mode() != "toggle":
                self.on_stop()


class ShortcutRecorder:
    """Records a new shortcut: tracks keys held down; when all are released, reports the
    largest combination that was held at once."""

    def __init__(self, on_change: Callable[[tuple[str, ...]], None], on_done: Callable[[tuple[str, ...]], None]):
        self.on_change = on_change
        self.on_done = on_done
        self._held: list[str] = []
        self._best: tuple[str, ...] = ()
        self._masked = False
        self._hook = None

    def start(self) -> None:
        import keyboard

        self._hook = keyboard.hook(self._on_event)

    def stop(self) -> None:
        if self._hook is not None:
            import keyboard

            try:
                keyboard.unhook(self._hook)
            except Exception:
                pass
            self._hook = None

    def _on_event(self, event) -> None:
        key = shortcut.normalize(event.name or "")
        if not key:
            return
        if event.event_type == "down":
            if key not in self._held:
                self._held.append(key)
            if "windows" in self._held and len(self._held) >= 2 and not self._masked:
                shortcut.mask_start_menu()
                self._masked = True
            current = shortcut.parse(self._held)
            if len(current) >= len(self._best):
                self._best = current
            self.on_change(current)
        else:
            if key in self._held:
                self._held.remove(key)
            if not self._held and self._best:
                result, self._best, self._masked = self._best, (), False
                self.stop()
                self.on_done(result)
