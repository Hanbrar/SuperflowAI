"""Screenshots of the built EXE on the real desktop, cropped to SuperFlow's own windows only.

    python tools/desktop_screenshots.py dist/SuperFlow.exe <out_dir> <clip.wav>

Uses a throwaway data folder seeded with sample transcripts and a fake microphone.
Keys are only sent while the test-owned text box (tools/e2e_target.py) is focused.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "tools"))

import e2e_dictation as e  # noqa: E402


def window_rects(exe_name: str = "SuperFlow.exe") -> list[tuple[str, tuple[int, int, int, int], int]]:
    """Visible top-level windows that belong to SuperFlow processes."""
    import ctypes
    from ctypes import wintypes

    import psutil

    pids = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == exe_name.lower()}
    user32 = ctypes.windll.user32
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            if r.right - r.left > 50 and r.bottom - r.top > 20:
                out.append((buf.value, (r.left, r.top, r.right, r.bottom), int(hwnd)))
        return True

    user32.EnumWindows(cb, 0)
    return out


def grab(rect, path: Path) -> None:
    from PIL import ImageGrab

    ImageGrab.grab(bbox=rect, all_screens=True).save(path)


def main() -> None:
    import keyboard
    import soundfile as sf
    from pywinauto import Desktop

    exe, out, clip = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="superflow-shots-"))
    data = work / "data"
    data.mkdir()
    os.environ["SUPERFLOW_DATA_DIR"] = str(data)
    from superflow.storage import Store

    s = Store(data / "history.sqlite3")
    now = datetime.now().replace(second=0, microsecond=0)
    for days, h, m, text in [
        (0, 9, 12, "Can you send me the final version of the deck before the call? I want to go through the pricing slide once more."),
        (0, 11, 5, "Thanks for the quick turnaround. The new build fixed the crash on startup, so we're good to ship it."),
        (0, 13, 22, "Reminder to book the flight for the conference and ask Priya if she wants to share a cab from the airport."),
        (1, 17, 48, "Push the fix to main and tag the release once CI is green."),
    ]:
        s.add_entry(text, created_at=(now - timedelta(days=days)).replace(hour=h, minute=m))
    s.close()

    hotkey = os.environ.get("SUPERFLOW_HOTKEY", "ctrl+alt+space").split("+")
    target = subprocess.Popen([sys.executable, str(ROOT / "tools" / "e2e_target.py"), str(work / "t.txt"), e.TARGET_TITLE])
    for view in ("large", "mini"):
        (data / "settings.json").write_text(json.dumps({"overlay": view}), encoding="utf-8")
        since = e.log_lines(data)
        app = subprocess.Popen([str(exe)], env={**os.environ, "SUPERFLOW_FAKE_MIC": str(clip)})
        assert e.wait_ready(data, since), "app did not become ready"
        if view == "large":
            main = Desktop(backend="win32").window(title="SuperFlow", class_name_re="Qt.*")
            main.set_focus()
            time.sleep(1.0)
            r = main.rectangle()
            grab((r.left, r.top, r.right, r.bottom), out / "exe-main-window.png")
        assert e.focus_target(), "could not focus the test box"
        before = {h for _, _, h in window_rects()}
        for k in hotkey:
            keyboard.press(k)
        time.sleep(2.2)
        new = [(t, r) for t, r, h in window_rects() if h not in before]
        if new:
            grab(new[0][1], out / f"exe-overlay-{view}-recording.png")
        time.sleep(max(0.5, sf.info(str(clip)).duration - 2.0))
        for k in reversed(hotkey):
            keyboard.release(k)
        time.sleep(0.45)
        if new:
            grab(new[0][1], out / f"exe-overlay-{view}-after.png")
        time.sleep(1.5)
        e.kill_tree(app)
    target.terminate()
    print("pasted:", (work / "t.txt").read_text(encoding="utf-8") if (work / "t.txt").exists() else "")
    print("saved to", out)


if __name__ == "__main__":
    main()
