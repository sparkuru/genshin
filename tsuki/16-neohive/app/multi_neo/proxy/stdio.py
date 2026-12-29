"""Local stdio MCP proxy: ask the node for a connection and relay to it."""

from __future__ import annotations

import os
import sys
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import anyio
import httpx2
from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream
from mcp.client.streamable_http import streamable_http_client
from mcp.server.stdio import stdio_server
from mcp.shared.inbound import (
    MCP_METHOD_HEADER,
    MCP_NAME_HEADER,
    MCP_PROTOCOL_VERSION_HEADER,
    NAME_BEARING_METHODS,
    encode_header_value,
)
from mcp.shared.message import ClientMessageMetadata, SessionMessage
from mcp.types import (
    ErrorData,
    JSONRPCError,
    JSONRPCNotification,
    JSONRPCRequest,
    JSONRPCResponse,
)
from mcp_types import PROTOCOL_VERSION_META_KEY

from multi_neo.config import load_settings

HEARTBEAT_INTERVAL_SECONDS = 60.0
HEARTBEAT_TIMEOUT_SECONDS = 15.0
DRAIN_TIMEOUT_SECONDS = 30.0


def _describe(exc: BaseException) -> str:
    if isinstance(exc, BaseExceptionGroup):
        return "; ".join(_describe(item) for item in exc.exceptions)
    return f"{type(exc).__name__}: {exc}"


def _fail(message: str) -> int:
    print(f"neohive proxy: {message}", file=sys.stderr)
    return 1


def _agent_token() -> str:
    token_file = os.environ.get("NEOHIVE_AGENT_TOKEN_FILE")
    if token_file:
        try:
            return Path(token_file).read_text().strip()
        except OSError as exc:
            raise RuntimeError(f"cannot read agent token file: {exc}") from exc
    token = os.environ.get("NEOHIVE_AGENT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "NEOHIVE_AGENT_TOKEN or NEOHIVE_AGENT_TOKEN_FILE is required"
        )
    return token


def _constraints() -> dict[str, Any]:
    payload: dict[str, Any] = {}
    node_id = os.environ.get("NEOHIVE_TARGET_NODE", "").strip()
    if node_id:
        payload["node_id"] = node_id
    labels = [
        item.strip()
        for item in os.environ.get("NEOHIVE_LABELS", "").split(",")
        if item.strip()
    ]
    if labels:
        payload["labels"] = labels
    return payload


class RelayState:
    """Track the proxy's private heartbeat so it never reaches the MCP host."""

    def __init__(self) -> None:
        self.stale = False
        self.pending: set[int | str] = set()
        self.drained = anyio.Event()
        self.initialized = anyio.Event()
        self.heartbeat_id: str | None = None
        self.heartbeat_done: anyio.Event | None = None
        self.heartbeat_error: JSONRPCError | None = None


def _message_root(message: SessionMessage) -> object:
    """Return the JSON-RPC object across mcp SDK message shapes."""
    payload = message.message
    return getattr(payload, "root", payload)


def _set_http_metadata(request: JSONRPCRequest, message: SessionMessage) -> None:
    """Restore routing headers for versioned stdio requests crossing into HTTP."""
    params = request.params or {}
    meta = params.get("_meta")
    version = meta.get(PROTOCOL_VERSION_META_KEY) if isinstance(meta, dict) else None
    if not isinstance(version, str) or not version:
        return
    headers = {MCP_PROTOCOL_VERSION_HEADER: version, MCP_METHOD_HEADER: request.method}
    key = NAME_BEARING_METHODS.get(request.method)
    if key and isinstance(name := params.get(key), str):
        headers[MCP_NAME_HEADER] = encode_header_value(name)
    message.metadata = ClientMessageMetadata(headers=headers)


async def forward_upstream(
    source: MemoryObjectReceiveStream[SessionMessage | Exception],
    destination: MemoryObjectSendStream[SessionMessage],
    state: RelayState,
) -> None:
    try:
        async for message in source:
            if isinstance(message, Exception):
                raise message
            root = _message_root(message)
            if (
                isinstance(root, (JSONRPCResponse, JSONRPCError))
                and state.heartbeat_id is not None
                and root.id == state.heartbeat_id
            ):
                if isinstance(root, JSONRPCError):
                    state.heartbeat_error = root
                if state.heartbeat_done is not None:
                    state.heartbeat_done.set()
                continue
            if isinstance(root, JSONRPCError) and root.error.message in {
                "Server returned an error response",
                "Session terminated",
            }:
                state.stale = True
            await destination.send(message)
            if isinstance(root, (JSONRPCResponse, JSONRPCError)):
                state.pending.discard(root.id)
                if state.stale and not state.pending:
                    state.drained.set()
        if state.pending:
            raise ConnectionError("upstream closed with requests pending")
    finally:
        state.stale = True


async def keep_session_alive(
    destination: MemoryObjectSendStream[SessionMessage], state: RelayState
) -> None:
    await state.initialized.wait()
    while not state.stale:
        await anyio.sleep(HEARTBEAT_INTERVAL_SECONDS)
        if state.stale:
            return
        state.heartbeat_id = f"neohive-proxy-ping-{uuid.uuid4().hex}"
        state.heartbeat_done = anyio.Event()
        state.heartbeat_error = None
        ping = JSONRPCRequest(jsonrpc="2.0", id=state.heartbeat_id, method="ping")
        with anyio.move_on_after(HEARTBEAT_TIMEOUT_SECONDS) as timeout:
            await destination.send(SessionMessage(ping))
            await state.heartbeat_done.wait()
        if timeout.cancel_called or state.heartbeat_error is not None:
            state.stale = True
            reason = "timed out" if timeout.cancel_called else "failed"
            print(
                f"neohive proxy: heartbeat {reason}, reconnect on next request",
                file=sys.stderr,
            )
            return
        state.heartbeat_id = None
        state.heartbeat_done = None


TokenIssuer = Callable[[], Awaitable[str]]


async def _log_http_failure(response: httpx2.Response) -> None:
    """Preserve the status the MCP transport otherwise maps to -32603."""
    if response.is_error:
        request = response.request
        method = request.headers.get(MCP_METHOD_HEADER, request.method)
        print(f"neohive proxy: {method} HTTP {response.status_code}", file=sys.stderr)


@asynccontextmanager
async def _connection(
    base_url: str,
    constraints: dict[str, Any],
    issue_token: TokenIssuer | None,
    state: RelayState,
) -> AsyncIterator[tuple[Any, Any, float]]:
    """Keep credentials scoped to one upstream connection."""

    async def observe_response(response: httpx2.Response) -> None:
        # The SDK may surface a server-specific JSON-RPC error instead of a 401.
        if response.status_code == 401:
            state.stale = True
        await _log_http_failure(response)

    token = await issue_token() if issue_token else _agent_token()
    async with httpx2.AsyncClient(
        base_url=base_url,
        headers={"Authorization": f"Bearer {token}"},
        timeout=httpx2.Timeout(connect=5.0, read=None, write=30.0, pool=30.0),
        trust_env=False,
        follow_redirects=False,
        event_hooks={"response": [observe_response]},
    ) as client:
        response = await client.post(
            "/local/v1/resources", json=constraints, timeout=15.0
        )
        if response.status_code >= 400:
            reason = {
                401: "expired or invalid credentials",
                403: "access denied",
                503: "target node unavailable",
            }.get(response.status_code, "resource request refused")
            raise RuntimeError(f"{reason} (HTTP {response.status_code})")
        resource = response.json()
        client.headers["Authorization"] = f"Bearer {resource['connection_token']}"
        try:
            target = resource["target"]
            if (
                constraints.setdefault("node_id", target["node_id"])
                != target["node_id"]
            ):
                raise RuntimeError("refusing unexpected target node")
            print(f"neohive proxy: connected to {target['name']}", file=sys.stderr)
            async with streamable_http_client(
                base_url + resource["mcp_path"],
                http_client=client,
                terminate_on_close=False,
            ) as (reader, writer):
                yield reader, writer, resource["expires_at"]
        finally:
            try:
                await client.delete(
                    f"/local/v1/connections/{resource['connection_id']}", timeout=5.0
                )
            except httpx2.HTTPError:
                print("neohive proxy: connection cleanup failed", file=sys.stderr)


async def _restore(reader: Any, writer: Any, handshake: list[SessionMessage]) -> None:
    """Replay only the host handshake and consume its private reply."""
    initial = _message_root(handshake[0])
    if not isinstance(initial, JSONRPCRequest) or initial.method != "initialize":
        raise RuntimeError("invalid MCP handshake")
    with anyio.fail_after(15):
        await writer.send(handshake[0])
        reply = await reader.receive()
        if isinstance(reply, Exception):
            raise reply
        root = _message_root(reply)
        if not isinstance(root, JSONRPCResponse) or root.id != initial.id:
            raise RuntimeError("upstream reinitialization failed")
        if len(handshake) == 2:
            await writer.send(handshake[1])


async def _relay(
    source: MemoryObjectReceiveStream[SessionMessage | Exception],
    output: MemoryObjectSendStream[SessionMessage],
    reader: Any,
    writer: Any,
    expiry: float,
    handshake: list[SessionMessage],
    message: SessionMessage,
    state: RelayState,
) -> SessionMessage | None:
    """Return the first unsent request when the upstream needs replacing."""
    if handshake:
        await _restore(reader, writer, handshake)
        if len(handshake) == 2:
            state.initialized.set()
    async with anyio.create_task_group() as group:
        group.start_soon(forward_upstream, reader, output, state)
        group.start_soon(keep_session_alive, writer, state)
        try:
            while True:
                root = _message_root(message)
                if isinstance(root, JSONRPCRequest):
                    _set_http_metadata(root, message)
                    state.pending.add(root.id)
                    if root.method == "initialize":
                        handshake[:] = [message]
                if (
                    isinstance(root, JSONRPCNotification)
                    and root.method == "notifications/initialized"
                ):
                    handshake[1:] = [message]
                    state.initialized.set()
                await writer.send(message)
                incoming = await source.receive()
                if isinstance(incoming, Exception):
                    raise incoming
                message = incoming
                if isinstance(_message_root(message), JSONRPCRequest) and (
                    state.stale or time.time() >= expiry - 2
                ):
                    # Hold only the unsent request. Never replay a browser action
                    # that may already have executed on the old connection.
                    state.stale = True
                    if state.pending:
                        with anyio.move_on_after(DRAIN_TIMEOUT_SECONDS):
                            await state.drained.wait()
                    break
        except anyio.EndOfStream:
            return None
        finally:
            group.cancel_scope.cancel()
    if state.pending:
        await _report_failure(output, state.pending)
        state.pending.clear()
    return message


async def _report_failure(
    output: MemoryObjectSendStream[SessionMessage], ids: set[int | str]
) -> None:
    """Resolve interrupted calls without risking duplicate browser actions."""
    for request_id in ids:
        await output.send(
            SessionMessage(
                JSONRPCError(
                    jsonrpc="2.0",
                    id=request_id,
                    error=ErrorData(
                        code=-32000,
                        message="NeoHive connection lost. Check the page before repeating any action.",
                    ),
                )
            )
        )


async def run_proxy(issue_token: TokenIssuer | None = None) -> None:
    """Keep stdio open across upstream lease changes."""
    settings = load_settings()
    base_url = f"http://{settings.local_host}:{settings.local_port}"
    constraints = _constraints()
    handshake: list[SessionMessage] = []
    async with stdio_server() as (source, output), output:
        async for message in source:
            if isinstance(message, Exception):
                raise message
            while message is not None:
                state = RelayState()
                root = _message_root(message)
                request = (
                    isinstance(root, JSONRPCRequest) and root.method != "initialize"
                )
                if not handshake and request:
                    state.pending.add(root.id)
                try:
                    async with _connection(
                        base_url, constraints, issue_token, state
                    ) as upstream:
                        message = await _relay(
                            source, output, *upstream, handshake, message, state
                        )
                except Exception as exc:
                    if len(handshake) != 2 and (handshake or not request):
                        raise
                    print(f"neohive proxy: {_describe(exc)}", file=sys.stderr)
                    root = _message_root(message)
                    if (
                        handshake
                        and not state.initialized.is_set()
                        and isinstance(root, JSONRPCRequest)
                    ):
                        state.pending.add(root.id)
                    await _report_failure(output, state.pending)
                    break
            else:
                return


def main(issue_token: TokenIssuer | None = None) -> int:
    try:
        anyio.run(run_proxy, issue_token)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        return _fail(_describe(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
