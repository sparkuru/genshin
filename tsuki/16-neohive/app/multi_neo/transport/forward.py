"""Streaming HTTP forwarding used by both node entry points."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Mapping

import httpx
from fastapi import Request
from fastapi.responses import StreamingResponse

HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}

# MCP needs these to describe the message and its session. Credentials are
# always stripped: node auth terminates here and never reaches Neo.
REQUEST_HEADERS = {
    "accept",
    "content-type",
    "last-event-id",
    "mcp-method",
    "mcp-name",
    "mcp-protocol-version",
    "mcp-session-id",
}
RESPONSE_HEADERS = {
    "cache-control",
    "content-type",
    "last-event-id",
    "mcp-protocol-version",
    "mcp-session-id",
    "retry-after",
}


def filter_request_headers(headers: Mapping[str, str]) -> dict[str, str]:
    result = {
        key.lower(): value
        for key, value in headers.items()
        if key.lower() in REQUEST_HEADERS
    }
    result["accept-encoding"] = "identity"
    return result


def filter_response_headers(headers: Mapping[str, str]) -> dict[str, str]:
    return {
        key.lower(): value
        for key, value in headers.items()
        if key.lower() in RESPONSE_HEADERS and key.lower() not in HOP_BY_HOP
    }


async def forward_stream(
    request: Request,
    client: httpx.AsyncClient,
    upstream_url: str,
    *,
    body: bytes | None = None,
    upstream_headers: Mapping[str, str] | None = None,
    check_session: Callable[[str | None], None] | None = None,
    record_session: Callable[[str], None] | None = None,
) -> StreamingResponse:
    """Forward one MCP HTTP exchange while streaming the response back."""
    if body is None:
        body = await request.body()
    headers = filter_request_headers(request.headers)
    if upstream_headers:
        headers.update({key.lower(): value for key, value in upstream_headers.items()})
    session_id = request.headers.get("mcp-session-id")
    if check_session is not None:
        check_session(session_id)

    upstream_request = client.build_request(
        request.method, upstream_url, headers=headers, content=body
    )
    try:
        upstream_response = await client.send(upstream_request, stream=True)
    except httpx.HTTPError as exc:
        raise httpx.HTTPError(f"cannot reach the upstream MCP service: {exc}") from exc

    returned_session = upstream_response.headers.get("mcp-session-id")
    if returned_session and record_session is not None:
        record_session(returned_session)

    async def body_iterator() -> AsyncIterator[bytes]:
        try:
            async for chunk in upstream_response.aiter_raw():
                yield chunk
        finally:
            await upstream_response.aclose()

    return StreamingResponse(
        body_iterator(),
        status_code=upstream_response.status_code,
        headers=filter_response_headers(upstream_response.headers),
    )


async def close_client(client: httpx.AsyncClient) -> None:
    await client.aclose()


__all__ = [
    "close_client",
    "filter_request_headers",
    "filter_response_headers",
    "forward_stream",
]
