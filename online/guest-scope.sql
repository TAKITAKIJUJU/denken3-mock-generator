-- Guest DB only. An accidental private DB binding cannot serve guest traffic.
CREATE TABLE guest_scope(name TEXT PRIMARY KEY CHECK(name='denken3-guest-reference-v1')) STRICT;
INSERT INTO guest_scope(name) VALUES ('denken3-guest-reference-v1');
-- Budget automatic calculation requests independent of cookie rotation.
CREATE TABLE guest_recipe_budget(
  day INTEGER PRIMARY KEY CHECK(day>=0),
  used INTEGER NOT NULL CHECK(used BETWEEN 1 AND 40)
) STRICT;
