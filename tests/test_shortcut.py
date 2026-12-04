from types import SimpleNamespace

from superflow import hotkeys, shortcut


def test_parse_and_label():
    assert shortcut.parse("Win+Ctrl") == ("ctrl", "windows")
    assert shortcut.parse(["left ctrl", "right windows"]) == ("ctrl", "windows")
    assert shortcut.parse("ctrl+alt+space") == ("ctrl", "alt", "space")
    assert shortcut.label(shortcut.DEFAULT) == "Ctrl+Win"
    assert shortcut.caps("ctrl+shift+k") == ["Ctrl", "Shift", "K"]


def test_validate():
    assert shortcut.validate("ctrl+windows") == ""
    assert shortcut.validate("ctrl+alt+space") == ""
    assert shortcut.validate("windows") != ""  # single key
    assert shortcut.validate("shift+a") != ""  # would type capitals
    assert shortcut.validate("ctrl+esc") != ""
    assert shortcut.validate("ctrl+alt+shift+windows") != ""


class FakeKeys:
    def __init__(self):
        self.down = set()

    def is_pressed(self, key):
        names = shortcut.SIDES.get(key, (key,))
        return any(n in self.down for n in names)


def _listener(mode, monkeypatch):
    fake = FakeKeys()
    calls = []
    monkeypatch.setattr(hotkeys.HotkeyListener, "_is_pressed", staticmethod(fake.is_pressed))
    monkeypatch.setattr(shortcut, "mask_start_menu", lambda: calls.append("mask"))
    lst = hotkeys.HotkeyListener(
        on_start=lambda: calls.append("start"), on_stop=lambda: calls.append("stop"),
        on_cancel=lambda: calls.append("cancel"), mode=lambda: mode, keys=lambda: shortcut.DEFAULT,
    )

    def press(name):
        fake.down.add(name)
        lst._on_event(SimpleNamespace(name=name, event_type="down"))

    def release(name):
        fake.down.discard(name)
        lst._on_event(SimpleNamespace(name=name, event_type="up"))

    return lst, press, release, calls


def test_hold_ctrl_win_starts_and_stops_and_masks_start_menu(monkeypatch):
    lst, press, release, calls = _listener("hold", monkeypatch)
    press("left ctrl")
    assert calls == []
    press("left windows")
    assert calls == ["mask", "start"]
    press("left windows")  # key repeat must not restart
    release("left windows")
    assert calls == ["mask", "start", "stop"]


def test_toggle_and_escape(monkeypatch):
    lst, press, release, calls = _listener("toggle", monkeypatch)
    press("right ctrl"); press("left windows"); release("left windows"); release("right ctrl")
    lst.recording = True
    press("esc")
    assert calls == ["mask", "start", "cancel"]
    press("left ctrl"); press("left windows")
    assert calls[-1] == "stop"


def test_unrelated_keys_are_ignored(monkeypatch):
    lst, press, release, calls = _listener("hold", monkeypatch)
    press("a"); press("space"); release("space")
    assert calls == []


def test_recorder_reports_largest_combo(monkeypatch):
    monkeypatch.setattr(shortcut, "mask_start_menu", lambda: None)
    seen, done = [], []
    rec = hotkeys.ShortcutRecorder(seen.append, done.append)
    rec.stop = lambda: None
    for name in ("left ctrl", "left alt", "k"):
        rec._on_event(SimpleNamespace(name=name, event_type="down"))
    for name in ("k", "left alt", "left ctrl"):
        rec._on_event(SimpleNamespace(name=name, event_type="up"))
    assert done == [("ctrl", "alt", "k")]


def test_settings_default_is_ctrl_win(tmp_path):
    from superflow.storage import Settings

    assert Settings.load(tmp_path / "none.json").hotkey == ["ctrl", "windows"]
