-- Additive only. No existing application rows are read, moved or modified
-- when this migration is applied. A receipt is created only on explicit
-- per-attempt owner confirmation. No answers, scores or question text here.
CREATE TABLE IF NOT EXISTS past_discard_receipts (
  owner TEXT NOT NULL,
  attempt TEXT NOT NULL,
  plan_id TEXT NOT NULL,
  start_nonce TEXT NOT NULL,
  revision INTEGER NOT NULL CHECK(revision>=0),
  operation TEXT NOT NULL UNIQUE,
  discarded INTEGER NOT NULL,
  PRIMARY KEY(owner,attempt),
  UNIQUE(owner,plan_id),
  UNIQUE(owner,start_nonce)
) STRICT;
CREATE TABLE IF NOT EXISTS past_discard_exposures (
  owner TEXT NOT NULL, attempt TEXT NOT NULL, position INTEGER NOT NULL,
  member TEXT NOT NULL, family TEXT NOT NULL, source TEXT,
  prior_member INTEGER NOT NULL, prior_family INTEGER NOT NULL, prior_source INTEGER,
  exposed INTEGER NOT NULL, viewed INTEGER,
  PRIMARY KEY(attempt,position),
  FOREIGN KEY(owner,attempt) REFERENCES past_discard_receipts(owner,attempt)
) STRICT;
CREATE INDEX IF NOT EXISTS past_discard_member ON past_discard_exposures(owner,member);
CREATE INDEX IF NOT EXISTS past_discard_family ON past_discard_exposures(owner,family);
CREATE INDEX IF NOT EXISTS past_discard_source ON past_discard_exposures(owner,source);
CREATE TABLE IF NOT EXISTS past_discard_intervals (
  owner TEXT NOT NULL, token TEXT NOT NULL, attempt TEXT NOT NULL,
  t0 INTEGER NOT NULL, t1 INTEGER NOT NULL, received INTEGER NOT NULL,
  PRIMARY KEY(owner,token),
  FOREIGN KEY(owner,attempt) REFERENCES past_discard_receipts(owner,attempt)
) STRICT;
CREATE VIEW IF NOT EXISTS past_all_exposures AS
  SELECT owner,attempt,member,family,source FROM question_exposures
  UNION ALL SELECT owner,attempt,member,family,source FROM past_discard_exposures;
-- The predecessor does not know about discard. Its existing start path must
-- still not recreate a session for a discarded immutable plan or old nonce.
CREATE TRIGGER IF NOT EXISTS past_discard_no_restart BEFORE INSERT ON attempts
WHEN EXISTS (SELECT 1 FROM past_discard_receipts r WHERE r.owner=NEW.owner
  AND (r.plan_id=NEW.plan_id OR r.start_nonce=NEW.nonce OR r.attempt=NEW.id))
BEGIN
  SELECT RAISE(ABORT,'discarded past attempt');
END;
