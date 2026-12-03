"""A throwaway text box for end-to-end paste tests. Writes its contents to a file on every change.

    python tools/e2e_target.py <out.txt> [title]
"""

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QPlainTextEdit

out = Path(sys.argv[1])
title = sys.argv[2] if len(sys.argv) > 2 else "SuperFlow E2E target"
app = QApplication(sys.argv[:1])
box = QPlainTextEdit()
box.setWindowTitle(title)
box.resize(700, 240)
box.textChanged.connect(lambda: out.write_text(box.toPlainText(), encoding="utf-8"))
box.show()
box.raise_()
box.activateWindow()
app.exec()
