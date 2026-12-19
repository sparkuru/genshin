"""Token formats and hashing shared by peer, agent, connection and admin auth."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

TOKEN_PREFIX = "nh"
TOKEN_KINDS = {
    "p": "peer",
    "a": "agent",
    "c": "connection",
    "d": "admin",
}
KIND_LETTERS = {value: key for key, value in TOKEN_KINDS.items()}
TOKEN_ID_BYTES = 8
SECRET_BYTES = 32
TOKEN_PATTERN = re.compile(
    r"^nh([pacd])_([0-9a-f]{16})_([A-Za-z0-9_-]{43})$"
)
PAIRING_PATTERN = re.compile(
    r"^nhpair_([0-9a-f]{16})_([A-Za-z0-9_-]{43})$"
)

PERM_STATUS = "status"
PERM_RESOURCES = "resources"
PERM_MCP = "mcp"
PEER_PERMISSIONS = (PERM_STATUS, PERM_RESOURCES, PERM_MCP)


class TokenError(ValueError):
    """Raised when a token is malformed."""


@dataclass(frozen=True)
class Token:
    """A generated or parsed bearer token."""

    kind: str
    token_id: str
    secret: str
    raw: str

    @property
    def token_hash(self) -> str:
        return hash_token(self.raw)


def new_token(kind: str) -> Token:
    """Generate a high-entropy token for ``peer``, ``agent``, ``connection`` or ``admin``."""
    try:
        letter = KIND_LETTERS[kind]
    except KeyError as exc:
        raise TokenError(f"unknown token kind {kind!r}") from exc
    token_id = secrets.token_hex(TOKEN_ID_BYTES)
    secret = secrets.token_urlsafe(SECRET_BYTES)
    raw = f"{TOKEN_PREFIX}{letter}_{token_id}_{secret}"
    return Token(kind=kind, token_id=token_id, secret=secret, raw=raw)


def parse_token(raw: str) -> Token:
    """Parse and validate the shape of a bearer token."""
    if not isinstance(raw, str):
        raise TokenError("token must be a string")
    match = TOKEN_PATTERN.fullmatch(raw.strip())
    if match is None:
        raise TokenError("token is malformed")
    letter, token_id, secret = match.groups()
    return Token(
        kind=TOKEN_KINDS[letter], token_id=token_id, secret=secret, raw=raw.strip()
    )


@dataclass(frozen=True)
class PairingCode:
    """One-time pairing code; only its hash is stored by the receiving node."""

    code_id: str
    secret: str
    raw: str

    @property
    def code_hash(self) -> str:
        return hash_token(self.raw)


def new_pairing_code() -> PairingCode:
    code_id = secrets.token_hex(TOKEN_ID_BYTES)
    secret = secrets.token_urlsafe(SECRET_BYTES)
    return PairingCode(
        code_id=code_id,
        secret=secret,
        raw=f"nhpair_{code_id}_{secret}",
    )


def parse_pairing_code(raw: str) -> PairingCode:
    match = PAIRING_PATTERN.fullmatch((raw or "").strip())
    if match is None:
        raise TokenError("pairing code is malformed")
    code_id, secret = match.groups()
    return PairingCode(code_id=code_id, secret=secret, raw=raw.strip())


def hash_token(raw: str) -> str:
    """Hash a bearer token for storage; the raw value is never persisted."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def token_matches(raw: str, stored_hash: str) -> bool:
    """Constant-time comparison of a presented token against a stored hash."""
    if not stored_hash:
        return False
    return hmac.compare_digest(hash_token(raw), stored_hash)
