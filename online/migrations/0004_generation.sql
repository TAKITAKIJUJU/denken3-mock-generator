-- Sidecars preserve old nine-column jobs, ready plans and attempt history.
CREATE TABLE generation_work (
  job TEXT PRIMARY KEY,
  owner TEXT NOT NULL,
  subject TEXT NOT NULL CHECK(subject IN ('theory','power','law')),
  catalog TEXT NOT NULL CHECK(length(catalog)=64),
  seed INTEGER NOT NULL CHECK(seed BETWEEN 0 AND 2147483647),
  requested INTEGER NOT NULL,
  FOREIGN KEY(owner,job) REFERENCES generation_jobs(owner,id)
) STRICT;
CREATE INDEX generation_queue ON generation_work(owner,subject,requested);
CREATE INDEX generation_recent ON generation_jobs(owner,updated);
CREATE INDEX generation_retry ON generation_jobs(owner,retry_of);
CREATE TRIGGER immutable_generation_work BEFORE UPDATE ON generation_work
BEGIN
  SELECT RAISE(ABORT,'immutable generation input');
END;

-- Each reservation spends one bounded local run, including failed/abandoned work.
CREATE TABLE generation_leases (
  lease TEXT PRIMARY KEY,
  owner TEXT NOT NULL,
  job TEXT NOT NULL,
  claimed INTEGER NOT NULL,
  expires INTEGER NOT NULL CHECK(expires > claimed AND expires <= claimed+120),
  input_sha TEXT NOT NULL CHECK(length(input_sha)=64),
  code_sha TEXT NOT NULL CHECK(length(code_sha)=64),
  event TEXT,
  output_sha TEXT CHECK(output_sha IS NULL OR length(output_sha)=64),
  checked INTEGER,
  finished INTEGER,
  CHECK(checked IS NULL OR (checked>=claimed AND checked<expires AND output_sha IS NOT NULL)),
  CHECK(finished IS NULL OR (finished>=coalesce(checked,claimed) AND finished<expires)),
  FOREIGN KEY(owner,job) REFERENCES generation_jobs(owner,id),
  FOREIGN KEY(job) REFERENCES generation_work(job)
) STRICT;
CREATE INDEX generation_window ON generation_leases(claimed);
CREATE INDEX generation_attempts ON generation_leases(owner,job,claimed);
