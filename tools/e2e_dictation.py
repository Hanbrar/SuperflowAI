"""End-to-end check: real global hotkey -> recording -> model -> paste.

    python tools/e2e_dictation.py <wav> [<wav> ...] [--exe dist/SuperFlow.exe] [--mode hold|toggle]

Starts SuperFlow with a throwaway data folder and SUPERFLOW_FAKE_MIC=<wav> (the WAV is streamed
in real time as if it were the microphone). Opens a TEST-OWNED text box (tools/e2e_target.py),
never one of the user's apps. Keys are only sent while that box is the foreground window.
Then it presses Ctrl+Alt+Space, releases, and reads what was pasted.
Also checks that the clipboard is restored and the transcript was saved.
"""

from __future__ import annotations

import ctypes
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET_TITLE = "SuperFlow E2E target"
user32 = ctypes.windll.user32


def foreground_title() -> str:
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def clipboard_text() -> str:
    k = ctypes.windll.kernel32
    k.GlobalLock.restype = ctypes.c_void_p
    user32.GetClipboardData.restype = ctypes.c_void_p
    for _ in range(40):
        if user32.OpenClipboard(0):
            break
        time.sleep(0.05)
    try:
        h = user32.GetClipboardData(13)  # CF_UNICODETEXT
        if not h:
            return ""
        p = k.GlobalLock(ctypes.c_void_p(h))
        text = ctypes.wstring_at(p)
        k.GlobalUnlock(ctypes.c_void_p(h))
        return text
    finally:
        user32.CloseClipboard()


def set_clipboard(text: str) -> None:
    subprocess.run(["powershell", "-NoProfile", "-Command", f"Set-Clipboard -Value '{text}'"], check=True)


def focus_target() -> bool:
    from pywinauto import Desktop

    for _ in range(40):
        try:
            Desktop(backend="win32").window(title=TARGET_TITLE).set_focus()
        except Exception:
            pass
        time.sleep(0.15)
        if foreground_title() == TARGET_TITLE:
            return True
    return False


def wait_ready(data: Path, timeout: float = 90) -> bool:
    """The app saves settings.json at start; then give the model time to load."""
    end = time.time() + timeout
    while time.time() < end:
        if (data / "history.sqlite3").exists():
            break
        time.sleep(0.5)
    time.sleep(18)  # Parakeet loads in ~12-16 s on this laptop
    return True


def main() -> int:
    import keyboard
    import soundfile as sf

    args = sys.argv[1:]
    hotkey = os.environ.get("SUPERFLOW_HOTKEY", "ctrl+alt+space").split("+")
    exe = None
    mode = "hold"
    if "--exe" in args:
        i = args.index("--exe")
        exe = Path(args[i + 1]).resolve()
        args = args[:i] + args[i + 2:]
    if "--mode" in args:
        i = args.index("--mode")
        mode = args[i + 1]
        args = args[:i] + args[i + 2:]
    wavs = [Path(a).resolve() for a in args]

    work = Path(tempfile.mkdtemp(prefix="superflow-e2e-"))
    data = work / "data"
    data.mkdir()
    (data / "settings.json").write_text(json.dumps({"activation": mode, "overlay": "large"}), encoding="utf-8")
    out_file = work / "target.txt"
    target = subprocess.Popen([sys.executable, str(ROOT / "tools" / "e2e_target.py"), str(out_file), TARGET_TITLE])

    results = []
    app_proc = None
    try:
        for n, wav in enumerate(wavs):
            seconds = sf.info(str(wav)).duration
            env = {**os.environ, "SUPERFLOW_DATA_DIR": str(data), "SUPERFLOW_FAKE_MIC": str(wav)}
            cmd = [str(exe)] if exe else [sys.executable, str(ROOT / "app" / "main.py")]
            started = time.time()
            app_proc = subprocess.Popen(cmd, env=env)  # starts hidden? no: window shows; we refocus target
            wait_ready(data)
            startup = time.time() - started

            set_clipboard("ORIGINAL CLIPBOARD")
            before = out_file.read_text(encoding="utf-8") if out_file.exists() else ""
            if not focus_target():
                print("ABORT: could not focus the test text box; no keys were sent.")
                return 2
            # safety: never send keys anywhere else
            assert foreground_title() == TARGET_TITLE

            for k in hotkey:
                keyboard.press(k)
            time.sleep(1.0)
            fg_during = foreground_title()
            if mode == "toggle":
                for k in reversed(hotkey):
                    keyboard.release(k)
                time.sleep(seconds + 0.4)
                assert foreground_title() == TARGET_TITLE
                for k in hotkey:
                    keyboard.press(k)
                for k in reversed(hotkey):
                    keyboard.release(k)
            else:
                time.sleep(seconds - 0.6)
                for k in reversed(hotkey):
                    keyboard.release(k)
            released = time.time()

            pasted = ""
            fg_log = []
            for _ in range(80):
                time.sleep(0.1)
                fg = foreground_title()
                if not fg_log or fg_log[-1] != fg:
                    fg_log.append(fg)
                now = out_file.read_text(encoding="utf-8") if out_file.exists() else ""
                if len(now) > len(before):
                    pasted = now[len(before):]
                    break
            latency = time.time() - released
            time.sleep(1.2)
            restored = clipboard_text()
            saved = []
            db = data / "history.sqlite3"
            if db.exists():
                con = sqlite3.connect(db)
                saved = [r[0] for r in con.execute("SELECT text FROM entries ORDER BY id")]
                con.close()
            results.append({
                "clip": wav.name, "seconds": round(seconds, 1), "startup_s": round(startup, 1),
                "release_to_text_s": round(latency, 2), "pasted": pasted,
                "clipboard_restored": restored == "ORIGINAL CLIPBOARD", "saved_entries": len(saved),
                "foreground_after_release": fg_log, "foreground_during": fg_during,
            })
            app_proc.terminate()
            app_proc.wait(10)
            app_proc = None
    finally:
        if app_proc is not None:
            app_proc.terminate()
        target.terminate()

    for r in results:
        print(json.dumps(r, ensure_ascii=False))
    ok = all(r["pasted"].strip() and r["clipboard_restored"] for r in results)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
