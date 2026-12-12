CREATE TABLE attempts (
  id TEXT PRIMARY KEY,
  owner TEXT NOT NULL,
  nonce TEXT NOT NULL,
  intent TEXT NOT NULL,
  plan TEXT NOT NULL,
  label TEXT NOT NULL,
  started INTEGER NOT NULL,
  deadline INTEGER NOT NULL,
  selected TEXT,
  answers TEXT NOT NULL DEFAULT '{}',
  flags TEXT NOT NULL DEFAULT '[]',
  version INTEGER NOT NULL DEFAULT 0,
  result TEXT,
  UNIQUE(owner, nonce)
) STRICT;
CREATE INDEX attempts_by_owner ON attempts(owner);
CREATE INDEX attempts_recent_by_owner ON attempts(owner,started);
CREATE TABLE exposures (
  owner TEXT NOT NULL,
  member TEXT NOT NULL,
  family TEXT NOT NULL,
  PRIMARY KEY(owner,member)
) STRICT;
