"""Pinned TLS trust for peer connections."""

from __future__ import annotations

import asyncio
import ssl

import pytest

from multi_neo.identity import NodeIdentity
from multi_neo.node.peers import PeerClient, PeerUnreachable


async def _handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        await reader.readuntil(b"\r\n\r\n")
        body = b'{"ok": true}'
        writer.write(
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n"
            b"Connection: close\r\n\r\n" + body
        )
        await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()


async def test_pinned_certificate_is_trusted(settings) -> None:
    identity = NodeIdentity.load_or_create(settings)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(identity.cert_path, identity.key_path)
    server = await asyncio.start_server(_handler, "127.0.0.1", 0, ssl=context)
    port = server.sockets[0].getsockname()[1]
    url = f"https://127.0.0.1:{port}"
    try:
        client = PeerClient(timeout=5)
        response = await client.request(
            url, "GET", "/peer/v1/identity", expected_fingerprint=identity.fingerprint
        )
        assert response.json() == {"ok": True}
        response = await client.request(
            url,
            "GET",
            "/peer/v1/identity",
            certificate_pem=identity.cert_path.read_text(),
        )
        assert response.json() == {"ok": True}
        with pytest.raises(PeerUnreachable):
            await client.request(
                url,
                "GET",
                "/peer/v1/identity",
                expected_fingerprint="00" * 32,
            )
    finally:
        server.close()
        await server.wait_closed()
