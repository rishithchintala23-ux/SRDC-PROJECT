"""Bounded, local SQLite metadata storage."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import sqlite3

HISTORY_LIMIT = 1000
MAX_RETENTION_DAYS = 90


def utc_text(moment):
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


class HistoryStore:
    def __init__(self, database, clock=lambda: datetime.now(timezone.utc)):
        self.clock = clock
        self.db = sqlite3.connect(database, timeout=0.5)
        try:
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA secure_delete = ON")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS privacy (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    history_enabled INTEGER NOT NULL CHECK (history_enabled IN (0, 1)),
                    retention_days INTEGER NOT NULL CHECK (retention_days BETWEEN 1 AND 90)
                );
                INSERT OR IGNORE INTO privacy VALUES (1, 0, 7);
                CREATE TABLE IF NOT EXISTS scans (
                    id INTEGER PRIMARY KEY,
                    scan_id TEXT UNIQUE NOT NULL,
                    timestamp TEXT NOT NULL,
                    status TEXT NOT NULL,
                    task TEXT NOT NULL,
                    evidence_source TEXT NOT NULL,
                    simulated INTEGER NOT NULL CHECK (simulated = 1)
                );
            """)
            with self.transaction():
                self.prune(self.settings())
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def settings(self):
        row = self.db.execute("SELECT history_enabled, retention_days FROM privacy").fetchone()
        return {"history_enabled": bool(row[0]), "retention_days": row[1]}

    def prune(self, settings):
        if not settings["history_enabled"]:
            self.db.execute("DELETE FROM scans")
            return
        cutoff = utc_text(self.clock() - timedelta(days=settings["retention_days"]))
        self.db.execute("DELETE FROM scans WHERE timestamp <= ?", (cutoff,))
        self.db.execute(
            "DELETE FROM scans WHERE id IN (SELECT id FROM scans ORDER BY id DESC LIMIT -1 OFFSET ?)",
            (HISTORY_LIMIT,),
        )

    def update_settings(self, enabled, days):
        with self.transaction():
            self.db.execute("UPDATE privacy SET history_enabled = ?, retention_days = ?",
                            (enabled, days))
            settings = self.settings()
            self.prune(settings)
        return settings

    def record(self, scan_id, timestamp, status, task, source):
        with self.transaction():
            settings = self.settings()
            if not settings["history_enabled"]:
                return False
            self.db.execute(
                "INSERT INTO scans (scan_id, timestamp, status, task, evidence_source, simulated) "
                "VALUES (?, ?, ?, ?, ?, 1)", (scan_id, timestamp, status, task, source),
            )
            self.prune(settings)
        return True

    def history(self, limit):
        with self.transaction():
            self.prune(self.settings())
            rows = self.db.execute(
                "SELECT scan_id, timestamp, status, task, evidence_source, simulated "
                "FROM scans ORDER BY id DESC LIMIT ?", (limit,),
            ).fetchall()
        return [dict(row, simulated=True) for row in rows]

    def clear(self):
        with self.transaction():
            self.db.execute("DELETE FROM scans")
