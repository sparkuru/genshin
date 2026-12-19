"""Persistent node identity and fingerprint handling."""

from __future__ import annotations

import asyncio
import ssl

import pytest
from cryptography import x509
from multi_neo.identity import (
    IdentityError,
    NodeIdentity,
    display_fingerprint,
    normalize_fingerprint,
)


def test_identity_is_stable_across_loads(settings) -> None:
    first = NodeIdentity.load_or_create(settings)
    second = NodeIdentity.load_or_create(settings)
    assert first.node_id == second.node_id
    assert first.fingerprint == second.fingerprint
    assert settings.cert_path.exists() and settings.key_path.exists()
    assert oct(settings.key_path.stat().st_mode & 0o777) == "0o600"


def test_fingerprint_normalization() -> None:
    value = "ab" * 32
    assert normalize_fingerprint(value) == value
    assert normalize_fingerprint(":".join(["AB"] * 32)) == value
    assert normalize_fingerprint("sha256:" + value.upper()) == value
    assert display_fingerprint(value).startswith("AB:AB:")
    with pytest.raises(IdentityError):
        normalize_fingerprint("not-a-fingerprint")


async def test_trusted_tls_leaf_with_persistent_names(settings, monkeypatch) -> None:
    monkeypatch.setenv("NEOHIVE_TLS_NAMES", "neo.example.test, 192.0.2.3,2001:db8::4")
    identity = NodeIdentity.load_or_create(settings)
    monkeypatch.setenv("NEOHIVE_TLS_NAMES", "other.example.test")
    assert NodeIdentity.load_or_create(settings).fingerprint == identity.fingerprint
    cert = x509.load_pem_x509_certificate(identity.cert_path.read_bytes())
    assert not cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(identity.cert_path, identity.key_path)
    client = ssl.create_default_context(cafile=identity.cert_path)
    async with await asyncio.start_server(
        lambda _reader, writer: writer.close(), "127.0.0.1", 0, ssl=context
    ) as server:
        port = server.sockets[0].getsockname()[1]
        for name in ("127.0.0.1", "localhost", "neo.example.test", "192.0.2.3", "2001:db8::4"):
            _, writer = await asyncio.open_connection(
                "127.0.0.1", port, ssl=client, server_hostname=name
            )
            writer.close()
            await writer.wait_closed()
        with pytest.raises(ssl.SSLCertVerificationError):
            await asyncio.open_connection(
                "127.0.0.1", port, ssl=client, server_hostname="other.example.test"
            )


def test_invalid_tls_name_does_not_write_keys(settings, monkeypatch) -> None:
    monkeypatch.setenv("NEOHIVE_TLS_NAMES", "https://neo.example.test:7889")
    with pytest.raises(IdentityError, match="NEOHIVE_TLS_NAMES"):
        NodeIdentity.load_or_create(settings)
    assert not settings.cert_path.exists() and not settings.key_path.exists()
