-- Only new/altered question IDs, never fixed or official source IDs.
-- Keep this small ledger after the associated generated body is deleted.
CREATE TABLE instant_members (
  owner TEXT NOT NULL,
  member TEXT NOT NULL,
  plan_id TEXT NOT NULL,
  PRIMARY KEY(owner,member),
  FOREIGN KEY(owner,plan_id) REFERENCES plans(owner,id)
) STRICT;
