"""The dictation shortcut: parsing, labels and validation. Default: Ctrl+Windows."""

from __future__ import annotations

import sys

DEFAULT: tuple[str, ...] = ("ctrl", "windows")
MODIFIERS = ("ctrl", "alt", "shift", "windows")

_GENERIC = {
    "left ctrl": "ctrl", "right ctrl": "ctrl", "control": "ctrl",
    "left alt": "alt", "right alt": "alt", "alt gr": "alt",
    "left shift": "shift", "right shift": "shift",
    "left windows": "windows", "right windows": "windows", "win": "windows", "cmd": "windows",
}
_LABELS = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "windows": "Win", "space": "Space", "esc": "Esc"}

# All names the keyboard library may report for each generic key (left/right variants).
SIDES = {
    "ctrl": ("ctrl", "left ctrl", "right ctrl"),
    "alt": ("alt", "left alt", "right alt", "alt gr"),
    "shift": ("shift", "left shift", "right shift"),
    "windows": ("windows", "left windows", "right windows"),
}


def normalize(name: str) -> str:
    name = (name or "").strip().lower()
    return _GENERIC.get(name, name)


def parse(value) -> tuple[str, ...]:
    """'ctrl+windows' or ['Ctrl', 'Win'] -> ('ctrl', 'windows'), modifiers first in a fixed order."""
    if isinstance(value, str):
        value = value.split("+")
    keys = []
    for k in value or ():
        k = normalize(k)
        if k and k not in keys:
            keys.append(k)
    mods = [m for m in MODIFIERS if m in keys]
    rest = [k for k in keys if k not in MODIFIERS]
    return tuple(mods + rest)


def label(keys) -> str:
    return "+".join(caps(keys))


def caps(keys) -> list[str]:
    return [_LABELS.get(k, k.upper() if len(k) == 1 else k.title()) for k in parse(keys)]


def validate(keys) -> str:
    """Empty string if the shortcut is usable, otherwise a message saying why not."""
    keys = parse(keys)
    if len(keys) < 2:
        return "Use at least two keys, for example Ctrl+Win."
    if len(keys) > 3:
        return "Use at most three keys."
    if not any(k in ("ctrl", "alt", "windows") for k in keys):
        return "Include Ctrl, Alt or Win so the shortcut doesn't type letters."
    if "esc" in keys:
        return "Esc is used to cancel a recording. Pick another key."
    return ""


def mask_start_menu() -> None:
    """Holding Win and letting go opens the Start menu unless another key was pressed in
    between. Send an unassigned virtual key (0xE8, the same trick AutoHotkey uses) so it doesn't."""
    if sys.platform != "win32":
        return
    import ctypes

    keybd_event = ctypes.windll.user32.keybd_event
    keybd_event(0xE8, 0, 0, 0)
    keybd_event(0xE8, 0, 2, 0)  # KEYEVENTF_KEYUP
