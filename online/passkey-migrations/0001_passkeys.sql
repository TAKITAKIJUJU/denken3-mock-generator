-- Dedicated D1 database (binding: PASSKEY_DB).
-- Physically separated from the attempts/learning-history D1 binding (DB).
-- Apply to PASSKEY_DB only (do NOT apply to DB or GUEST_DB).

CREATE TABLE IF NOT EXISTS passkey_credentials (
  credential_id TEXT PRIMARY KEY CHECK(length(credential_id) BETWEEN 16 AND 1024),
  owner_hash TEXT NOT NULL CHECK(length(owner_hash)=64 AND owner_hash NOT GLOB '*[^0-9a-f]*'),
  public_key_spki TEXT NOT NULL CHECK(length(public_key_spki) BETWEEN 32 AND 4096),
  alg INTEGER NOT NULL CHECK(alg IN (-7, -257)),
  sign_count INTEGER NOT NULL DEFAULT 0 CHECK(sign_count >= 0),
  label TEXT NOT NULL DEFAULT '' CHECK(length(label) <= 64),
  transports TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(transports) AND json_type(transports)='array'),
  created_at INTEGER NOT NULL,
  last_used_at INTEGER
) STRICT;

CREATE INDEX IF NOT EXISTS passkey_credentials_by_owner ON passkey_credentials(owner_hash);

CREATE TABLE IF NOT EXISTS passkey_challenges (
  id TEXT PRIMARY KEY CHECK(length(id)=32 AND id NOT GLOB '*[^0-9a-f]*'),
  challenge TEXT NOT NULL CHECK(length(challenge) BETWEEN 22 AND 128),
  kind TEXT NOT NULL CHECK(kind IN ('register', 'authenticate')),
  owner_hash TEXT CHECK(owner_hash IS NULL OR (length(owner_hash)=64 AND owner_hash NOT GLOB '*[^0-9a-f]*')),
  rp_id TEXT NOT NULL,
  origin TEXT NOT NULL,
  expires_at INTEGER NOT NULL,
  used_at INTEGER
) STRICT;

CREATE INDEX IF NOT EXISTS passkey_challenges_expires ON passkey_challenges(expires_at);
