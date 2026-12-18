#!/usr/bin/env python3
"""Offline safety test for isolated temporary effect-archive D1 tables."""
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / "cloudflare-worker/migrations/0003_temporary_effect_archive.sql"

db = sqlite3.connect(":memory:")
db.execute("PRAGMA foreign_keys = ON")
db.executescript("""
CREATE TABLE accounts (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE account_service_settings (setting_key TEXT PRIMARY KEY, enabled INTEGER NOT NULL);
CREATE TABLE account_whitelist (id TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO accounts VALUES ('acct-keep', 'Keep Account');
INSERT INTO account_service_settings VALUES ('global', 1);
INSERT INTO account_whitelist VALUES ('wl-keep', 'keep@example');
""")
db.executescript(MIGRATION.read_text(encoding="utf-8"))

db.execute(
    "INSERT INTO temporary_effect_archives "
    "(upload_id, original_name, expected_size, expected_sha256, total_chunks, created_at, expires_at) "
    "VALUES (?, ?, ?, ?, ?, ?, ?)",
    ("self-test", "delete-test.bin", 6, "a" * 64, 2, "2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z"),
)
db.executemany(
    "INSERT INTO temporary_effect_archive_chunks (upload_id, chunk_index, payload) VALUES (?, ?, ?)",
    [("self-test", 0, b"abc"), ("self-test", 1, b"def")],
)

# Same child-then-parent statements used by the Worker hourly expiry cleanup.
expired_at = "2026-01-03T00:00:00Z"
db.execute(
    "DELETE FROM temporary_effect_archive_chunks "
    "WHERE upload_id IN (SELECT upload_id FROM temporary_effect_archives WHERE expires_at <= ?)",
    (expired_at,),
)
db.execute("DELETE FROM temporary_effect_archives WHERE expires_at <= ?", (expired_at,))

assert db.execute("SELECT COUNT(*) FROM temporary_effect_archive_chunks").fetchone()[0] == 0
assert db.execute("SELECT COUNT(*) FROM temporary_effect_archives").fetchone()[0] == 0
assert db.execute("SELECT id, name FROM accounts").fetchall() == [("acct-keep", "Keep Account")]
assert db.execute("SELECT setting_key, enabled FROM account_service_settings").fetchall() == [("global", 1)]
assert db.execute("SELECT id, value FROM account_whitelist").fetchall() == [("wl-keep", "keep@example")]

print("PASS: archive tables migrate and expiry cleanup removes only temporary archive rows.")
print("LIMITATION: this is an offline SQLite isolation test, not a live Cloudflare D1 deployment check.")
