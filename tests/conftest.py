import os
import sys

import pytest


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    """Never touch the real %APPDATA%\\SuperFlow during tests."""
    monkeypatch.setenv("SUPERFLOW_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SUPERFLOW_MODELS_DIR", str(tmp_path / "models"))
    yield


@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])
    from superflow.ui import theme

    theme.load_fonts()
    return app
