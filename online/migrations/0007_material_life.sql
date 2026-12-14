-- Only disposable on-demand R2 bodies. A plan and its grade never point
-- into a deletable source bank. Dates are UNIX seconds.
CREATE TABLE material_life (
  plan_id TEXT PRIMARY KEY,
  owner TEXT NOT NULL,
  digest TEXT NOT NULL CHECK(length(digest)=64 AND digest NOT GLOB '*[^0-9a-f]*'),
  unstarted_until INTEGER NOT NULL CHECK(unstarted_until>0),
  state TEXT NOT NULL DEFAULT 'active' CHECK(state IN ('active','pinned','retiring','removed')),
  revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
  reason TEXT CHECK(reason IN ('finished','expired')),
  receipt TEXT CHECK(receipt IS NULL OR (length(receipt)=64 AND receipt NOT GLOB '*[^0-9a-f]*')),
  changed INTEGER NOT NULL,
  FOREIGN KEY(owner,plan_id) REFERENCES plans(owner,id),
  CHECK((state IN ('active','pinned') AND reason IS NULL AND receipt IS NULL) OR
      (state IN ('retiring','removed') AND reason IS NOT NULL AND
        ((reason='finished' AND receipt IS NOT NULL) OR (reason='expired' AND receipt IS NULL))))
) STRICT;
CREATE INDEX material_sweep ON material_life(owner,state,unstarted_until);

-- A racing expiry or cleanup cannot consume the body after a start.
-- Check inside the insertion transaction, not just in the Worker.
CREATE TRIGGER live_generated_start BEFORE INSERT ON attempts
WHEN NEW.plan_id IS NOT NULL AND json_type(NEW.plan,'$.generated')='object'
 AND NOT EXISTS (
    SELECT 1 FROM material_life m WHERE m.owner=NEW.owner AND m.plan_id=NEW.plan_id
      AND m.plan_id=json_extract(NEW.plan,'$.generated.id')
      AND m.digest=json_extract(NEW.plan,'$.generated.digest')
      AND m.state IN ('active','pinned')
      AND (m.unstarted_until>unixepoch() OR EXISTS (
        SELECT 1 FROM attempts a WHERE a.plan_id=m.plan_id AND a.owner=m.owner)))
BEGIN
  SELECT RAISE(ABORT,'generated plan unavailable');
END;
CREATE TRIGGER material_transition BEFORE UPDATE ON material_life
WHEN OLD.plan_id<>NEW.plan_id OR OLD.owner<>NEW.owner OR OLD.digest<>NEW.digest
  OR OLD.unstarted_until<>NEW.unstarted_until OR NEW.revision<>OLD.revision+1
  OR NOT (
    (OLD.state='active' AND NEW.state='pinned') OR
    (OLD.state='pinned' AND NEW.state='active') OR
    (OLD.state='active' AND NEW.state='retiring' AND (
      (NEW.reason='expired' AND OLD.unstarted_until<=unixepoch() AND NOT EXISTS (
        SELECT 1 FROM attempts a WHERE a.plan_id=OLD.plan_id))
      OR (NEW.reason='finished' AND EXISTS (
        SELECT 1 FROM attempts a WHERE a.plan_id=OLD.plan_id AND a.owner=OLD.owner
          AND a.result IS NOT NULL AND a.snapshot IS NOT NULL)))) OR
    (OLD.state='retiring' AND NEW.state='removed' AND NEW.reason IS OLD.reason AND NEW.receipt IS OLD.receipt))
BEGIN
  SELECT RAISE(ABORT,'invalid material transition');
END;
