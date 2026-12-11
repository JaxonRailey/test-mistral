"""Stato persistente in SQLite.

Principi:
- Nulla si perde: ogni email viene registrata prima di essere elaborata.
- La casella non viene mai modificata (niente flag \\Seen, niente spostamenti).
- Ogni email ha uno stato: pending (da fare), done (classificata), error (fallita dopo i tentativi).
- Un riavvio riprende dalle email pending, senza duplicati grazie alla chiave univoca.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from config import settings as default_settings

DB_PATH = default_settings.output_dir / "state.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS emails (
    key          TEXT PRIMARY KEY,      -- Message-ID, oppure folder:uidvalidity:uid se manca
    folder       TEXT NOT NULL,
    uidvalidity  INTEGER NOT NULL,
    uid          INTEGER NOT NULL,
    sender       TEXT,
    subject      TEXT,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'error')),
    attempts     INTEGER NOT NULL DEFAULT 0,
    last_error   TEXT,
    result_json  TEXT,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_emails_status ON emails(status);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect(db_path: Path = DB_PATH):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)


def make_key(message_id: str | None, folder: str, uidvalidity: int, uid: int) -> str:
    """Chiave stabile: Message-ID se presente, altrimenti posizione in casella."""
    if message_id:
        return message_id.strip()
    return f"{folder}:{uidvalidity}:{uid}"


def enqueue(
    key: str,
    folder: str,
    uidvalidity: int,
    uid: int,
    sender: str,
    subject: str,
    db_path: Path = DB_PATH,
) -> bool:
    """Registra una email come pending. Ritorna False se era già presente (nessun duplicato)."""
    now = _now()
    with connect(db_path) as conn:
        cur = conn.execute(
            """INSERT OR IGNORE INTO emails
               (key, folder, uidvalidity, uid, sender, subject, status, attempts, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 'pending', 0, ?, ?)""",
            (key, folder, uidvalidity, uid, sender, subject, now, now),
        )
        return cur.rowcount == 1


def next_pending(max_attempts: int, limit: int = 1, db_path: Path = DB_PATH) -> list[sqlite3.Row]:
    """Email da elaborare: pending e con tentativi residui, in ordine di arrivo."""
    with connect(db_path) as conn:
        return conn.execute(
            """SELECT * FROM emails
               WHERE status = 'pending' AND attempts < ?
               ORDER BY uidvalidity, uid
               LIMIT ?""",
            (max_attempts, limit),
        ).fetchall()


def mark_done(key: str, result: dict, db_path: Path = DB_PATH) -> None:
    with connect(db_path) as conn:
        conn.execute(
            """UPDATE emails
               SET status = 'done', result_json = ?, last_error = NULL, attempts = attempts + 1, updated_at = ?
               WHERE key = ?""",
            (json.dumps(result, ensure_ascii=False), _now(), key),
        )


def mark_failed(key: str, error: str, max_attempts: int, db_path: Path = DB_PATH) -> str:
    """Registra un tentativo fallito. Ritorna il nuovo stato: 'pending' o 'error'."""
    with connect(db_path) as conn:
        conn.execute(
            """UPDATE emails
               SET attempts = attempts + 1, last_error = ?, updated_at = ?
               WHERE key = ?""",
            (error[:2000], _now(), key),
        )
        row = conn.execute("SELECT attempts FROM emails WHERE key = ?", (key,)).fetchone()
        new_status = "error" if row["attempts"] >= max_attempts else "pending"
        conn.execute("UPDATE emails SET status = ? WHERE key = ?", (new_status, key))
        return new_status


def counts(db_path: Path = DB_PATH) -> dict[str, int]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT status, COUNT(*) AS n FROM emails GROUP BY status").fetchall()
        return {r["status"]: r["n"] for r in rows}


def get_meta(key: str, db_path: Path = DB_PATH) -> str | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None


def set_meta(key: str, value: str, db_path: Path = DB_PATH) -> None:
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
