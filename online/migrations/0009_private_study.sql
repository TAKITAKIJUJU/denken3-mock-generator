-- Owner DB only. An empty table is deliberately inactive. Never seed from a
-- request or a history restore. The operator owns the CAS and withdrawal list.
CREATE TABLE IF NOT EXISTS private_study_head (
  id INTEGER PRIMARY KEY CHECK(id=1),
  catalog TEXT NOT NULL CHECK(length(catalog)=64 AND catalog NOT GLOB '*[^0-9a-f]*'),
  cpin TEXT NOT NULL CHECK(length(cpin)=64 AND cpin NOT GLOB '*[^0-9a-f]*'),
  generation INTEGER NOT NULL CHECK(generation>0),
  withdrawals TEXT NOT NULL CHECK(json_valid(withdrawals) AND json_type(withdrawals)='array')
) STRICT;
-- CAS writers advance once per change and never lose an older withdrawal.
CREATE TRIGGER IF NOT EXISTS study_forward_only BEFORE UPDATE ON private_study_head
WHEN NEW.catalog<>OLD.catalog OR NEW.generation<>OLD.generation+1
  OR EXISTS (SELECT 1 FROM json_each(OLD.withdrawals) x
    WHERE NOT EXISTS (SELECT 1 FROM json_each(NEW.withdrawals) y WHERE x.value=y.value))
  OR EXISTS (SELECT 1 FROM json_each(NEW.withdrawals)
    WHERE type<>'text' OR length(value)<>64 OR value GLOB '*[^0-9a-f]*')
BEGIN
  SELECT RAISE(ABORT,'study update refused');
END;
CREATE TRIGGER IF NOT EXISTS study_retain_head BEFORE DELETE ON private_study_head
BEGIN
  SELECT RAISE(ABORT,'stop new study starts with the inactive pointer');
END;
