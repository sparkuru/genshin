"""Token format, single-use and admin credential behaviour."""

from __future__ import annotations

import pytest
from multi_neo.auth.service import (
    AuthService,
    ConflictError,
    ExpiredCredential,
    InvalidCredential,
)
from multi_neo.auth.tokens import (
    TokenError,
    hash_token,
    new_pairing_code,
    new_token,
    parse_pairing_code,
    parse_token,
)


def test_token_roundtrip_and_hash() -> None:
    token = new_token("agent")
    parsed = parse_token(token.raw)
    assert parsed.kind == "agent"
    assert parsed.token_id == token.token_id
    assert hash_token(token.raw) == token.token_hash
    assert len(token.token_hash) == 64


@pytest.mark.parametrize(
    "value",
    ["", "nope", "nha_1234_abc", "nhx_" + "0" * 16 + "_" + "a" * 43],
)
def test_malformed_tokens_rejected(value: str) -> None:
    with pytest.raises(TokenError):
        parse_token(value)


def test_pairing_code_roundtrip() -> None:
    code = new_pairing_code()
    parsed = parse_pairing_code(code.raw)
    assert parsed.code_id == code.code_id
    assert parsed.code_hash == code.code_hash


def test_admin_token_verify_and_reset(auth: AuthService) -> None:
    raw = auth.ensure_admin_token()
    assert raw
    auth.verify_admin_token(raw)
    with pytest.raises(InvalidCredential):
        auth.verify_admin_token("nhd_" + "0" * 16 + "_" + "a" * 43)
    rotated = auth.reset_admin_token()
    auth.verify_admin_token(rotated)
    with pytest.raises(InvalidCredential):
        auth.verify_admin_token(raw)


def test_one_time_agent_token_is_consumed_once(auth: AuthService) -> None:
    token, row = auth.create_agent_token(once=True)
    assert row["kind"] == "once"
    consumed = auth.consume_agent_token(token.raw)
    assert consumed["token_id"] == token.token_id
    with pytest.raises(ConflictError):
        auth.consume_agent_token(token.raw)


def test_expired_agent_token_rejected(auth: AuthService, monkeypatch) -> None:
    token, _row = auth.create_agent_token(ttl_seconds=10)
    from multi_neo.auth import service

    real_now = service.AuthService.now
    monkeypatch.setattr(
        service.AuthService, "now", staticmethod(lambda: real_now() + 3600)
    )
    with pytest.raises(ExpiredCredential):
        auth.consume_agent_token(token.raw)


def test_revoked_agent_token_rejected(auth: AuthService) -> None:
    token, _row = auth.create_agent_token()
    assert auth.revoke_agent_token(token.token_id)
    with pytest.raises(InvalidCredential):
        auth.consume_agent_token(token.raw)


def test_pairing_code_consumed_once(auth: AuthService) -> None:
    code = auth.create_pairing_code()
    auth.consume_pairing_code(code.raw, "peer-one")
    with pytest.raises(ConflictError):
        auth.consume_pairing_code(code.raw, "peer-two")


def test_pairing_code_expires(auth: AuthService, monkeypatch) -> None:
    code = auth.create_pairing_code(ttl_seconds=1)
    from multi_neo.auth import service

    real_now = service.AuthService.now
    monkeypatch.setattr(
        service.AuthService, "now", staticmethod(lambda: real_now() + 60)
    )
    with pytest.raises(ExpiredCredential):
        auth.consume_pairing_code(code.raw, "peer-one")


def test_interactive_admin_setup(auth, monkeypatch, capsys):
    from multi_neo.node import cli

    first = "test-initial_" + "A" * 24
    replacement = "test-replacement_" + "B" * 24
    answers = iter(["short", "short", first, replacement, first, first])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: next(answers))
    assert cli.command_admin_write(auth.settings, "admin-init") == 0
    auth.verify_admin_token(first)
    path = auth.settings.admin_token_path
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.read_text().strip() == first
    assert cli.command_admin_write(auth.settings, "admin-init") == 0
    auth.verify_admin_token(first)
    answers = iter([replacement, replacement])
    assert cli.command_admin_write(auth.settings, "admin-set") == 0
    auth.verify_admin_token(replacement)
    with pytest.raises(InvalidCredential):
        auth.verify_admin_token(first)
    captured = capsys.readouterr()
    assert first not in captured.out + captured.err
    assert replacement not in captured.out + captured.err


@pytest.mark.parametrize("bad", ["nhweb_", "nhsetup_", "nha_", " ", "中文", "a" * 257])
def test_invalid_admin_replacement_keeps_original(auth, bad):
    original = auth.ensure_admin_token()
    with pytest.raises(ValueError):
        auth.reset_admin_token(bad + "a" * 24)
    auth.verify_admin_token(original)
    assert auth.settings.admin_token_path.read_text().strip() == original
