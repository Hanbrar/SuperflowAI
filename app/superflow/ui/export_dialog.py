from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import export
from ..storage import Entry, Store
from .widgets import Segmented


class ExportDialog(QDialog):
    def __init__(self, store: Store, parent=None, *, scope: str = "today", selected: list[int] | None = None,
                 query: str = "") -> None:
        super().__init__(parent)
        self.store = store
        self.selected = selected or []
        self.query = query
        self.saved_to: Path | None = None
        self.setWindowTitle("Export transcripts")
        self.setMinimumWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(10)
        title = QLabel("Export transcripts")
        title.setObjectName("pageTitle")
        title.setStyleSheet("font-size: 22px;")
        lay.addWidget(title)

        lay.addSpacing(8)
        lay.addWidget(self._label("Which transcripts"))
        scopes = [("today", "Today"), ("week", "Last 7 days"), ("all", "Everything")]
        if self.selected:
            scopes.insert(0, ("selected", f"Selected ({len(self.selected)})"))
        if self.query:
            scopes.insert(0, ("search", "Search results"))
        self.scope = Segmented(scopes)
        self.scope.set_value(scope if scope in dict(scopes) else scopes[0][0])
        self.scope.changed.connect(lambda _v: self._update_count())
        lay.addWidget(self.scope)

        lay.addSpacing(8)
        lay.addWidget(self._label("Format"))
        self.fmt = Segmented([(k, v[0]) for k, v in export.FORMATS.items()])
        self.fmt.set_value("pdf")
        lay.addWidget(self.fmt)

        self.count = QLabel("")
        self.count.setObjectName("meta")
        lay.addSpacing(4)
        lay.addWidget(self.count)

        lay.addSpacing(12)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.go = QPushButton("Export")
        self.go.setObjectName("primary")
        self.go.setDefault(True)
        self.go.clicked.connect(self._export)
        buttons.addWidget(cancel)
        buttons.addWidget(self.go)
        lay.addLayout(buttons)
        self._update_count()

    @staticmethod
    def _label(text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("settingLabel")
        return lab

    def entries(self) -> list[Entry]:
        scope = self.scope.value()
        if scope == "selected":
            return self.store.entries_by_ids(self.selected)
        if scope == "search":
            return self.store.all_entries(self.query)
        if scope == "today":
            return self.store.entries_on(date.today())
        if scope == "week":
            start = datetime.combine(date.today() - timedelta(days=6), datetime.min.time())
            return self.store.entries_between(start, datetime.now() + timedelta(seconds=1))
        return self.store.all_entries()

    def _update_count(self) -> None:
        n = len(self.entries())
        self.count.setText(f"{n} transcript{'s' if n != 1 else ''}" if n else "Nothing to export in this range.")
        self.go.setEnabled(n > 0)

    def _export(self) -> None:
        fmt = self.fmt.value()
        _name, filt = export.FORMATS[fmt]
        start = str(Path.home() / "Documents" / export.default_filename(fmt))
        path, _ = QFileDialog.getSaveFileName(self, "Export transcripts", start, filt)
        if not path:
            return
        if not path.lower().endswith("." + fmt):
            path += "." + fmt
        try:
            self.saved_to = export.export(self.entries(), Path(path), fmt)
        except Exception as exc:
            self.count.setText(f"Export failed: {exc}")
            return
        self.accept()


def reveal(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

