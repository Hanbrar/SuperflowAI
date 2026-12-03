"""Render every app screen and overlay state to PNG for design review.

    python tools/screenshots.py <out_dir>

Uses a throwaway data folder with sample transcripts; never touches real data.
No hotkeys are registered and no model is loaded.
"""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
tmp = Path(tempfile.mkdtemp(prefix="superflow-shots-"))
os.environ["SUPERFLOW_DATA_DIR"] = str(tmp / "data")
os.environ["SUPERFLOW_MODELS_DIR"] = str(tmp / "models")
os.environ.setdefault("QT_SCALE_FACTOR", "1.5")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SAMPLES = [
    (0, 9, 12, "Can you send me the final version of the deck before the call? I want to go through the pricing slide once more."),
    (0, 9, 40, "Rename the variable to user count and add a test for the empty list case."),
    (0, 11, 5, "Thanks for the quick turnaround. The new build fixed the crash on startup, so we're good to ship it."),
    (0, 13, 22, "Reminder to book the flight for the conference and ask Priya if she wants to share a cab from the airport."),
    (0, 14, 2, "Let's keep the onboarding to three steps: pick a microphone, try the hotkey, and you're done."),
    (1, 17, 48, "Push the fix to main and tag the release once CI is green."),
    (1, 16, 30, "I think the waveform should react a bit faster when you start talking."),
    (3, 10, 15, "Draft a short note to the team about the new export options. PDF, text, Markdown and JSON."),
]


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    from superflow import controller as c
    from superflow.app import _arrow_png
    from superflow.storage import Settings, Store
    from superflow.ui import theme
    from superflow.ui.export_dialog import ExportDialog
    from superflow.ui.main_window import MainWindow
    from superflow.ui.overlay import Overlay

    app = QApplication(sys.argv[:1])
    theme.load_fonts()
    app.setFont(theme.ui_font(14))
    app.setStyleSheet(theme.stylesheet(_arrow_png()))

    store = Store()
    now = datetime.now().replace(second=0, microsecond=0)
    for days, h, m, text in SAMPLES:
        store.add_entry(text, created_at=(now - timedelta(days=days)).replace(hour=h, minute=m), audio_seconds=6)
    for heard, write in (("super flow", "SuperFlow"), ("get hub", "GitHub"), ("pree ya", "Priya")):
        store.set_word(heard, write)
    settings = Settings.load()
    ctrl = c.Controller(store, settings)
    ctrl.hotkeys.start = lambda: None  # no global hooks while taking screenshots
    win = MainWindow(ctrl)
    win.tray.hide()
    win.resize(1100, 720)
    win.show()


    def shot(name: str, widget=None) -> None:
        import time as _t

        for _ in range(5):
            app.processEvents()
            _t.sleep(0.03)
        (widget or win).grab().save(str(out / f"{name}.png"))

    def state(s: str, msg: str = "") -> None:
        ctrl._set_state(s, msg)

    def run() -> None:
        state(c.READY)
        win.go(0)
        shot("01-home-ready")
        state(c.DOWNLOADING, "Downloading the speech model (662 MB). This happens once.")
        ctrl.download_progress.emit(287_000_000, 662_000_000)
        shot("02-home-downloading")
        state(c.NO_MODEL, "The speech model didn't download. Check your connection, then try again.")
        shot("03-home-error")
        state(c.READY)
        win.go(1)
        shot("04-history")
        win.history.selected = {1, 2}
        win.history.refresh()
        shot("05-history-selected")
        win.go(2)
        shot("06-dictionary")
        win.go(3)
        shot("07-settings")
        win.settings_page.scroll.verticalScrollBar().setValue(10_000)
        shot("08-settings-bottom")
        win.go(0)

        dlg = ExportDialog(store, win, scope="today", selected=[1, 2])
        dlg.show()
        shot("09-export", dlg)
        dlg.close()

        # empty states
        empty_store = Store(tmp / "empty.sqlite3")
        ctrl.store = empty_store
        win.home.refresh()
        shot("10-home-empty")
        ctrl.store = store
        win.home.refresh()

        # overlays
        for view in ("large", "mini"):
            settings.overlay = view
            ov = Overlay(ctrl)
            ov.view = view
            ov._build()
            ov._started = __import__("time").monotonic() - 4
            ov._set_mode("recording")
            import math

            for i in range(ov.wave.bars):
                ov.wave.push(0.25 + 0.2 * math.sin(i / 3.0) ** 2)
            ov._on_tick()
            ov.timer_label.setText("0:04")
            shot(f"11-overlay-{view}-recording", ov)
            ov._set_mode("transcribing")
            shot(f"12-overlay-{view}-writing", ov)
            ov._set_mode("ok", "Pasted")
            shot(f"13-overlay-{view}-pasted", ov)
            ov._set_mode("error", "Didn't hear anything. Check the microphone in Settings.")
            shot(f"14-overlay-{view}-error", ov)
        app.quit()

    QTimer.singleShot(300, run)
    app.exec()
    print("saved to", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".bench" / "shots")
