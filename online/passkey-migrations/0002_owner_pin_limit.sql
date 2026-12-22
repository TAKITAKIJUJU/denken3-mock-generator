CREATE TABLE IF NOT EXISTS owner_pin_limit (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    attempts INTEGER NOT NULL CHECK (attempts BETWEEN 0 AND 5),
    retry_at INTEGER NOT NULL,
    generation INTEGER NOT NULL
);

INSERT OR IGNORE INTO owner_pin_limit (id, attempts, retry_at, generation)
VALUES (1, 0, 0, 0);
