from __future__ import annotations

import threading

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import config, updates
from .. import controller as c
from . import theme
from .export_dialog import ExportDialog, reveal
from .pages import DictionaryPage, HistoryPage, HomePage, SettingsPage
from .widgets import icon_image, logo_pixmap


def nav_icon(name: str) -> QIcon:
    ic = QIcon()
    for scale in (1, 2, 3):
        ic.addPixmap(QPixmap.fromImage(icon_image(name, theme.INK, scale)), QIcon.Mode.Normal, QIcon.State.Off)
        ic.addPixmap(QPixmap.fromImage(icon_image(name, theme.PAPER, scale)), QIcon.Mode.Normal, QIcon.State.On)
    return ic


class MainWindow(QMainWindow):
    _update_result = Signal(object, bool)

    def __init__(self, ctrl: c.Controller) -> None:
        super().__init__()
        self.ctrl = ctrl
        self.quitting = False
        self.setWindowTitle("SuperFlow")
        self.setWindowIcon(QIcon(str(config.asset("brand/fox-128.png"))))
        self.resize(1000, 680)
        self.setMinimumSize(820, 560)

        root = QWidget()
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._sidebar())
        self.stack = QStackedWidget()
        self.home = HomePage(ctrl)
        self.history = HistoryPage(ctrl)
        self.dictionary = DictionaryPage(ctrl)
        self.settings_page = SettingsPage(ctrl)
        for page in (self.home, self.history, self.dictionary, self.settings_page):
            self.stack.addWidget(page)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        # toast at the bottom of the content area
        self.toast = QLabel(self.stack)
        self.toast.setStyleSheet(f"background: {theme.INK}; color: {theme.PAPER}; padding: 10px 14px;")
        self.toast.hide()
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.toast.hide)

        self.home.export_requested.connect(self.open_export)
        self.history.export_requested.connect(self.open_export)
        self.settings_page.check_updates.connect(lambda: self.check_updates(user=True))
        self._update_result.connect(self._on_update_result)
        ctrl.shortcut_changed.connect(lambda: self._tray_tip())
        self._tray()
        self.go(0)
        QTimer.singleShot(2500, lambda: self.check_updates(user=False))

    # -- sidebar --------------------------------------------------------------------
    def _sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(220)
        v = QVBoxLayout(side)
        v.setContentsMargins(16, 22, 16, 18)
        v.setSpacing(2)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(40, self.devicePixelRatioF() or 1.0))
        logo.setFixedSize(44, 40)
        logo.setAccessibleName("SuperFlow logo")
        word = QLabel("SuperFlow")
        word.setObjectName("wordmark")
        brand.addWidget(logo)
        brand.addWidget(word)
        brand.addStretch(1)
        v.addLayout(brand)
        v.addSpacing(26)

        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        for i, (name, text) in enumerate(
            (("home", "Home"), ("history", "History"), ("dictionary", "Dictionary"), ("settings", "Settings"))
        ):
            b = QPushButton(f"  {text}")
            b.setObjectName("navButton")
            b.setCheckable(True)
            b.setIcon(nav_icon(name))
            b.setIconSize(QSize(12, 12))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav.addButton(b, i)
            v.addWidget(b)
        self.nav.idClicked.connect(self.go)
        v.addStretch(1)

        meta = QLabel(f"Version {config.APP_VERSION}")
        meta.setObjectName("meta")
        v.addWidget(meta)
        gh = QPushButton("GitHub")
        gh.setObjectName("link")
        gh.setCursor(Qt.CursorShape.PointingHandCursor)
        gh.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(config.GITHUB_URL)))
        v.addWidget(gh, 0, Qt.AlignmentFlag.AlignLeft)
        return side

    def go(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.nav.button(index).setChecked(True)

    # -- toast ----------------------------------------------------------------------
    def show_toast(self, text: str, ms: int = 3500) -> None:
        self.toast.setText(text)
        self.toast.adjustSize()
        self.toast.move(48, self.stack.height() - self.toast.height() - 24)
        self.toast.show()
        self.toast.raise_()
        self.toast_timer.start(ms)

    # -- export ---------------------------------------------------------------------
    def open_export(self, scope: str) -> None:
        dlg = ExportDialog(
            self.ctrl.store, self, scope=scope,
            selected=sorted(self.history.selected), query=self.history.query(),
        )
        if dlg.exec() and dlg.saved_to:
            self.show_toast(f"Exported to {dlg.saved_to.name}")
            reveal(dlg.saved_to)

    # -- updates --------------------------------------------------------------------
    def check_updates(self, user: bool) -> None:
        if user:
            self.show_toast("Checking for updates")
        threading.Thread(target=lambda: self._update_result.emit(updates.check(), user), daemon=True).start()

    def _on_update_result(self, result: updates.UpdateResult, user: bool) -> None:
        if result.error:
            if user:
                self.show_toast(f"Couldn't check for updates. {result.error}")
            return
        if result.available:
            box = QMessageBox(self)
            box.setWindowTitle("Update available")
            box.setText(f"SuperFlow {result.latest} is available. You have {config.APP_VERSION}.")
            get = box.addButton("Open download page", QMessageBox.ButtonRole.AcceptRole)
            get.setObjectName("primary")
            box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is get:
                QDesktopServices.openUrl(QUrl(config.UPDATE_DOWNLOAD_URL))
        elif user:
            self.show_toast(f"You're on the latest version ({config.APP_VERSION}).")

    # -- tray -----------------------------------------------------------------------
    def _tray(self) -> None:
        self.tray = QSystemTrayIcon(QIcon(str(config.asset("brand/fox-64.png"))), self)
        self._tray_tip()
        menu = QMenu()
        open_ = QAction("Open SuperFlow", menu)
        open_.triggered.connect(self.bring_to_front)
        self.pause = QAction("Pause the shortcut", menu)
        self.pause.setCheckable(True)
        self.pause.toggled.connect(self._pause)
        quit_ = QAction("Quit SuperFlow", menu)
        quit_.triggered.connect(self.quit)
        menu.addAction(open_)
        menu.addAction(self.pause)
        menu.addSeparator()
        menu.addAction(quit_)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.bring_to_front() if reason == QSystemTrayIcon.ActivationReason.Trigger else None
        )
        self.tray.show()

    def _pause(self, on: bool) -> None:
        self.ctrl.hotkeys.paused = on
        self._tray_tip()

    def _tray_tip(self) -> None:
        paused = self.ctrl.hotkeys.paused
        self.tray.setToolTip("SuperFlow is paused." if paused else f"SuperFlow. Hold {self.ctrl.hotkey_label()} to dictate.")

    def bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit(self) -> None:
        self.quitting = True
        self.close()

    def closeEvent(self, e) -> None:
        if self.quitting:
            self.ctrl.shutdown()
            self.tray.hide()
            e.accept()
            from PySide6.QtWidgets import QApplication

            QApplication.quit()
            return
        e.ignore()
        self.hide()
        if not self.ctrl.settings.tray_notice_shown:
            self.tray.showMessage(
                "SuperFlow is still running",
                f"{self.ctrl.hotkey_label()} works from any app. Quit from the tray icon.",
                QSystemTrayIcon.MessageIcon.Information, 5000,
            )
            self.ctrl.settings.tray_notice_shown = True
            self.ctrl.settings.save()
