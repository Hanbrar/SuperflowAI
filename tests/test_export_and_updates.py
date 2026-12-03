import json
from datetime import datetime, timedelta

from superflow import export, updates
from superflow.storage import Entry


def _entries():
    now = datetime(2026, 12, 3, 14, 2)
    return [
        Entry(1, now, "Send the deck to Sam before Friday.", words=7),
        Entry(2, now + timedelta(minutes=5), "Fix the hotkey bug & ship <v1.1>.", words=6),
        Entry(3, now - timedelta(days=1), "Yesterday's note.", words=2),
    ]


def test_text_markdown_json(tmp_path):
    es = _entries()
    txt = export.export(es, tmp_path / "a.txt", "txt").read_text(encoding="utf-8")
    assert "Thursday, 3 December 2026" in txt and "14:02  Send the deck" in txt
    assert txt.index("Wednesday") < txt.index("Thursday")
    md = export.export(es, tmp_path / "a.md", "md").read_text(encoding="utf-8")
    assert "- **14:07** Fix the hotkey bug & ship <v1.1>." in md
    data = json.loads(export.export(es, tmp_path / "a.json", "json").read_text(encoding="utf-8"))
    assert len(data["entries"]) == 3 and data["entries"][0]["text"] == "Yesterday's note."


def test_pdf(tmp_path, qapp):
    out = export.export(_entries(), tmp_path / "a.pdf", "pdf")
    head = out.read_bytes()[:5]
    assert head == b"%PDF-" and out.stat().st_size > 2000


def test_empty_export_is_refused(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        export.export([], tmp_path / "a.txt", "txt")


def test_version_compare():
    assert updates.is_newer("1.1.0", "1.0.6")
    assert updates.is_newer("v1.0.10", "1.0.9")
    assert not updates.is_newer("1.0.6", "1.0.6")
    assert not updates.is_newer("1.0", "1.0.0")
