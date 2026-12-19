"""Header filtering for the MCP forwarding boundary."""

from __future__ import annotations

from multi_neo.transport.forward import (
    filter_request_headers,
    filter_response_headers,
)


def test_request_headers_keep_protocol_drop_credentials() -> None:
    filtered = filter_request_headers(
        {
            "Authorization": "Bearer secret",
            "Host": "example",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "Mcp-Session-Id": "session-1",
            "Mcp-Protocol-Version": "2025-11-25",
            "Last-Event-ID": "event-9",
            "X-Custom": "drop",
        }
    )
    assert "authorization" not in filtered
    assert "host" not in filtered
    assert "x-custom" not in filtered
    assert filtered["mcp-session-id"] == "session-1"
    assert filtered["mcp-protocol-version"] == "2025-11-25"
    assert filtered["last-event-id"] == "event-9"
    assert filtered["accept-encoding"] == "identity"


def test_response_headers_drop_hop_by_hop_and_length() -> None:
    filtered = filter_response_headers(
        {
            "Content-Type": "text/event-stream",
            "Mcp-Session-Id": "session-1",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Length": "123",
            "Transfer-Encoding": "chunked",
            "Set-Cookie": "drop",
        }
    )
    assert filtered == {
        "content-type": "text/event-stream",
        "mcp-session-id": "session-1",
        "cache-control": "no-cache",
    }
