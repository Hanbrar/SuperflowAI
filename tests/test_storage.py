import json
import sqlite3
from datetime import datetime, timedelta

from superflow import storage


def test_add_and_query_entries(tmp_path):
    s = storage.Store(tmp_path / "h.sqlite3")
    now = datetime.now()
    s.add_entry("Hello world, this is a test.", audio_seconds=2.5, latency_ms=300, model="m")
    s.add_entry("Yesterday's note", created_at=now - timedelta(days=1))
    assert [e.text for e in s.entries_on(now.date())] == ["Hello world, this is a test."]
    assert len(s.all_entries()) == 2
    assert [e.text for e in s.all_entries("yesterday")] == ["Yesterday's note"]
    assert s.all_entries("100%") == []  # LIKE wildcards are escaped
    st = s.stats()
    assert st["entries_total"] == 2 and st["words_total"] == 6 + 2


def test_data_persists_across_reopen(tmp_path):
    p = tmp_path / "h.sqlite3"
    s = storage.Store(p)
    e = s.add_entry("persist me")
    s.close()
    s2 = storage.Store(p)
    assert s2.all_entries()[0].text == "persist me"
    s2.delete_entry(e.id)
    assert s2.all_entries() == []


def test_newer_schema_is_never_downgraded(tmp_path):
    p = tmp_path / "h.sqlite3"
    s = storage.Store(p)
    s.add_entry("keep")
    s._db.execute("PRAGMA user_version=99")
    s.close()
    s2 = storage.Store(p)
    assert s2._db.execute("PRAGMA user_version").fetchone()[0] == 99
    assert s2.all_entries()[0].text == "keep"


def test_migration_backs_up_existing_db(tmp_path, monkeypatch):
    p = tmp_path / "h.sqlite3"
    s = storage.Store(p)
    s.add_entry("old data")
    s.close()
    monkeypatch.setattr(storage, "SCHEMA_VERSION", 2)
    monkeypatch.setitem(storage._MIGRATIONS, 2, "ALTER TABLE entries ADD COLUMN app TEXT NOT NULL DEFAULT ''")
    s2 = storage.Store(p)
    assert (tmp_path / "h.sqlite3.bak-v1").exists()
    assert s2.all_entries()[0].text == "old data"
    backup = sqlite3.connect(tmp_path / "h.sqlite3.bak-v1")
    assert backup.execute("SELECT text FROM entries").fetchone()[0] == "old data"


def test_dictionary_crud(tmp_path):
    s = storage.Store(tmp_path / "h.sqlite3")
    s.set_word("get hub", "GitHub")
    s.set_word("Get Hub", "GitHub!")  # same word, case-insensitive -> update
    words = s.dictionary()
    mine = [w for w in words if w[1].lower() == "get hub"]
    assert len(mine) == 1 and mine[0][2] == "GitHub!"
    s.delete_word(mine[0][0])
    assert all(h != "get hub" for _, h, _ in s.dictionary())


def test_settings_roundtrip_keeps_unknown_keys(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"overlay": "large", "future_option": 7}))
    s = storage.Settings.load(p)
    assert s.overlay == "large"
    s.activation = "toggle"
    s.save(p)
    data = json.loads(p.read_text())
    assert data["future_option"] == 7 and data["activation"] == "toggle"


def test_settings_corrupt_file_falls_back(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{not json")
    assert storage.Settings.load(p).model == "parakeet-v2"


def test_legacy_session_pdf_is_copied_not_moved(tmp_path):
    legacy = tmp_path / "temp" / "SuperFlow"
    legacy.mkdir(parents=True)
    pdf = legacy / "session.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    out = storage.recover_legacy_session(tmp_path / "data", legacy)
    assert out is not None and out.read_bytes() == b"%PDF-1.4 test"
    assert pdf.exists()
    assert storage.recover_legacy_session(tmp_path / "data", legacy) is None  # only once


def test_new_database_gets_default_dictionary_once(tmp_path):
    s = storage.Store(tmp_path / "h.sqlite3")
    words = {h: w for _, h, w in s.dictionary()}
    assert words["Py Installer"] == "PyInstaller"
    s.delete_word(next(i for i, h, _ in s.dictionary() if h == "Versal"))
    s.close()
    s2 = storage.Store(tmp_path / "h.sqlite3")  # reopening must not re-add deleted defaults
    assert "Versal" not in {h for _, h, _ in s2.dictionary()}
