from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "SuperFlow"
APP_VERSION = "1.1.0"
GITHUB_REPO = "Hanbrar/SuperflowAI"
GITHUB_URL = f"https://github.com/{GITHUB_REPO}"
UPDATE_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
UPDATE_DOWNLOAD_URL = f"{GITHUB_URL}/releases/latest"
TWITTER_URL = "https://x.com/ItsHB17"

SAMPLE_RATE = 16000
# The dictation shortcut. SUPERFLOW_HOTKEY (e.g. "ctrl+shift+space") is a developer/testing
# override only; the product shortcut is Ctrl+Alt+Space.
HOTKEY = tuple(k.strip() for k in os.environ.get("SUPERFLOW_HOTKEY", "ctrl+alt+space").lower().split("+"))
HOTKEY_LABEL = "+".join(k.capitalize() for k in HOTKEY)


def resource_path(relative: str) -> Path:
    """Path to a bundled file, both from source and inside the PyInstaller EXE."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative
    return Path(__file__).resolve().parent.parent.parent / relative


def asset(relative: str) -> Path:
    return resource_path(f"app/assets/{relative}")


def data_dir() -> Path:
    """Transcripts and settings. Survives updates and reinstalls."""
    override = os.environ.get("SUPERFLOW_DATA_DIR")
    base = Path(override) if override else Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def models_dir() -> Path:
    """Downloaded speech models. Machine-local (not roaming) because they are large."""
    override = os.environ.get("SUPERFLOW_MODELS_DIR")
    base = Path(override) if override else Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME / "models"
    base.mkdir(parents=True, exist_ok=True)
    return base


def legacy_temp_dir() -> Path:
    """Where v1.0.x kept its temporary session PDF."""
    import tempfile

    return Path(tempfile.gettempdir()) / "SuperFlow"
