"""Authentication, pairing state and connection credential lifecycle."""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any

from multi_neo.auth.tokens import (
    PEER_PERMISSIONS,
    PairingCode,
    Token,
    TokenError,
    hash_token,
    new_pairing_code,
    new_token,
    parse_pairing_code,
    parse_token,
    token_matches,
)
from multi_neo.config import Settings
from multi_neo.identity import NodeIdentity
from multi_neo.storage import Database

ACTIVE_NODE_TOKEN = "revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)"


class AuthError(RuntimeError):
    """A credential or requested operation was rejected."""

    status_code = 401
    code = "unauthorized"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class BadRequest(AuthError):
    status_code = 400
    code = "bad_request"


class InvalidCredential(AuthError):
    status_code = 401
    code = "invalid_credential"


class ExpiredCredential(AuthError):
    status_code = 401
    code = "expired_credential"


class Forbidden(AuthError):
    status_code = 403
    code = "forbidden"


class NotFoundError(AuthError):
    status_code = 404
    code = "not_found"


class ConflictError(AuthError):
    status_code = 409
    code = "conflict"


class ServiceUnavailable(AuthError):
    status_code = 503
    code = "unavailable"


def _json(values: tuple[str, ...] | list[str]) -> str:
    return json.dumps(list(values))


def _loads(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except ValueError:
        return []
    return [str(item) for item in parsed] if isinstance(parsed, list) else []


def _row_dict(row: Any) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


class AuthService:
    """Owns every credential the node issues or stores.

    Inbound peer tokens and connection credentials are stored as hashes. A
    token issued by another node is stored as a raw value in a private file
    under the credentials directory, because this node must present it later.
    """

    def __init__(self, database: Database, settings: Settings, identity: NodeIdentity):
        self.database = database
        self.settings = settings
        self.identity = identity
        self.settings.credentials_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def now() -> float:
        return time.time()

    def _credential_path(self, token_id: str) -> Path:
        return self.settings.credentials_dir / f"{token_id}.token"

    def _write_credential(self, token_id: str, raw: str) -> Path:
        path = self._credential_path(token_id)
        descriptor = os.open(
            path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600
        )
        with os.fdopen(descriptor, "w") as handle:
            handle.write(raw + "\n")
        path.chmod(0o600)
        return path

    def _read_credential(self, token_id: str) -> str | None:
        try:
            return self._credential_path(token_id).read_text().strip()
        except OSError:
            return None

    def _delete_credential(self, token_id: str) -> None:
        try:
            self._credential_path(token_id).unlink()
        except FileNotFoundError:
            pass

    # -- administrator ---------------------------------------------------
    def admin_initialized(self) -> bool:
        return self.database.query_one("SELECT 1 FROM admin_credentials WHERE id=1") is not None

    def ensure_admin_token(self, initial: str | None = None) -> str | None:
        """Existing credentials always win, even when the local copy is missing."""
        if self.admin_initialized():
            try:
                return self.settings.admin_token_path.read_text().strip()
            except OSError:
                return None
        return self._store_admin_token(initial, replace=False)

    def _store_admin_token(self, raw: str | None, *, replace: bool) -> str:
        if raw is None:
            raw = new_token("admin").raw
        elif not re.fullmatch(r"[A-Za-z0-9._~+/-]{24,256}", raw) or raw.startswith(
            ("nhweb_", "nhsetup_", "nha_", "nhp_", "nhc_", "nhpair_")
        ):
            raise ValueError("Use 24–256 characters (A-Z, a-z, 0-9, ._~+/-) and no reserved prefix.")
        sql = "INSERT INTO admin_credentials(id, token_hash, updated_at) VALUES(1, ?, ?)"
        if replace:
            sql += " ON CONFLICT(id) DO UPDATE SET token_hash=excluded.token_hash, updated_at=excluded.updated_at"
        with self.database.transaction() as connection:
            connection.execute(sql, (hash_token(raw), self.now()))
            self._write_admin_file(raw)
        return raw

    def _write_admin_file(self, raw: str) -> None:
        path = self.settings.admin_token_path
        descriptor = os.open(
            path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600
        )
        with os.fdopen(descriptor, "w") as handle:
            handle.write(raw + "\n")
        path.chmod(0o600)

    def verify_admin_token(self, raw: str | None) -> None:
        if not raw:
            raise InvalidCredential("administrator token is required")
        row = self.database.query_one("SELECT token_hash FROM admin_credentials WHERE id=1")
        if row is None or not token_matches(raw, row["token_hash"]):
            raise InvalidCredential("administrator token is invalid")

    def reset_admin_token(self, raw: str | None = None) -> str:
        """Rotate the administrator token; only local container access can do this."""
        return self._store_admin_token(raw, replace=True)

    # -- pairing codes ---------------------------------------------------
    def create_pairing_code(self, ttl_seconds: int | None = None) -> PairingCode:
        ttl = ttl_seconds or self.settings.pairing_ttl_seconds
        code = new_pairing_code()
        now = self.now()
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO pairing_codes(code_id, code_hash, created_at, expires_at) "
                "VALUES(?, ?, ?, ?)",
                (code.code_id, code.code_hash, now, now + ttl),
            )
        return code

    def consume_pairing_code(self, raw: str, peer_node_id: str) -> None:
        try:
            parse_pairing_code(raw)
        except TokenError as exc:
            raise InvalidCredential(str(exc)) from exc
        now = self.now()
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM pairing_codes WHERE code_id=?",
                (parse_pairing_code(raw).code_id,),
            ).fetchone()
            if row is None or not token_matches(raw, row["code_hash"]):
                raise InvalidCredential("pairing code is invalid")
            if row["consumed_at"] is not None:
                raise ConflictError("pairing code was already used")
            if row["expires_at"] <= now:
                raise ExpiredCredential("pairing code has expired")
            cursor = connection.execute(
                "UPDATE pairing_codes SET consumed_at=?, consumed_by=? "
                "WHERE code_id=? AND consumed_at IS NULL AND expires_at > ?",
                (now, peer_node_id, row["code_id"], now),
            )
            if cursor.rowcount != 1:
                raise ConflictError("pairing code was already used")

    # -- peers -----------------------------------------------------------
    def peer_certificate_path(self, node_id: str) -> Path:
        return self.settings.peers_dir / f"{node_id}.pem"

    def save_peer_certificate(self, node_id: str, certificate_pem: str) -> Path:
        path = self.peer_certificate_path(node_id)
        path.write_text(certificate_pem)
        path.chmod(0o600)
        return path

    def peer_certificate(self, node_id: str) -> str | None:
        try:
            return self.peer_certificate_path(node_id).read_text()
        except OSError:
            return None

    def get_peer(self, node_id: str) -> dict[str, Any] | None:
        return _row_dict(
            self.database.query_one("SELECT * FROM peers WHERE node_id=?", (node_id,))
        )

    def list_peers(self) -> list[dict[str, Any]]:
        rows = self.database.query_all("SELECT * FROM peers ORDER BY name, node_id")
        result = []
        now = self.now()
        for row in rows:
            peer = dict(row)
            inbound = self.database.query_one(
                f"SELECT token_id FROM node_tokens WHERE peer_node_id=? AND direction='inbound' "
                f"AND {ACTIVE_NODE_TOKEN} ORDER BY created_at DESC LIMIT 1",
                (peer["node_id"], now),
            )
            outbound = self.database.query_one(
                f"SELECT token_id FROM node_tokens WHERE peer_node_id=? AND direction='outbound' "
                f"AND {ACTIVE_NODE_TOKEN} ORDER BY created_at DESC LIMIT 1",
                (peer["node_id"], now),
            )
            peer["can_access_peer"] = outbound is not None
            peer["peer_can_access_us"] = inbound is not None
            if inbound is not None and outbound is not None:
                peer["pair_state"] = "paired"
            elif inbound is not None or outbound is not None:
                peer["pair_state"] = "partial"
            else:
                peer["pair_state"] = "unpaired"
            peer["labels"] = _loads(peer.get("labels"))
            peer["status"] = json.loads(peer["status_json"]) if peer.get("status_json") else None
            peer["status_fresh"] = bool(
                peer.get("last_status_at")
                and now - peer["last_status_at"] <= self.settings.status_expiry_seconds
            )
            result.append(peer)
        return result

    def upsert_peer(
        self,
        node_id: str,
        *,
        name: str,
        fingerprint: str,
        address: str,
        port: int,
        source: str,
        labels: list[str] | None = None,
    ) -> dict[str, Any]:
        if node_id == self.identity.node_id:
            raise ConflictError("a node cannot pair with itself; copied node data?")
        existing = self.get_peer(node_id)
        if existing is not None and existing["fingerprint"] != fingerprint:
            raise ConflictError(
                "peer identity fingerprint changed; verify the node and forget the old entry first"
            )
        now = self.now()
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO peers(node_id, name, fingerprint, address, port, source, labels, last_seen) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(node_id) DO UPDATE SET name=excluded.name, address=excluded.address, "
                "port=excluded.port, source=excluded.source, last_seen=excluded.last_seen",
                (
                    node_id,
                    name,
                    fingerprint,
                    address,
                    port,
                    source,
                    _json(labels or []),
                    now,
                ),
            )
        return self.get_peer(node_id) or {}

    def update_peer_address(self, node_id: str, address: str, port: int) -> None:
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE peers SET address=?, port=?, last_seen=? WHERE node_id=?",
                (address, port, self.now(), node_id),
            )

    def mark_paired(self, node_id: str) -> None:
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE peers SET paired_at=COALESCE(paired_at, ?), last_seen=? WHERE node_id=?",
                (self.now(), self.now(), node_id),
            )

    def record_peer_status(
        self, node_id: str, ready: bool, payload: dict[str, Any]
    ) -> None:
        now = self.now()
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE peers SET last_status_at=?, last_seen=?, neo_ready=?, status_json=? "
                "WHERE node_id=?",
                (now, now, int(ready), json.dumps(payload, sort_keys=True), node_id),
            )

    def forget_peer(self, node_id: str) -> None:
        """Revoke both directions and delete the peer's stored identity."""
        self.revoke_peer_tokens(node_id)
        with self.database.transaction() as connection:
            connection.execute("DELETE FROM peers WHERE node_id=?", (node_id,))
        try:
            self.peer_certificate_path(node_id).unlink()
        except FileNotFoundError:
            pass

    # -- peer node tokens ------------------------------------------------
    def issue_inbound_peer_token(
        self,
        peer_node_id: str,
        *,
        permissions: tuple[str, ...] = PEER_PERMISSIONS,
        expires_at: float | None = None,
        origin: str = "pairing",
    ) -> Token:
        token = new_token("peer")
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO node_tokens(token_id, peer_node_id, direction, token_hash, "
                "permissions, created_at, expires_at, origin) VALUES(?, ?, 'inbound', ?, ?, ?, ?, ?)",
                (
                    token.token_id,
                    peer_node_id,
                    token.token_hash,
                    _json(list(permissions)),
                    self.now(),
                    expires_at,
                    origin,
                ),
            )
        return token

    def verify_inbound_peer_token(self, raw: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
        if not raw:
            raise InvalidCredential("peer token is required")
        try:
            parsed = parse_token(raw)
        except TokenError as exc:
            raise InvalidCredential(str(exc)) from exc
        if parsed.kind != "peer":
            raise InvalidCredential("a peer token is required")
        row = self.database.query_one(
            "SELECT * FROM node_tokens WHERE token_id=? AND direction='inbound'",
            (parsed.token_id,),
        )
        if row is None or not token_matches(raw, row["token_hash"]):
            raise InvalidCredential("peer token is invalid")
        now = self.now()
        if row["revoked_at"] is not None:
            raise InvalidCredential("peer token was revoked")
        if row["expires_at"] is not None and row["expires_at"] <= now:
            raise ExpiredCredential("peer token has expired")
        peer = self.get_peer(row["peer_node_id"])
        if peer is None:
            raise InvalidCredential("peer token has no peer")
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE node_tokens SET last_used_at=? WHERE token_id=?",
                (now, parsed.token_id),
            )
        return dict(row), peer

    def store_outbound_peer_token(
        self,
        peer_node_id: str,
        raw: str,
        *,
        permissions: list[str] | None = None,
        expires_at: float | None = None,
        origin: str = "pairing",
    ) -> None:
        try:
            parsed = parse_token(raw)
        except TokenError as exc:
            raise InvalidCredential(f"peer returned a malformed token: {exc}") from exc
        if parsed.kind != "peer":
            raise InvalidCredential("peer returned a non-peer token")
        self.revoke_outbound_peer_tokens(peer_node_id)
        path = self._write_credential(parsed.token_id, raw)
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO node_tokens(token_id, peer_node_id, direction, credential_file, "
                "permissions, created_at, expires_at, origin) VALUES(?, ?, 'outbound', ?, ?, ?, ?, ?)",
                (
                    parsed.token_id,
                    peer_node_id,
                    str(path),
                    _json(permissions or []),
                    self.now(),
                    expires_at,
                    origin,
                ),
            )

    def active_outbound_peer_token(self, peer_node_id: str) -> dict[str, Any] | None:
        row = self.database.query_one(
            f"SELECT * FROM node_tokens WHERE peer_node_id=? AND direction='outbound' "
            f"AND {ACTIVE_NODE_TOKEN} ORDER BY created_at DESC LIMIT 1",
            (peer_node_id, self.now()),
        )
        if row is None:
            return None
        peer_token = dict(row)
        raw = self._read_credential(peer_token["token_id"])
        if not raw:
            self.revoke_peer_token(peer_token["token_id"])
            return None
        peer_token["raw"] = raw
        return peer_token

    def revoke_peer_token(self, token_id: str) -> None:
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE node_tokens SET revoked_at=? WHERE token_id=? AND revoked_at IS NULL",
                (self.now(), token_id),
            )
        self._delete_credential(token_id)

    def revoke_outbound_peer_tokens(self, peer_node_id: str) -> None:
        rows = self.database.query_all(
            "SELECT token_id FROM node_tokens WHERE peer_node_id=? AND direction='outbound' "
            "AND revoked_at IS NULL",
            (peer_node_id,),
        )
        for row in rows:
            self.revoke_peer_token(row["token_id"])

    def revoke_peer_tokens(self, peer_node_id: str) -> None:
        rows = self.database.query_all(
            "SELECT token_id FROM node_tokens WHERE peer_node_id=? AND revoked_at IS NULL",
            (peer_node_id,),
        )
        for row in rows:
            self.revoke_peer_token(row["token_id"])
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE peer_connections SET revoked_at=? WHERE peer_node_id=? AND revoked_at IS NULL",
                (self.now(), peer_node_id),
            )

    # -- agent tokens ----------------------------------------------------
    def create_agent_token(
        self,
        *,
        name: str = "",
        ttl_seconds: int | None = None,
        once: bool = False,
        fixed_node_id: str | None = None,
        labels: list[str] | None = None,
    ) -> tuple[Token, dict[str, Any]]:
        token = new_token("agent")
        now = self.now()
        if once:
            kind, max_uses = "once", 1
        elif ttl_seconds:
            kind, max_uses = "expiring", None
        else:
            kind, max_uses = "persistent", None
        expires_at = now + ttl_seconds if ttl_seconds else None
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO agent_tokens(token_id, name, token_hash, kind, created_at, "
                "expires_at, max_uses, fixed_node_id, labels) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    token.token_id,
                    name,
                    token.token_hash,
                    kind,
                    now,
                    expires_at,
                    max_uses,
                    fixed_node_id,
                    _json(labels or []),
                ),
            )
        row = self.database.query_one(
            "SELECT * FROM agent_tokens WHERE token_id=?", (token.token_id,)
        )
        return token, self._public_agent_row(row)

    @staticmethod
    def _public_agent_row(row: Any) -> dict[str, Any]:
        result = dict(row)
        result.pop("token_hash", None)
        result["labels"] = _loads(result.get("labels"))
        return result

    def verify_agent_token(self, raw: str | None) -> dict[str, Any]:
        if not raw:
            raise InvalidCredential("agent token is required")
        try:
            parsed = parse_token(raw)
        except TokenError as exc:
            raise InvalidCredential(str(exc)) from exc
        if parsed.kind != "agent":
            raise InvalidCredential("an agent token is required")
        row = self.database.query_one(
            "SELECT * FROM agent_tokens WHERE token_id=?", (parsed.token_id,)
        )
        if row is None or not token_matches(raw, row["token_hash"]):
            raise InvalidCredential("agent token is invalid")
        return self.validate_agent_token_id(parsed.token_id)

    def consume_agent_token(self, raw: str | None) -> dict[str, Any]:
        row = self.verify_agent_token(raw)
        token_id = row["token_id"]
        now = self.now()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE agent_tokens SET uses=uses+1, last_used_at=? WHERE token_id=? "
                "AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?) "
                "AND (max_uses IS NULL OR uses < max_uses)",
                (now, token_id, now),
            )
            if cursor.rowcount != 1:
                current = connection.execute(
                    "SELECT * FROM agent_tokens WHERE token_id=?", (token_id,)
                ).fetchone()
                if current is not None and current["revoked_at"] is not None:
                    raise InvalidCredential("agent token was revoked")
                if current is not None and current["expires_at"] is not None and current["expires_at"] <= now:
                    raise ExpiredCredential("agent token has expired")
                raise ConflictError("agent token was already used")
        return row

    def validate_agent_token_id(self, token_id: str) -> dict[str, Any]:
        row = self.database.query_one(
            "SELECT * FROM agent_tokens WHERE token_id=?", (token_id,)
        )
        if row is None:
            raise InvalidCredential("agent token no longer exists")
        if row["revoked_at"] is not None:
            raise InvalidCredential("agent token was revoked")
        if row["expires_at"] is not None and row["expires_at"] <= self.now():
            raise ExpiredCredential("agent token has expired")
        return self._public_agent_row(row)

    def list_agent_tokens(self) -> list[dict[str, Any]]:
        rows = self.database.query_all("SELECT * FROM agent_tokens ORDER BY created_at DESC")
        return [self._public_agent_row(row) for row in rows]

    def revoke_agent_token(self, token_id: str) -> bool:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE agent_tokens SET revoked_at=? WHERE token_id=? AND revoked_at IS NULL",
                (self.now(), token_id),
            )
            connection.execute(
                "UPDATE local_connections SET closed_at=? WHERE agent_token_id=? AND closed_at IS NULL",
                (self.now(), token_id),
            )
        return cursor.rowcount == 1

    # -- local connections ----------------------------------------------
    def create_local_connection(
        self,
        agent_token: dict[str, Any],
        *,
        target_kind: str,
        target_node_id: str,
        target_name: str,
        remote_credential: str | None = None,
        remote_connection_id: str | None = None,
        remote_expires_at: float | None = None,
        ttl_seconds: int | None = None,
    ) -> tuple[dict[str, Any], str]:
        connection_token = new_token("connection")
        connection_id = secrets.token_hex(16)
        now = self.now()
        expires_at = now + (ttl_seconds or self.settings.connection_ttl_seconds)
        if agent_token.get("expires_at"):
            expires_at = min(expires_at, agent_token["expires_at"])
        if remote_expires_at:
            expires_at = min(expires_at, remote_expires_at)
        credential_file = None
        if remote_credential:
            credential_file = str(self._write_credential(connection_token.token_id, remote_credential))
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO local_connections(id, agent_token_id, target_kind, target_node_id, "
                "target_name, connection_hash, remote_credential_file, remote_connection_id, "
                "remote_expires_at, created_at, expires_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    connection_id,
                    agent_token["token_id"],
                    target_kind,
                    target_node_id,
                    target_name,
                    connection_token.token_hash,
                    credential_file,
                    remote_connection_id,
                    remote_expires_at,
                    now,
                    expires_at,
                ),
            )
        row = self.database.query_one(
            "SELECT * FROM local_connections WHERE id=?", (connection_id,)
        )
        return dict(row), connection_token.raw

    def verify_local_connection(self, raw: str | None) -> dict[str, Any]:
        if not raw:
            raise InvalidCredential("connection token is required")
        try:
            parsed = parse_token(raw)
        except TokenError as exc:
            raise InvalidCredential(str(exc)) from exc
        if parsed.kind != "connection":
            raise InvalidCredential("a connection token is required")
        row = self.database.query_one(
            "SELECT * FROM local_connections WHERE connection_hash=?",
            (hash_token(raw),),
        )
        if row is None or not token_matches(raw, row["connection_hash"]):
            raise InvalidCredential("connection token is invalid")
        now = self.now()
        if row["closed_at"] is not None:
            raise InvalidCredential("connection is closed")
        if row["expires_at"] <= now:
            raise ExpiredCredential("connection has expired")
        self.validate_agent_token_id(row["agent_token_id"])
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE local_connections SET last_used_at=? WHERE id=?", (now, row["id"])
            )
        return dict(row)

    def remote_connection_credential(self, connection: dict[str, Any]) -> str | None:
        path = connection.get("remote_credential_file")
        if not path:
            return None
        try:
            return Path(path).read_text().strip()
        except OSError:
            return None

    def close_local_connection(self, connection_id: str) -> bool:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE local_connections SET closed_at=? WHERE id=? AND closed_at IS NULL",
                (self.now(), connection_id),
            )
        return cursor.rowcount == 1

    def bind_local_upstream_session(self, connection_id: str, session_id: str) -> None:
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE local_connections SET upstream_session_id=? WHERE id=?",
                (session_id, connection_id),
            )

    def check_local_session(self, connection: dict[str, Any], session_id: str | None) -> None:
        bound = connection.get("upstream_session_id")
        if session_id and bound and session_id != bound:
            raise Forbidden("MCP session does not belong to this connection")
        if session_id and not bound:
            self.bind_local_upstream_session(connection["id"], session_id)

    # -- peer connections ------------------------------------------------
    def issue_peer_connection(
        self, peer_node_id: str, parent_token_id: str, ttl_seconds: int | None = None
    ) -> tuple[dict[str, Any], str]:
        parent = self.database.query_one(
            "SELECT * FROM node_tokens WHERE token_id=? AND direction='inbound'",
            (parent_token_id,),
        )
        if parent is None or parent["peer_node_id"] != peer_node_id:
            raise Forbidden("peer token does not belong to this peer")
        now = self.now()
        if parent["revoked_at"] is not None:
            raise InvalidCredential("peer token was revoked")
        if parent["expires_at"] is not None and parent["expires_at"] <= now:
            raise ExpiredCredential("peer token has expired")
        expires_at = now + (ttl_seconds or self.settings.connection_ttl_seconds)
        if parent["expires_at"] is not None:
            expires_at = min(expires_at, parent["expires_at"])
        token = new_token("connection")
        connection_id = secrets.token_hex(16)
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO peer_connections(id, peer_node_id, parent_token_id, "
                "connection_hash, created_at, expires_at) VALUES(?, ?, ?, ?, ?, ?)",
                (
                    connection_id,
                    peer_node_id,
                    parent_token_id,
                    token.token_hash,
                    now,
                    expires_at,
                ),
            )
        row = self.database.query_one(
            "SELECT * FROM peer_connections WHERE id=?", (connection_id,)
        )
        return dict(row), token.raw

    def verify_peer_connection(self, raw: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
        if not raw:
            raise InvalidCredential("connection token is required")
        try:
            parsed = parse_token(raw)
        except TokenError as exc:
            raise InvalidCredential(str(exc)) from exc
        if parsed.kind != "connection":
            raise InvalidCredential("a connection token is required")
        row = self.database.query_one(
            "SELECT * FROM peer_connections WHERE connection_hash=?",
            (hash_token(raw),),
        )
        if row is None or not token_matches(raw, row["connection_hash"]):
            raise InvalidCredential("connection token is invalid")
        now = self.now()
        if row["revoked_at"] is not None:
            raise InvalidCredential("connection was revoked")
        if row["expires_at"] <= now:
            raise ExpiredCredential("connection has expired")
        parent = self.database.query_one(
            "SELECT * FROM node_tokens WHERE token_id=?", (row["parent_token_id"],)
        )
        if parent is None or parent["revoked_at"] is not None:
            raise InvalidCredential("the node authorization for this connection was revoked")
        if parent["expires_at"] is not None and parent["expires_at"] <= now:
            raise ExpiredCredential("the node authorization for this connection has expired")
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE peer_connections SET last_used_at=? WHERE id=?", (now, row["id"])
            )
        return dict(row), dict(parent)

    def bind_peer_upstream_session(self, connection_id: str, session_id: str) -> None:
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE peer_connections SET upstream_session_id=? WHERE id=?",
                (session_id, connection_id),
            )

    def check_peer_session(self, connection: dict[str, Any], session_id: str | None) -> None:
        bound = connection.get("upstream_session_id")
        if session_id and bound and session_id != bound:
            raise Forbidden("MCP session does not belong to this connection")
        if session_id and not bound:
            self.bind_peer_upstream_session(connection["id"], session_id)

    def revoke_peer_connection(self, connection_id: str) -> None:
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE peer_connections SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
                (self.now(), connection_id),
            )

    # -- pairing sessions ------------------------------------------------
    def create_pairing_session(
        self, peer_node_id: str, inbound_token_id: str, ttl_seconds: int | None = None
    ) -> str:
        completion = secrets.token_urlsafe(32)
        now = self.now()
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO pairing_sessions(id, peer_node_id, completion_hash, "
                "inbound_token_id, created_at, expires_at) VALUES(?, ?, ?, ?, ?, ?)",
                (
                    secrets.token_hex(16),
                    peer_node_id,
                    hash_token(completion),
                    inbound_token_id,
                    now,
                    now + (ttl_seconds or self.settings.pairing_ttl_seconds),
                ),
            )
        return completion

    def complete_pairing_session(self, peer_node_id: str, completion: str) -> None:
        now = self.now()
        with self.database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM pairing_sessions WHERE peer_node_id=? AND completed_at IS NULL",
                (peer_node_id,),
            ).fetchall()
            matched = next(
                (row for row in rows if token_matches(completion, row["completion_hash"])),
                None,
            )
            if matched is None:
                raise InvalidCredential("pairing completion secret is invalid")
            if matched["expires_at"] <= now:
                raise ExpiredCredential("pairing session has expired")
            cursor = connection.execute(
                "UPDATE pairing_sessions SET completed_at=? WHERE id=? AND completed_at IS NULL",
                (now, matched["id"]),
            )
            if cursor.rowcount != 1:
                raise ConflictError("pairing session was already completed")

    def cleanup(self) -> dict[str, int]:
        """Close expired connections and discard expired one-time material."""
        now = self.now()
        with self.database.transaction() as connection:
            closed = connection.execute(
                "UPDATE local_connections SET closed_at=? WHERE closed_at IS NULL AND expires_at <= ?",
                (now, now),
            ).rowcount
            revoked = connection.execute(
                "UPDATE peer_connections SET revoked_at=? WHERE revoked_at IS NULL AND expires_at <= ?",
                (now, now),
            ).rowcount
            codes = connection.execute(
                "DELETE FROM pairing_codes WHERE expires_at <= ?", (now,)
            ).rowcount
            sessions = connection.execute(
                "DELETE FROM pairing_sessions WHERE expires_at <= ?", (now,)
            ).rowcount
        return {
            "local_connections_closed": closed,
            "peer_connections_revoked": revoked,
            "pairing_codes_removed": codes,
            "pairing_sessions_removed": sessions,
        }
