from __future__ import annotations

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from . import config
from .controller import Controller
from .storage import Settings, Store, recover_legacy_session
from .ui import theme
from .ui.main_window import MainWindow
from .ui.overlay import Overlay
from .ui.widgets import icon_image

INSTANCE_KEY = "SuperFlow-single-instance"


def _already_running() -> bool:
    """If SuperFlow is already open, ask it to show its window and exit this copy."""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_KEY)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        return True
    return False


def _arrow_png() -> str:
    path = config.data_dir() / "cache" / "arrow-down.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    icon_image("arrow-down", theme.INK, 2).save(str(path))
    return path.as_posix()


def _setup_logging() -> None:
    import logging
    from logging.handlers import RotatingFileHandler

    handler = RotatingFileHandler(config.data_dir() / "superflow.log", maxBytes=1_000_000, backupCount=1,
                                  encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger("superflow")
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    root.info("SuperFlow %s starting", config.APP_VERSION)


def main() -> int:
    _setup_logging()
    if sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Hanbrar.SuperFlow")
        except Exception:
            pass
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("SuperFlow")
    app.setApplicationVersion(config.APP_VERSION)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(QIcon(str(config.asset("brand/fox-128.png"))))

    if _already_running():
        return 0
    server = QLocalServer()
    QLocalServer.removeServer(INSTANCE_KEY)
    server.listen(INSTANCE_KEY)

    theme.load_fonts()
    app.setFont(theme.ui_font(14))
    app.setStyleSheet(theme.stylesheet(_arrow_png()))

    recover_legacy_session()
    store = Store()
    settings = Settings.load()
    ctrl = Controller(store, settings)
    overlay = Overlay(ctrl)
    window = MainWindow(ctrl)

    def on_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.readyRead.connect(lambda: (conn.readAll(), window.bring_to_front()))

    server.newConnection.connect(on_connection)

    if not settings.start_minimized or "--show" in sys.argv:
        window.show()
    ctrl.start()
    code = app.exec()
    ctrl.shutdown()
    store.close()
    _ = overlay
    return code
