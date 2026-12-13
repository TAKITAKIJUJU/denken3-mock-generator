CREATE TABLE plans (
  id TEXT PRIMARY KEY,
  owner TEXT NOT NULL,
  nonce TEXT NOT NULL,
  course_index INTEGER NOT NULL,
  created INTEGER NOT NULL,
  frozen TEXT NOT NULL CHECK(json_valid(frozen)),
  UNIQUE(owner,nonce),
  UNIQUE(owner,id)
) STRICT;
CREATE INDEX plans_recent ON plans(owner,created);

CREATE TABLE generation_jobs (
  id TEXT PRIMARY KEY,
  owner TEXT NOT NULL,
  dedupe TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('source','assembly','variant','authoring')),
  stage TEXT NOT NULL CHECK(stage IN ('accepted','running','verifying','awaiting_approval','ready','hold','failed','insufficient')),
  reason TEXT,
  retry_of TEXT,
  plan_id TEXT,
  updated INTEGER NOT NULL,
  UNIQUE(owner,dedupe),
  UNIQUE(owner,id),
  FOREIGN KEY(owner,plan_id) REFERENCES plans(owner,id),
  FOREIGN KEY(owner,retry_of) REFERENCES generation_jobs(owner,id),
  CHECK(retry_of IS NULL OR retry_of<>id),
  CHECK((stage='ready')=(plan_id IS NOT NULL)),
  CHECK(stage NOT IN ('failed','hold','insufficient') OR (reason IS NOT NULL AND length(trim(reason))>0))
) STRICT;

ALTER TABLE attempts ADD COLUMN plan_id TEXT REFERENCES plans(id);
ALTER TABLE attempts ADD COLUMN snapshot TEXT CHECK(snapshot IS NULL OR (result IS NOT NULL AND json_valid(snapshot)));
CREATE UNIQUE INDEX single_start ON attempts(plan_id) WHERE plan_id IS NOT NULL;
CREATE UNIQUE INDEX owned_attempt ON attempts(owner,id);

CREATE TABLE question_exposures (
  owner TEXT NOT NULL,
  attempt TEXT NOT NULL,
  position INTEGER NOT NULL,
  member TEXT NOT NULL,
  family TEXT NOT NULL,
  source TEXT,
  prior_member INTEGER NOT NULL,
  prior_family INTEGER NOT NULL,
  prior_source INTEGER,
  exposed INTEGER NOT NULL,
  viewed INTEGER,
  PRIMARY KEY(attempt,position),
  FOREIGN KEY(owner,attempt) REFERENCES attempts(owner,id)
) STRICT;
CREATE INDEX prior_member ON question_exposures(owner,member);
CREATE INDEX prior_family ON question_exposures(owner,family);
CREATE INDEX prior_source ON question_exposures(owner,source);
CREATE INDEX legacy_family ON exposures(owner,family);

-- The nullable column preserves 0001 rows. A single-column FK alone does not
-- guarantee that the frozen plan was created by this attempt's owner.
CREATE TRIGGER attempt_plan_owner BEFORE INSERT ON attempts
WHEN NEW.plan_id IS NOT NULL AND NOT EXISTS (
  SELECT 1 FROM plans WHERE id=NEW.plan_id AND owner=NEW.owner AND frozen=NEW.plan
)
BEGIN
  SELECT RAISE(ABORT,'attempt plan mismatch');
END;

CREATE TRIGGER immutable_attempt_plan BEFORE UPDATE OF owner,plan_id,plan ON attempts
WHEN NEW.plan_id IS NOT OLD.plan_id OR NEW.owner<>OLD.owner OR NEW.plan<>OLD.plan
BEGIN
  SELECT RAISE(ABORT,'immutable attempt plan');
END;

CREATE TRIGGER immutable_plan BEFORE UPDATE OF owner,id,frozen ON plans
BEGIN
  SELECT RAISE(ABORT,'immutable plan');
END;
