-- CP31 Additive Migration Proposal (NOT APPLIED TO PRODUCTION)
-- Purpose: Optional durable client-operation idempotency receipt table for
-- cross-device save/submit/offline-sync replay auditing without touching any
-- existing tables, triggers, rows, or graded snapshots.
--
-- Compatibility:
-- - Additive only: CREATE TABLE IF NOT EXISTS / CREATE INDEX IF NOT EXISTS.
-- - Zero writes, updates, or schema mutations on attempts, plans, exposures,
--   question_exposures, passkeys, or past_discard_receipts.
-- - Current CP31 sync repair works on existing schema 0001..0010 without
--   applying this migration. Apply only after independent Codex audit and
--   explicit owner approval.

CREATE TABLE IF NOT EXISTS sync_client_ops (
  owner TEXT NOT NULL,
  op_id TEXT NOT NULL,
  op_kind TEXT NOT NULL CHECK(op_kind IN ('save', 'submit', 'offline_sync')),
  attempt_id TEXT NOT NULL,
  write_version INTEGER NOT NULL CHECK(write_version >= 0),
  payload_sha256 TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('applied', 'conflict')),
  received_at INTEGER NOT NULL,
  PRIMARY KEY (owner, op_id)
) STRICT;

CREATE INDEX IF NOT EXISTS idx_sync_client_ops_attempt
  ON sync_client_ops(owner, attempt_id, received_at DESC);
