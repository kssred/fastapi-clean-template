GET_ENTRY = """
SELECT data
FROM cache_entries
WHERE key = ? AND expires_at > ?;
"""

SET_ENTRY = """
INSERT INTO cache_entries (key, data, expires_at, created_at)
VALUES (?, ?, ?, ?)
ON CONFLICT(key) DO UPDATE SET
    data = excluded.data,
    expires_at = excluded.expires_at;
"""

DELETE_ENTRY = "DELETE FROM cache_entries WHERE key = ?;"
DELETE_EXPIRED_ENTRIES = "DELETE FROM cache_entries WHERE expires_at <= ?;"
DELETE_EXPIRED_LOCKS = "DELETE FROM cache_locks WHERE expires_at <= ?;"

EVICT_ENTRIES = """
DELETE FROM cache_entries
WHERE rowid IN (
    SELECT rowid FROM cache_entries
    ORDER BY created_at, rowid
    LIMIT (SELECT max(0, (SELECT count(*) FROM cache_entries) - ?))
);
"""

GET_LOCK = "SELECT owner, expires_at FROM cache_locks WHERE key = ?;"
DELETE_LOCK = "DELETE FROM cache_locks WHERE key = ?;"
CONSUME_LOCK = """
DELETE FROM cache_locks
WHERE key = ? AND owner = ? AND expires_at > ?;
"""

CLAIM_CLEANUP = """
INSERT INTO cache_cleanup (id, last_run)
VALUES (1, ?)
ON CONFLICT(id) DO UPDATE SET last_run = excluded.last_run
WHERE cache_cleanup.last_run <= ?;
"""

GET_VERSION = """
SELECT version
FROM cache_versions
WHERE key = ?;
"""

CREATE_VERSION = """
INSERT INTO cache_versions (key, version)
VALUES (?, ?)
ON CONFLICT(key) DO NOTHING;
"""

INVALIDATE_VERSION = """
INSERT INTO cache_versions (key, version)
VALUES (?, ?)
ON CONFLICT(key) DO UPDATE SET
    version = excluded.version;
"""

ACQUIRE_LOCK = """
INSERT INTO cache_locks (key, owner, expires_at)
VALUES (?, ?, ?)
ON CONFLICT(key) DO UPDATE SET
    owner = excluded.owner,
    expires_at = excluded.expires_at
WHERE cache_locks.expires_at <= ?;
"""

RELEASE_LOCK = """
DELETE FROM cache_locks
WHERE key = ? AND owner = ?;
"""

CREATE_CACHE_ENTRIES = """
CREATE TABLE IF NOT EXISTS cache_entries (
    key TEXT PRIMARY KEY NOT NULL,
    data BLOB NOT NULL,
    expires_at INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cache_entries_expires_at
ON cache_entries(expires_at);
CREATE INDEX IF NOT EXISTS ix_cache_entries_created_at
ON cache_entries(created_at);
"""

CREATE_CACHE_LOCKS = """
CREATE TABLE IF NOT EXISTS cache_locks (
    key TEXT PRIMARY KEY NOT NULL,
    owner TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cache_locks_expires_at
ON cache_locks(expires_at);
"""

CREATE_CACHE_VERSIONS = """
CREATE TABLE IF NOT EXISTS cache_versions (
    key TEXT PRIMARY KEY NOT NULL,
    version TEXT NOT NULL
);
"""

INITIALIZE_DATABASE = f"""
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS cache_cleanup (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_run INTEGER NOT NULL
);

{CREATE_CACHE_ENTRIES}
{CREATE_CACHE_LOCKS}
{CREATE_CACHE_VERSIONS}
"""
