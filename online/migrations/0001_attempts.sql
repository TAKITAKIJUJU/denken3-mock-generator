CREATE TABLE attempts (
  id TEXT PRIMARY KEY,
  nonce TEXT UNIQUE NOT NULL,
  intent TEXT NOT NULL,
  plan TEXT NOT NULL,
  label TEXT NOT NULL,
  started INTEGER NOT NULL,
  deadline INTEGER NOT NULL,
  selected TEXT,
  answers TEXT NOT NULL DEFAULT '{}',
  flags TEXT NOT NULL DEFAULT '[]',
  version INTEGER NOT NULL DEFAULT 0,
  result TEXT
) STRICT;
CREATE INDEX attempts_recent ON attempts(started DESC);
CREATE TABLE exposures (
  member TEXT PRIMARY KEY,
  family TEXT NOT NULL
) STRICT;
