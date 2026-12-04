"""Home, History, Dictionary and Settings pages."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import audio, config, shortcut, transcriber
from .. import controller as c
from ..hotkeys import ShortcutRecorder
from ..paste import copy_text
from ..storage import Entry
from . import theme
from .widgets import KeyCap, PixelMeter, PixelProgress, Segmented, Square, Switch, icon, icon_button


def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    return lab


def day_title(d: date) -> str:
    today = date.today()
    if d == today:
        return "Today"
    if d == today - timedelta(days=1):
        return "Yesterday"
    if d.year == today.year:
        return f"{d:%A}, {d.day} {d:%B}"
    return f"{d:%A}, {d.day} {d:%B %Y}"


def confirm(parent: QWidget, title: str, text: str, ok: str) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    yes = box.addButton(ok, QMessageBox.ButtonRole.DestructiveRole)
    box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
    yes.setObjectName("primary")
    box.exec()
    return box.clickedButton() is yes


class Page(QWidget):
    """Scrollable page with a consistent margin."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.head = QWidget()
        self.head_layout = QVBoxLayout(self.head)
        self.head_layout.setContentsMargins(48, 40, 48, 0)
        self.head_layout.setSpacing(6)
        self.title = label(title, "pageTitle")
        if title:
            self.head_layout.addWidget(self.title)
        outer.addWidget(self.head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body = QWidget()
        self.body.setObjectName("content")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(48, 20, 40, 40)
        self.body_layout.setSpacing(0)
        self.scroll.setWidget(self.body)
        outer.addWidget(self.scroll, 1)


# --------------------------------------------------------------------------- rows ---
class EntryRow(QFrame):
    deleted = Signal(int)
    toggled = Signal(int, bool)

    def __init__(self, entry: Entry, *, selectable: bool = False) -> None:
        super().__init__()
        self.entry = entry
        self.selectable = selectable
        self.selected = False
        self.setObjectName("row")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor if selectable else Qt.CursorShape.ArrowCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 14, 8, 14)
        lay.setSpacing(16)
        t = label(f"{entry.created_at:%H:%M}", "rowTime")
        t.setFixedWidth(52)
        t.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        lay.addWidget(t, 0, Qt.AlignmentFlag.AlignTop)
        self.text = label(entry.text, "rowText", wrap=True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.text.setMaximumWidth(760)  # keep lines readable on wide windows
        lay.addWidget(self.text, 1)
        lay.addStretch(0)
        self.actions = QWidget()
        al = QHBoxLayout(self.actions)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(2)
        self.copy_btn = icon_button("copy", "Copy")
        self.copy_btn.clicked.connect(self._copy)
        self.del_btn = icon_button("trash", "Delete")
        self.del_btn.clicked.connect(self._delete)
        al.addWidget(self.copy_btn)
        al.addWidget(self.del_btn)
        self.actions.setFixedWidth(60)
        lay.addWidget(self.actions, 0, Qt.AlignmentFlag.AlignTop)
        self._show_actions(False)
        self._restyle(False)

    def _show_actions(self, on: bool) -> None:
        # Icons are invisible until the row is hovered (or a button has keyboard focus),
        # but the buttons stay enabled so they remain reachable with Tab.
        on = on or self.copy_btn.hasFocus() or self.del_btn.hasFocus()
        color = theme.INK if on else "#00000000"
        copied = self.copy_btn.toolTip() == "Copied"
        self.copy_btn.setIcon(icon("check" if copied else "copy", color))
        self.del_btn.setIcon(icon("trash", color))

    def _restyle(self, hover: bool) -> None:
        bg = theme.WASH if (hover or self.selected) else theme.PAPER
        bar = f"border-left: 3px solid {theme.INK};" if self.selected else "border-left: 3px solid transparent;"
        self.setStyleSheet(
            f"#row {{ background: {bg}; border-top: 1px solid {theme.RULE}; {bar} }}"
            " #rowText, #rowTime { background: transparent; }"
        )

    def enterEvent(self, e) -> None:
        self._show_actions(True)
        self._restyle(True)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self._show_actions(False)
        self._restyle(False)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        if self.selectable and e.button() == Qt.MouseButton.LeftButton and not self.text.hasSelectedText():
            self.set_selected(not self.selected)
            self.toggled.emit(self.entry.id, self.selected)
        super().mouseReleaseEvent(e)

    def set_selected(self, on: bool) -> None:
        self.selected = on
        self._restyle(self.underMouse())

    def _copy(self) -> None:
        copy_text(self.entry.text)
        self.copy_btn.setToolTip("Copied")
        self.copy_btn.setIcon(icon("check"))
        QTimer.singleShot(1200, lambda: (self.copy_btn.setToolTip("Copy"), self._show_actions(self.underMouse())))

    def _delete(self) -> None:
        if confirm(self, "Delete transcript", "Delete this transcript? This can't be undone.", "Delete"):
            self.deleted.emit(self.entry.id)


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


# --------------------------------------------------------------------------- home ---
class HomePage(Page):
    export_requested = Signal(str)  # scope

    def __init__(self, ctrl: c.Controller) -> None:
        super().__init__("")
        self.ctrl = ctrl

        self.hero = QHBoxLayout()
        self.hero.setSpacing(10)
        self.head_layout.addLayout(self.hero)
        self._build_hero()
        ctrl.shortcut_changed.connect(self._build_hero)
        ctrl.shortcut_changed.connect(self.refresh)

        status = QHBoxLayout()
        status.setSpacing(8)
        self.dot = Square(8)
        self.status = label("", "meta")
        self.stats = label("", "meta")
        status.addWidget(self.dot)
        status.addWidget(self.status)
        status.addStretch(1)
        status.addWidget(self.stats)
        self.head_layout.addSpacing(6)
        self.head_layout.addLayout(status)

        # banner for download / errors
        self.banner = QFrame()
        self.banner.setStyleSheet(f"QFrame#banner {{ border: 1px solid {theme.INK}; }}")
        self.banner.setObjectName("banner")
        bl = QVBoxLayout(self.banner)
        bl.setContentsMargins(16, 14, 16, 14)
        bl.setSpacing(10)
        self.banner_text = label("", wrap=True)
        self.banner_progress = PixelProgress()
        self.banner_meta = label("", "meta")
        self.banner_btn = QPushButton("Try again")
        self.banner_btn.setObjectName("primary")
        self.banner_btn.clicked.connect(ctrl.download_model)
        brow = QHBoxLayout()
        brow.addWidget(self.banner_meta)
        brow.addStretch(1)
        brow.addWidget(self.banner_btn)
        bl.addWidget(self.banner_text)
        bl.addWidget(self.banner_progress)
        bl.addLayout(brow)
        self.banner_wrap = QWidget()
        bw = QVBoxLayout(self.banner_wrap)
        bw.setContentsMargins(0, 18, 0, 0)
        bw.addWidget(self.banner)
        self.head_layout.addWidget(self.banner_wrap)
        self.banner_wrap.hide()

        section = QHBoxLayout()
        section.addWidget(label("Today", "sectionTitle"))
        section.addStretch(1)
        self.export_btn = QPushButton("Export today")
        self.export_btn.clicked.connect(lambda: self.export_requested.emit("today"))
        section.addWidget(self.export_btn)
        self.head_layout.addSpacing(22)
        self.head_layout.addLayout(section)

        self.list = QVBoxLayout()
        self.list.setSpacing(0)
        self.body_layout.addLayout(self.list)
        self.body_layout.addStretch(1)
        self.body_layout.setContentsMargins(36, 10, 40, 40)

        ctrl.state_changed.connect(self._on_state)
        ctrl.download_progress.connect(self._on_progress)
        ctrl.entry_added.connect(lambda _e: self.refresh())
        ctrl.entries_changed.connect(self.refresh)
        ctrl.notice.connect(self._on_notice)
        self._on_state(ctrl.state, ctrl.message)
        self.refresh()

    def _build_hero(self) -> None:
        clear_layout(self.hero)
        self.hero.addWidget(label("Hold", "pageTitle"))
        for k in shortcut.caps(self.ctrl.hotkey()):
            self.hero.addWidget(KeyCap(k, px=16))
        self.hero.addWidget(label("and talk", "pageTitle"))
        self.hero.addStretch(1)

    def refresh(self) -> None:
        clear_layout(self.list)
        entries = self.ctrl.store.entries_on(date.today())
        if not entries:
            empty = label(
                f"Nothing yet today. Put your cursor in any app, hold {self.ctrl.hotkey_label()} and start talking. "
                "Let go and the text appears.", "empty", wrap=True)
            empty.setContentsMargins(12, 18, 12, 18)
            empty.setStyleSheet(f"border-top: 1px solid {theme.RULE};")
            self.list.addWidget(empty)
        for e in entries:
            row = EntryRow(e)
            row.deleted.connect(self.ctrl.delete_entry)
            self.list.addWidget(row)
        self.export_btn.setEnabled(bool(entries))
        st = self.ctrl.store.stats()
        self.stats.setText(f"{st['words_week']:,} words this week. {st['words_total']:,} in total.")

    def _on_state(self, state: str, message: str) -> None:
        text = {
            c.READY: "Ready",
            c.RECORDING: "Recording",
            c.TRANSCRIBING: "Writing",
            c.LOADING: "Loading the speech model",
            c.DOWNLOADING: "Downloading the speech model",
            c.NO_MODEL: "Needs the speech model",
        }.get(state, state)
        self.status.setText(text)
        self.dot.set_on(True)
        if state == c.DOWNLOADING:
            self.banner_wrap.show()
            self.banner_text.setText(message)
            self.banner_progress.show()
            self.banner_progress.set_value(0)
            self.banner_meta.setText("Starting")
            self.banner_btn.hide()
        elif state == c.NO_MODEL:
            self.banner_wrap.show()
            self.banner_text.setText(message)
            self.banner_progress.hide()
            self.banner_meta.setText("")
            self.banner_btn.show()
        else:
            self.banner_wrap.hide()

    def _on_progress(self, done: int, total: int) -> None:
        if total:
            self.banner_progress.set_value(done / total)
            self.banner_meta.setText(f"{done / 1e6:,.0f} of {total / 1e6:,.0f} MB")

    def _on_notice(self, kind: str, message: str) -> None:
        if kind == "error":
            self.status.setText(message)
            QTimer.singleShot(6000, lambda: self._on_state(self.ctrl.state, self.ctrl.message))


# ------------------------------------------------------------------------ history ---
class HistoryPage(Page):
    export_requested = Signal(str)

    PAGE = 200

    def __init__(self, ctrl: c.Controller) -> None:
        super().__init__("History")
        self.ctrl = ctrl
        self.selected: set[int] = set()
        self.limit = self.PAGE

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search transcripts")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setMaximumWidth(420)
        self.search.textChanged.connect(self._on_search)
        bar.addWidget(self.search, 1)
        bar.addStretch(0)
        self.sel_label = label("", "meta")
        self.clear_sel = QPushButton("Clear selection")
        self.clear_sel.setObjectName("link")
        self.clear_sel.clicked.connect(self._clear_selection)
        self.export_btn = QPushButton("Export")
        self.export_btn.setObjectName("primary")
        self.export_btn.clicked.connect(self._export)
        bar.addWidget(self.sel_label)
        bar.addWidget(self.clear_sel)
        bar.addWidget(self.export_btn)
        self.head_layout.addSpacing(14)
        self.head_layout.addLayout(bar)
        self.head_layout.addWidget(label("Click transcripts to select them for export.", "hint"))

        self.list = QVBoxLayout()
        self.list.setSpacing(0)
        self.body_layout.addLayout(self.list)
        self.more = QPushButton("Show more")
        self.more.clicked.connect(self._more)
        self.body_layout.addSpacing(16)
        self.body_layout.addWidget(self.more, 0, Qt.AlignmentFlag.AlignLeft)
        self.body_layout.addStretch(1)
        self.body_layout.setContentsMargins(36, 10, 40, 40)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(180)
        self._debounce.timeout.connect(self.refresh)
        ctrl.entry_added.connect(lambda _e: self.refresh())
        ctrl.entries_changed.connect(self.refresh)
        self._sync_selection_ui()

    def query(self) -> str:
        return self.search.text().strip()

    def _on_search(self) -> None:
        self.limit = self.PAGE
        self._debounce.start()

    def _more(self) -> None:
        self.limit += self.PAGE
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.list)
        entries = self.ctrl.store.all_entries(self.query(), limit=self.limit + 1)
        has_more = len(entries) > self.limit
        entries = entries[: self.limit]
        if not entries:
            msg = ("No transcripts match that search." if self.query()
                   else "Your transcripts will appear here. Everything stays on this PC.")
            empty = label(msg, "empty", wrap=True)
            empty.setContentsMargins(12, 18, 12, 18)
            self.list.addWidget(empty)
        current = None
        for e in entries:
            d = e.created_at.date()
            if d != current:
                current = d
                head = label(day_title(d), "sectionTitle")
                head.setContentsMargins(12, 22 if self.list.count() else 4, 0, 8)
                self.list.addWidget(head)
            row = EntryRow(e, selectable=True)
            row.set_selected(e.id in self.selected)
            row.toggled.connect(self._toggle)
            row.deleted.connect(self._delete)
            self.list.addWidget(row)
        self.more.setVisible(has_more)
        self._sync_selection_ui()

    def _toggle(self, entry_id: int, on: bool) -> None:
        (self.selected.add if on else self.selected.discard)(entry_id)
        self._sync_selection_ui()

    def _delete(self, entry_id: int) -> None:
        self.selected.discard(entry_id)
        self.ctrl.delete_entry(entry_id)

    def _clear_selection(self) -> None:
        self.selected.clear()
        self.refresh()

    def _sync_selection_ui(self) -> None:
        n = len(self.selected)
        self.sel_label.setText(f"{n} selected" if n else "")
        self.clear_sel.setVisible(bool(n))
        self.export_btn.setText(f"Export {n} selected" if n else "Export")

    def _export(self) -> None:
        if self.selected:
            self.export_requested.emit("selected")
        elif self.query():
            self.export_requested.emit("search")
        else:
            self.export_requested.emit("all")

    def showEvent(self, e) -> None:
        self.refresh()
        super().showEvent(e)


# --------------------------------------------------------------------- dictionary ---
class DictionaryPage(Page):
    def __init__(self, ctrl: c.Controller) -> None:
        super().__init__("Dictionary")
        self.ctrl = ctrl
        self.head_layout.addWidget(label(
            "SuperFlow swaps these in after every dictation. Use it for names, brands and words it gets wrong.",
            "hint", wrap=True))

        form = QHBoxLayout()
        form.setSpacing(10)
        self.heard = QLineEdit()
        self.heard.setPlaceholderText("When I say, e.g. super flow")
        self.write = QLineEdit()
        self.write.setPlaceholderText("Write, e.g. SuperFlow")
        add = QPushButton(" Add")
        add.setObjectName("primary")
        add.setIcon(icon("plus", theme.PAPER))
        add.setIconSize(QSize(12, 12))
        add.clicked.connect(self._add)
        self.write.returnPressed.connect(self._add)
        self.heard.returnPressed.connect(lambda: self.write.setFocus())
        form.addWidget(self.heard, 1)
        form.addWidget(self.write, 1)
        form.addWidget(add)
        self.error = label("", "hint")
        self.head_layout.addSpacing(16)
        self.head_layout.addLayout(form)
        self.head_layout.addWidget(self.error)

        cols = QHBoxLayout()
        cols.setContentsMargins(12, 14, 8, 6)
        cols.setSpacing(16)
        a, b = label("When I say", "sectionTitle"), label("Write", "sectionTitle")
        cols.addWidget(a, 1)
        cols.addWidget(b, 1)
        cols.addSpacing(28)
        self.head_layout.addLayout(cols)

        self.list = QVBoxLayout()
        self.list.setSpacing(0)
        self.body_layout.addLayout(self.list)
        self.body_layout.addStretch(1)
        self.body_layout.setContentsMargins(48, 0, 40, 40)
        self.refresh()

    def _add(self) -> None:
        try:
            self.ctrl.store.set_word(self.heard.text(), self.write.text())
        except ValueError:
            self.error.setText("Fill in both boxes.")
            return
        self.error.setText("")
        self.heard.clear()
        self.write.clear()
        self.heard.setFocus()
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.list)
        words = self.ctrl.store.dictionary()
        if not words:
            empty = label("No words yet.", "empty")
            empty.setContentsMargins(12, 14, 12, 14)
            empty.setStyleSheet(f"border-top: 1px solid {theme.RULE};")
            self.list.addWidget(empty)
        for word_id, heard, write in words:
            row = QFrame()
            row.setStyleSheet(f"QFrame {{ border-top: 1px solid {theme.RULE}; }} QLabel {{ border: 0; }}")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(12, 10, 8, 10)
            rl.setSpacing(16)
            rl.addWidget(label(heard, "rowText"), 1)
            w = label(write, "rowText")
            w.setStyleSheet("font-weight: 600; border: 0; padding: 0;")
            rl.addWidget(w, 1)
            d = icon_button("trash", f"Delete {heard}")
            d.clicked.connect(lambda _=False, i=word_id: (self.ctrl.store.delete_word(i), self.refresh()))
            rl.addWidget(d)
            self.list.addWidget(row)


# ----------------------------------------------------------------------- settings ---
class SettingsPage(Page):
    check_updates = Signal()

    def __init__(self, ctrl: c.Controller) -> None:
        super().__init__("Settings")
        self.ctrl = ctrl
        s = ctrl.settings
        self.monitor = audio.LevelMonitor()
        self.meter_timer = QTimer(self)
        self.meter_timer.setInterval(50)
        self.meter_timer.timeout.connect(lambda: self.meter.set_level(self.monitor.level))

        # Microphone
        self.mic = QComboBox()
        self.mic.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mic.setMinimumContentsLength(18)
        self.mic.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.mic.currentIndexChanged.connect(self._mic_changed)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self._load_mics)
        self.meter = PixelMeter()
        mic_box = QVBoxLayout()
        mic_row = QHBoxLayout()
        mic_row.addWidget(self.mic, 1)
        mic_row.addWidget(refresh)
        mic_box.addLayout(mic_row)
        mic_box.addSpacing(8)
        mic_box.addWidget(self.meter)
        self._row("Microphone", "Talk to check the level.", mic_box)

        # Model
        self.model_desc = label("", "settingHelp", wrap=True)
        self.model_state = label("", "settingHelp")
        self.model_redownload = QPushButton("Download again")
        self.model_redownload.clicked.connect(self._redownload)
        mbox = QVBoxLayout()
        mbox.setSpacing(8)
        mbox.addWidget(self.model_desc)
        mbox.addWidget(self.model_state)
        mbox.addWidget(self.model_redownload, 0, Qt.AlignmentFlag.AlignLeft)
        self._row("Speech model", "Runs on this PC. No internet needed after the first download.", mbox)

        # Shortcut
        self.recorder: ShortcutRecorder | None = None
        self.keys_row = QHBoxLayout()
        self.keys_row.setSpacing(6)
        self.change_btn = QPushButton("Change shortcut")
        self.change_btn.clicked.connect(self._record_shortcut)
        self.reset_btn = QPushButton("Reset to Ctrl+Win")
        self.reset_btn.setObjectName("link")
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.clicked.connect(lambda: self._apply_shortcut(shortcut.DEFAULT))
        self.shortcut_msg = label("", "settingHelp", wrap=True)
        sbox = QVBoxLayout()
        sbox.setSpacing(10)
        sbox.addLayout(self.keys_row)
        brow = QHBoxLayout()
        brow.setSpacing(16)
        brow.addWidget(self.change_btn)
        brow.addWidget(self.reset_btn)
        brow.addStretch(1)
        sbox.addLayout(brow)
        sbox.addWidget(self.shortcut_msg)
        self._row("Shortcut", "Works in any app. Esc cancels while you're talking.", sbox)
        self._show_keys(self.ctrl.hotkey())
        self._sync_reset()

        # Activation
        act = Segmented([("hold", "Hold"), ("toggle", "Toggle")])
        act.set_value(s.activation)
        act.changed.connect(lambda v: self._save("activation", v))
        self._row("Hold or toggle", "Hold: talk while holding the keys. Toggle: press once to start, again to stop.", act)

        # Overlay
        ov = Segmented([("large", "Large"), ("mini", "Mini"), ("off", "Off")])
        ov.set_value(s.overlay)
        ov.changed.connect(lambda v: self._save("overlay", v))
        self._row("Recording overlay", "What you see while you talk.", ov)

        self._switch("Remove filler words", "Drops um and uh.", "remove_fillers")
        self._switch("Restore clipboard", "Puts back whatever you had copied after SuperFlow pastes.", "restore_clipboard")
        self._switch("Start in the tray", "Open hidden. SuperFlow still listens for your shortcut.", "start_minimized")

        # Data
        path = label(str(config.data_dir()), "settingHelp")
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        open_btn = QPushButton("Open folder")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(config.data_dir()))))
        dbox = QVBoxLayout()
        dbox.addWidget(path)
        dbox.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self._row("Your data", "Transcripts and settings are saved only on this PC.", dbox)

        # About
        about = QVBoxLayout()
        about.setSpacing(8)
        about.addWidget(label(f"SuperFlow {config.APP_VERSION}. Made by Hanryck Brar. Free and open source (MIT)."))
        links = QHBoxLayout()
        links.setSpacing(16)
        upd = QPushButton("Check for updates")
        upd.clicked.connect(self.check_updates.emit)
        links.addWidget(upd)
        for text, url in (("GitHub", config.GITHUB_URL), ("X", config.TWITTER_URL)):
            b = QPushButton(text)
            b.setObjectName("link")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            links.addWidget(b)
        links.addStretch(1)
        about.addLayout(links)
        self._row("About", "", about)
        self.body_layout.addStretch(1)

        ctrl.state_changed.connect(lambda *_: self._sync_model())
        ctrl.download_progress.connect(self._on_progress)
        self._load_mics()
        self._sync_model()

    # helpers
    def _row(self, title: str, help_: str, control) -> None:
        row = QFrame()
        row.setObjectName("settingRow")
        row.setStyleSheet(f"#settingRow {{ border-top: 1px solid {theme.RULE}; }}")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 18, 0, 18)
        lay.setSpacing(32)
        left = QVBoxLayout()
        left.setSpacing(4)
        left.addWidget(label(title, "settingLabel"))
        if help_:
            left.addWidget(label(help_, "settingHelp", wrap=True))
        left.addStretch(1)
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(260)
        lay.addWidget(lw, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        if isinstance(control, QWidget):
            lay.addWidget(control, 1, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        else:
            control.setContentsMargins(0, 0, 0, 0)
            w = QWidget()
            w.setLayout(control)
            w.setMaximumWidth(560)
            lay.addWidget(w, 1, Qt.AlignmentFlag.AlignTop)
        self.body_layout.addWidget(row)

    def _switch(self, title: str, help_: str, key: str) -> None:
        sw = Switch()
        sw.setChecked(bool(getattr(self.ctrl.settings, key)))
        sw.setAccessibleName(title)
        sw.toggled.connect(lambda v: self._save(key, v))
        self._row(title, help_, sw)

    def _save(self, key: str, value) -> None:
        setattr(self.ctrl.settings, key, value)
        self.ctrl.settings.save()

    # shortcut
    _recorded = Signal(object)
    _recording_keys = Signal(object)

    def _show_keys(self, keys) -> None:
        clear_layout(self.keys_row)
        caps = shortcut.caps(keys)
        if not caps:
            self.keys_row.addWidget(label("Press your keys", "settingHelp"))
        for k in caps:
            self.keys_row.addWidget(KeyCap(k, px=15))
        self.keys_row.addStretch(1)

    def _sync_reset(self) -> None:
        self.reset_btn.setVisible(self.ctrl.hotkey() != shortcut.DEFAULT)

    def _record_shortcut(self) -> None:
        if self.recorder is not None:
            return
        self.ctrl.hotkeys.paused = True
        self.change_btn.setText("Press your new shortcut")
        self.change_btn.setEnabled(False)
        self.shortcut_msg.setText("Hold two or three keys together, then let go.")
        self._show_keys(())
        if not hasattr(self, "_signals_wired"):
            self._recording_keys.connect(self._show_keys)
            self._recorded.connect(self._apply_shortcut)
            self._signals_wired = True
        self.recorder = ShortcutRecorder(self._recording_keys.emit, self._recorded.emit)
        self.recorder.start()

    def _apply_shortcut(self, keys) -> None:
        if self.recorder is not None:
            self.recorder.stop()
            self.recorder = None
        self.ctrl.hotkeys.paused = False
        self.change_btn.setText("Change shortcut")
        self.change_btn.setEnabled(True)
        error = self.ctrl.set_hotkey(keys)
        if error:
            self.shortcut_msg.setText(f"{shortcut.label(keys)} won't work. {error}")
        else:
            self.shortcut_msg.setText(f"Saved. Hold {self.ctrl.hotkey_label()} to talk.")
        self._show_keys(self.ctrl.hotkey())
        self._sync_reset()

    # microphone
    def _load_mics(self) -> None:
        self.mics = audio.list_microphones()
        self.mic.blockSignals(True)
        self.mic.clear()
        if not self.mics:
            self.mic.addItem("No microphone found")
            self.mic.setEnabled(False)
        else:
            self.mic.setEnabled(True)
            current = audio.find_microphone(self.ctrl.settings.microphone)
            for i, m in enumerate(self.mics):
                self.mic.addItem(m.name)
                self.mic.setItemData(i, m.name, Qt.ItemDataRole.ToolTipRole)
                if current and m.name == current.name:
                    self.mic.setCurrentIndex(i)
        self.mic.blockSignals(False)
        if self.isVisible():
            self._start_monitor()

    def _mic_changed(self, index: int) -> None:
        if 0 <= index < len(self.mics):
            self.ctrl.set_microphone(self.mics[index].name)
            self._start_monitor()

    def _start_monitor(self) -> None:
        if self.ctrl.recorder.active:
            return
        self.monitor.start(audio.find_microphone(self.ctrl.settings.microphone))
        self.meter_timer.start()

    def showEvent(self, e) -> None:
        self._start_monitor()
        super().showEvent(e)

    def hideEvent(self, e) -> None:
        if self.recorder is not None:
            self._apply_shortcut(self.ctrl.hotkey())  # leaving the page cancels recording
        self.meter_timer.stop()
        self.monitor.stop()
        self.meter.set_level(0)
        super().hideEvent(e)

    # model
    def _redownload(self) -> None:
        if not transcriber.is_downloaded(self.ctrl.spec):
            self.ctrl.download_model()
            return
        if confirm(self, "Download again", "Delete the downloaded speech model and download it again "
                   f"({self.ctrl.spec.size_mb} MB)? Use this if dictation stopped working.", "Download again"):
            transcriber.delete(self.ctrl.spec)
            self.ctrl.transcriber = None
            self.ctrl.prepare_model()

    def _sync_model(self) -> None:
        spec = self.ctrl.spec
        self.model_desc.setText(spec.description)
        if self.ctrl.state == c.DOWNLOADING:
            self.model_state.setText(f"Downloading, {spec.size_mb} MB")
        elif transcriber.is_downloaded(spec):
            self.model_state.setText(f"Downloaded, {spec.size_mb} MB on disk")
        else:
            self.model_state.setText(f"Not downloaded yet, {spec.size_mb} MB")
        self.model_redownload.setText("Download again" if transcriber.is_downloaded(spec) else "Download")
        self.model_redownload.setEnabled(self.ctrl.state not in (c.DOWNLOADING, c.LOADING, c.RECORDING, c.TRANSCRIBING))

    def _on_progress(self, done: int, total: int) -> None:
        if total:
            self.model_state.setText(f"Downloading, {done / 1e6:,.0f} of {total / 1e6:,.0f} MB")

