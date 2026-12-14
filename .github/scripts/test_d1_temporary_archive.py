#!/usr/bin/env python3
"""Offline safety test for the isolated D1 temporary archive schema.

This test proves the migration and intended two-step cleanup SQL only touch
temporary_effect_archive_* tables. It does NOT claim remote D1 deletion has
been tested; that requires an authenticated production-side self-test.
"""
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
# Same explicit child-then-parent deletion order intended for D1 batch cleanup.
db.execute("DELETE FROM temporary_effect_archive_chunks WHERE upload_id = ?", ("self-test",))
db.execute("DELETE FROM temporary_effect_archives WHERE upload_id = ?", ("self-test",))

assert db.execute("SELECT COUNT(*) FROM temporary_effect_archive_chunks WHERE upload_id='self-test'").fetchone()[0] == 0
assert db.execute("SELECT COUNT(*) FROM temporary_effect_archives WHERE upload_id='self-test'").fetchone()[0] == 0
assert db.execute("SELECT id, name FROM accounts").fetchall() == [("acct-keep", "Keep Account")]
assert db.execute("SELECT setting_key, enabled FROM account_service_settings").fetchall() == [("global", 1)]
assert db.execute("SELECT id, value FROM account_whitelist").fetchall() == [("wl-keep", "keep@example")]

print("PASS: isolated archive schema applies; cleanup removes only test archive rows; account tables remain unchanged.")
print("LIMITATION: this is an offline SQLite safety test, not a live Cloudflare D1 deletion verification.")
