"""Local storage: every transcript in SQLite, settings in JSON.

Rules that protect user data:
- The database is only ever migrated forward with additive changes.
- Before any migration the file is copied to history.sqlite3.bak-v<old>.
- Settings are written atomically (temp file + replace) and unknown keys are kept.
- Nothing here deletes user files except an explicit "delete" by the user.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
from dataclasses import asdict, dataclass, field, fields
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from . import config

SCHEMA_VERSION = 1

# v1.0.6 steered the old model with a fixed prompt of these words. The new model has no
# prompt, so new installs start with the same vocabulary as editable dictionary entries.
DEFAULT_DICTIONARY = [
    ("Py Installer", "PyInstaller"),
    ("Pi Installer", "PyInstaller"),
    ("Versal", "Vercel"),
    ("Get Hub", "GitHub"),
    ("Git Hub", "GitHub"),
    ("Chat GPT", "ChatGPT"),
    ("Open AI", "OpenAI"),
    ("Next JS", "Next.js"),
    ("Next.JS", "Next.js"),
    ("VS code", "VS Code"),
    ("Super Flow", "SuperFlow"),
    ("Type Script", "TypeScript"),
    ("Java Script", "JavaScript"),
]

_MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE IF NOT EXISTS entries (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at    TEXT    NOT NULL,
        text          TEXT    NOT NULL,
        raw_text      TEXT    NOT NULL DEFAULT '',
        words         INTEGER NOT NULL DEFAULT 0,
        audio_seconds REAL    NOT NULL DEFAULT 0,
        latency_ms    INTEGER NOT NULL DEFAULT 0,
        model         TEXT    NOT NULL DEFAULT ''
    );
    CREATE INDEX IF NOT EXISTS idx_entries_created ON entries(created_at);
    CREATE TABLE IF NOT EXISTS dictionary (
        id     INTEGER PRIMARY KEY AUTOINCREMENT,
        heard  TEXT NOT NULL UNIQUE COLLATE NOCASE,
        write  TEXT NOT NULL
    );
    """,
}


@dataclass
class Entry:
    id: int
    created_at: datetime
    text: str
    raw_text: str = ""
    words: int = 0
    audio_seconds: float = 0.0
    latency_ms: int = 0
    model: str = ""

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["created_at"] = self.created_at.isoformat(timespec="seconds")
        return d


def count_words(text: str) -> int:
    return len([w for w in text.split() if any(c.isalnum() for c in w)])


class Store:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (config.data_dir() / "history.sqlite3")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    # -- schema ---------------------------------------------------------------
    def _migrate(self) -> None:
        with self._lock:
            current = self._db.execute("PRAGMA user_version").fetchone()[0]
            if current > SCHEMA_VERSION:
                # Written by a newer SuperFlow. Read it as-is; never downgrade.
                return
            if current == SCHEMA_VERSION:
                return
            if current > 0:
                self._db.execute("PRAGMA wal_checkpoint(FULL)")
                shutil.copy2(self.path, self.path.with_name(f"{self.path.name}.bak-v{current}"))
            for version in range(current + 1, SCHEMA_VERSION + 1):
                self._db.execute("BEGIN")
                try:
                    for stmt in filter(str.strip, _MIGRATIONS[version].split(";")):
                        self._db.execute(stmt)
                    if version == 1:
                        for heard, write in DEFAULT_DICTIONARY:
                            self._db.execute(
                                "INSERT OR IGNORE INTO dictionary (heard, write) VALUES (?, ?)", (heard, write))
                    self._db.execute(f"PRAGMA user_version={version}")
                    self._db.execute("COMMIT")
                except Exception:
                    self._db.execute("ROLLBACK")
                    raise

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # -- entries --------------------------------------------------------------
    @staticmethod
    def _row(row: sqlite3.Row) -> Entry:
        return Entry(
            id=row["id"],
            created_at=datetime.fromisoformat(row["created_at"]),
            text=row["text"],
            raw_text=row["raw_text"],
            words=row["words"],
            audio_seconds=row["audio_seconds"],
            latency_ms=row["latency_ms"],
            model=row["model"],
        )

    def add_entry(
        self,
        text: str,
        *,
        raw_text: str = "",
        audio_seconds: float = 0.0,
        latency_ms: int = 0,
        model: str = "",
        created_at: datetime | None = None,
    ) -> Entry:
        created = (created_at or datetime.now()).replace(microsecond=0)
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO entries (created_at, text, raw_text, words, audio_seconds, latency_ms, model)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (created.isoformat(), text, raw_text, count_words(text), audio_seconds, latency_ms, model),
            )
            row = self._db.execute("SELECT * FROM entries WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._row(row)

    def delete_entry(self, entry_id: int) -> None:
        with self._lock:
            self._db.execute("DELETE FROM entries WHERE id = ?", (entry_id,))

    def entries_between(self, start: datetime, end: datetime) -> list[Entry]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM entries WHERE created_at >= ? AND created_at < ? ORDER BY created_at DESC, id DESC",
                (start.isoformat(), end.isoformat()),
            ).fetchall()
        return [self._row(r) for r in rows]

    def entries_on(self, day: date) -> list[Entry]:
        start = datetime.combine(day, datetime.min.time())
        return self.entries_between(start, start + timedelta(days=1))

    def all_entries(self, query: str = "", limit: int | None = None) -> list[Entry]:
        sql = "SELECT * FROM entries"
        args: list[Any] = []
        if query.strip():
            sql += " WHERE text LIKE ? ESCAPE '\\'"
            q = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            args.append(f"%{q}%")
        sql += " ORDER BY created_at DESC, id DESC"
        if limit:
            sql += f" LIMIT {int(limit)}"
        with self._lock:
            rows = self._db.execute(sql, args).fetchall()
        return [self._row(r) for r in rows]

    def entries_by_ids(self, ids: list[int]) -> list[Entry]:
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        with self._lock:
            rows = self._db.execute(
                f"SELECT * FROM entries WHERE id IN ({marks}) ORDER BY created_at DESC, id DESC", ids
            ).fetchall()
        return [self._row(r) for r in rows]

    def stats(self, today: date | None = None) -> dict[str, int]:
        today = today or date.today()
        week_start = datetime.combine(today - timedelta(days=today.weekday()), datetime.min.time())
        with self._lock:
            total = self._db.execute("SELECT COALESCE(SUM(words),0), COUNT(*) FROM entries").fetchone()
            week = self._db.execute(
                "SELECT COALESCE(SUM(words),0) FROM entries WHERE created_at >= ?", (week_start.isoformat(),)
            ).fetchone()
        return {"words_total": int(total[0]), "entries_total": int(total[1]), "words_week": int(week[0])}

    # -- dictionary -----------------------------------------------------------
    def dictionary(self) -> list[tuple[int, str, str]]:
        with self._lock:
            rows = self._db.execute("SELECT id, heard, write FROM dictionary ORDER BY heard COLLATE NOCASE").fetchall()
        return [(r["id"], r["heard"], r["write"]) for r in rows]

    def set_word(self, heard: str, write: str, word_id: int | None = None) -> None:
        heard, write = heard.strip(), write.strip()
        if not heard or not write:
            raise ValueError("Both fields are needed.")
        with self._lock:
            if word_id is None:
                self._db.execute(
                    "INSERT INTO dictionary (heard, write) VALUES (?, ?)"
                    " ON CONFLICT(heard) DO UPDATE SET write = excluded.write",
                    (heard, write),
                )
            else:
                self._db.execute("UPDATE dictionary SET heard = ?, write = ? WHERE id = ?", (heard, write, word_id))

    def delete_word(self, word_id: int) -> None:
        with self._lock:
            self._db.execute("DELETE FROM dictionary WHERE id = ?", (word_id,))


# -- settings -----------------------------------------------------------------
@dataclass
class Settings:
    microphone: str = ""  # device name; empty = system default
    model: str = "parakeet-v2"
    hotkey: list = field(default_factory=lambda: ["ctrl", "windows"])  # dictation shortcut
    activation: str = "hold"  # "hold" | "toggle"
    overlay: str = "mini"  # "large" | "mini" | "off"
    remove_fillers: bool = True
    restore_clipboard: bool = True
    start_minimized: bool = False
    tray_notice_shown: bool = False
    _extra: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or (config.data_dir() / "settings.json")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raw = {}
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            raw = {}
        known = {f.name for f in fields(cls) if not f.name.startswith("_")}
        s = cls(**{k: v for k, v in raw.items() if k in known})
        s._extra = {k: v for k, v in raw.items() if k not in known}
        return s

    def save(self, path: Path | None = None) -> None:
        path = path or (config.data_dir() / "settings.json")
        data = {**self._extra, **{k: v for k, v in asdict(self).items() if not k.startswith("_")}}
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, path)


# -- one-time recovery of v1.0.x temp data --------------------------------------
def recover_legacy_session(data: Path | None = None, legacy: Path | None = None) -> Path | None:
    """v1.0.x kept the session only in %TEMP%\\SuperFlow\\session.pdf. If one is left
    over (e.g. after a crash), copy it somewhere permanent. Never delete the original."""
    legacy_pdf = (legacy or config.legacy_temp_dir()) / "session.pdf"
    if not legacy_pdf.exists():
        return None
    target_dir = (data or config.data_dir()) / "recovered"
    stamp = datetime.fromtimestamp(legacy_pdf.stat().st_mtime).strftime("%Y%m%d-%H%M%S")
    target = target_dir / f"session-{stamp}.pdf"
    if target.exists():
        return None
    target_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(legacy_pdf, target)
    return target
