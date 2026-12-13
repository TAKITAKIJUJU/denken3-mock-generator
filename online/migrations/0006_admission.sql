-- Signed isolated delivery only, do not rewrite attempts or legacy databases.
CREATE TABLE admission_head (
  singleton INTEGER PRIMARY KEY CHECK(singleton=1),
  generation INTEGER NOT NULL CHECK(generation>0),
  digest TEXT NOT NULL CHECK(length(digest)=64),
  catalog TEXT NOT NULL CHECK(length(catalog)=64),
  state TEXT NOT NULL CHECK(state IN ('prepared','revoked')),
  expires INTEGER NOT NULL CHECK(expires>0)
) STRICT;
