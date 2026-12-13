-- Bounded evidence of reported foreground activity. Do not backfill old attempts.
CREATE TABLE study_intervals (
  owner TEXT NOT NULL,
  token TEXT NOT NULL CHECK(length(token) BETWEEN 16 AND 100),
  attempt TEXT NOT NULL,
  t0 INTEGER NOT NULL CHECK(t0>=0),
  t1 INTEGER NOT NULL CHECK(t1 BETWEEN t0+1 AND t0+30),
  received INTEGER NOT NULL CHECK(received BETWEEN t1 AND t1+90),
  PRIMARY KEY(owner,token),
  FOREIGN KEY(owner,attempt) REFERENCES attempts(owner,id)
) STRICT;
CREATE INDEX study_attempt ON study_intervals(owner,attempt,t0,t1);
CREATE INDEX study_ingress ON study_intervals(owner,received);
