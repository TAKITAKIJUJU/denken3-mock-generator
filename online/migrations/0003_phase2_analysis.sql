-- Add once, after the audited 0002. A null snapshot is the legacy bucket.
-- The implicit rowid breaks same-second ties on a reverse index walk.
CREATE INDEX attempts_owner_graded ON attempts(
  owner,
  coalesce(json_extract(snapshot,'$.subject'),''),
  coalesce(json_extract(snapshot,'$.finished'),started)
) WHERE result IS NOT NULL;
