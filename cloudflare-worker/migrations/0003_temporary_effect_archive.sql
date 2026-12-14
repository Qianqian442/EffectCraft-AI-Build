-- Temporary, isolated storage for one-off effect-library archive transfers.
-- This migration does not alter accounts, account_service_settings, or account_whitelist.
CREATE TABLE IF NOT EXISTS temporary_effect_archives (
  upload_id TEXT PRIMARY KEY,
  original_name TEXT NOT NULL,
  expected_size INTEGER NOT NULL CHECK (expected_size > 0 AND expected_size <= 20971520),
  expected_sha256 TEXT NOT NULL CHECK (length(expected_sha256) = 64),
  total_chunks INTEGER NOT NULL CHECK (total_chunks > 0 AND total_chunks <= 512),
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS temporary_effect_archive_chunks (
  upload_id TEXT NOT NULL,
  chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
  payload BLOB NOT NULL CHECK (length(payload) > 0 AND length(payload) <= 120000),
  PRIMARY KEY (upload_id, chunk_index),
  FOREIGN KEY (upload_id) REFERENCES temporary_effect_archives(upload_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_temporary_effect_archives_expiry
  ON temporary_effect_archives(expires_at);
