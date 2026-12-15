"""SQLite state file for pairing, credentials and connection metadata."""

from __future__ import annotations

import contextlib
import sqlite3
import threading
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS peers (
    node_id TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    fingerprint TEXT NOT NULL,
    address TEXT NOT NULL DEFAULT '',
    port INTEGER NOT NULL DEFAULT 7889,
    source TEXT NOT NULL DEFAULT 'manual',
    paired_at REAL,
    last_seen REAL,
    last_status_at REAL,
    neo_ready INTEGER,
    status_json TEXT,
    labels TEXT NOT NULL DEFAULT '[]',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS node_tokens (
    token_id TEXT PRIMARY KEY,
    peer_node_id TEXT NOT NULL REFERENCES peers(node_id) ON DELETE CASCADE,
    direction TEXT NOT NULL CHECK (direction IN ('inbound', 'outbound')),
    token_hash TEXT,
    credential_file TEXT,
    permissions TEXT NOT NULL DEFAULT '[]',
    created_at REAL NOT NULL,
    expires_at REAL,
    revoked_at REAL,
    last_used_at REAL,
    origin TEXT NOT NULL DEFAULT 'pairing'
);
CREATE INDEX IF NOT EXISTS node_tokens_peer
    ON node_tokens(peer_node_id, direction, revoked_at);

CREATE TABLE IF NOT EXISTS pairing_codes (
    code_id TEXT PRIMARY KEY,
    code_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    consumed_at REAL,
    consumed_by TEXT
);

CREATE TABLE IF NOT EXISTS pairing_sessions (
    id TEXT PRIMARY KEY,
    peer_node_id TEXT NOT NULL,
    completion_hash TEXT NOT NULL,
    inbound_token_id TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    completed_at REAL
);

CREATE TABLE IF NOT EXISTS admin_credentials (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    token_hash TEXT NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_tokens (
    token_id TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    token_hash TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('persistent', 'expiring', 'once')),
    created_at REAL NOT NULL,
    expires_at REAL,
    max_uses INTEGER,
    uses INTEGER NOT NULL DEFAULT 0,
    revoked_at REAL,
    fixed_node_id TEXT,
    labels TEXT NOT NULL DEFAULT '[]',
    last_used_at REAL
);
CREATE INDEX IF NOT EXISTS agent_tokens_hash ON agent_tokens(token_hash);

CREATE TABLE IF NOT EXISTS local_connections (
    id TEXT PRIMARY KEY,
    agent_token_id TEXT NOT NULL REFERENCES agent_tokens(token_id),
    target_kind TEXT NOT NULL CHECK (target_kind IN ('local', 'remote')),
    target_node_id TEXT NOT NULL,
    target_name TEXT NOT NULL DEFAULT '',
    connection_hash TEXT NOT NULL,
    remote_credential_file TEXT,
    remote_connection_id TEXT,
    remote_expires_at REAL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    closed_at REAL,
    last_used_at REAL,
    upstream_session_id TEXT
);

CREATE TABLE IF NOT EXISTS peer_connections (
    id TEXT PRIMARY KEY,
    peer_node_id TEXT NOT NULL,
    parent_token_id TEXT NOT NULL REFERENCES node_tokens(token_id),
    connection_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    revoked_at REAL,
    last_used_at REAL,
    upstream_session_id TEXT
);
CREATE INDEX IF NOT EXISTS peer_connections_hash
    ON peer_connections(connection_hash);
"""


class StorageError(RuntimeError):
    """Raised when the state file cannot be opened or has an unknown schema."""


class Database:
    """Small SQLite wrapper shared by node services and the CLI.

    WAL mode plus a busy timeout lets the in-container node and a short-lived
    ``docker compose exec`` administration command share the file safely. The
    lock only serialises callers inside one process.
    """

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._lock = threading.RLock()
        try:
            self._connection = sqlite3.connect(
                self.path, check_same_thread=False, timeout=10.0
            )
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA foreign_keys=ON")
            self._connection.execute("PRAGMA busy_timeout=10000")
            self._connection.executescript(SCHEMA)
            row = self.query_one("SELECT value FROM meta WHERE key='schema_version'")
            if row is None:
                with self.transaction() as connection:
                    connection.execute(
                        "INSERT INTO meta(key, value) VALUES('schema_version', ?)",
                        (SCHEMA_VERSION,),
                    )
            elif row["value"] != SCHEMA_VERSION:
                raise StorageError(
                    f"state schema {row['value']} is not supported by this node"
                )
        except sqlite3.Error as exc:
            raise StorageError(f"cannot open state database {self.path}: {exc}") from exc
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def execute(self, sql: str, parameters: Sequence[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._connection.execute(sql, parameters)

    def query_one(
        self, sql: str, parameters: Sequence[Any] = ()
    ) -> sqlite3.Row | None:
        with self._lock:
            return self._connection.execute(sql, parameters).fetchone()

    def query_all(
        self, sql: str, parameters: Sequence[Any] = ()
    ) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._connection.execute(sql, parameters).fetchall())

    @contextlib.contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run statements atomically; ``BEGIN IMMEDIATE`` reserves the writer slot."""
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except BaseException:
                self._connection.rollback()
                raise
            else:
                self._connection.commit()

    def close(self) -> None:
        with self._lock:
            self._connection.close()
