-- WITNESS Persistent Memory Schema (SQLite 3 + WAL)
-- Portable across WITNESS App, WITNESS One (robot), and WITNESS Model (PS5).

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    tier TEXT NOT NULL CHECK (tier IN ('long_term', 'episodic', 'game_session', 'ephemeral')),
    category TEXT NOT NULL CHECK (category IN (
        'preference', 'episodic', 'game_history', 'inside_joke',
        'project', 'interest', 'cross_device_sync', 'conversation_turn'
    )),
    content TEXT NOT NULL,
    summary TEXT,
    source_embodiment TEXT NOT NULL CHECK (source_embodiment IN (
        'original', 'app', 'robot', 'ps5', 'imported', 'system'
    )),
    source_kind TEXT NOT NULL CHECK (source_kind IN (
        'user_explicit', 'user_approved', 'inferred', 'game_event',
        'session_log', 'imported_archive'
    )),
    provenance_json TEXT NOT NULL,
    confidence REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    confirmed INTEGER NOT NULL DEFAULT 0 CHECK (confirmed IN (0, 1)),
    game_id TEXT,
    session_id TEXT,
    tags_json TEXT NOT NULL DEFAULT '[]',
    sensitivity TEXT NOT NULL DEFAULT 'normal' CHECK (sensitivity IN ('normal', 'private', 'pinned')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    expires_at TEXT,
    deleted INTEGER NOT NULL DEFAULT 0 CHECK (deleted IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_memories_tier_active ON memories (tier, deleted, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_memories_category ON memories (category, deleted);
CREATE INDEX IF NOT EXISTS idx_memories_game ON memories (game_id, deleted);
CREATE INDEX IF NOT EXISTS idx_memories_session ON memories (session_id, deleted);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    embodiment TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('face_to_face', 'game_copilot')),
    game_id TEXT,
    active_cartridge TEXT,
    model_id TEXT,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    summary TEXT
);

CREATE TABLE IF NOT EXISTS game_sessions (
    id TEXT PRIMARY KEY,
    game_id TEXT NOT NULL,
    game_title TEXT NOT NULL,
    genre TEXT,
    context_source TEXT NOT NULL,
    spoiler_level TEXT NOT NULL CHECK (spoiler_level IN ('off', 'gentle', 'strict')),
    defeat_count INTEGER NOT NULL DEFAULT 0,
    trophy_count INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    started_at TEXT NOT NULL,
    last_event_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT,
    outcome TEXT NOT NULL CHECK (outcome IN ('allowed', 'denied', 'info', 'error')),
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log (timestamp DESC);

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('schema_version', '1.0.0');
INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('identity_id', 'witness.core.avd');
