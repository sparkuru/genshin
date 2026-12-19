"""Local stdio MCP proxy: ask the node for a connection and relay to it."""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from typing import Any

import anyio
from anyio.abc import TaskGroup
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
    JSONRPCError,
    JSONRPCMessage,
    JSONRPCNotification,
    JSONRPCRequest,
    JSONRPCResponse,
)
from mcp_types import PROTOCOL_VERSION_META_KEY

from multi_neo.config import load_settings

HEARTBEAT_INTERVAL_SECONDS = 60.0
HEARTBEAT_TIMEOUT_SECONDS = 15.0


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


async def forward_downstream(
    source: MemoryObjectReceiveStream[SessionMessage | Exception],
    destination: MemoryObjectSendStream[SessionMessage],
    task_group: TaskGroup,
    state: RelayState,
) -> None:
    try:
        async for message in source:
            if isinstance(message, Exception):
                raise message
            root = _message_root(message)
            if isinstance(root, JSONRPCRequest):
                _set_http_metadata(root, message)
            await destination.send(message)
            if (
                isinstance(root, JSONRPCNotification)
                and root.method == "notifications/initialized"
            ):
                state.initialized.set()
    finally:
        task_group.cancel_scope.cancel()


async def forward_upstream(
    source: MemoryObjectReceiveStream[SessionMessage | Exception],
    destination: MemoryObjectSendStream[SessionMessage],
    task_group: TaskGroup,
    state: RelayState,
) -> None:
    try:
        async for message in source:
            if isinstance(message, Exception):
                raise message
            root = _message_root(message)
            if (
                isinstance(root, (JSONRPCResponse, JSONRPCError))
                and root.id == state.heartbeat_id
            ):
                if isinstance(root, JSONRPCError):
                    state.heartbeat_error = root
                if state.heartbeat_done is not None:
                    state.heartbeat_done.set()
                continue
            await destination.send(message)
    finally:
        task_group.cancel_scope.cancel()


async def keep_session_alive(
    destination: MemoryObjectSendStream[SessionMessage], state: RelayState
) -> None:
    await state.initialized.wait()
    while True:
        await anyio.sleep(HEARTBEAT_INTERVAL_SECONDS)
        state.heartbeat_id = f"neohive-proxy-ping-{uuid.uuid4().hex}"
        state.heartbeat_done = anyio.Event()
        state.heartbeat_error = None
        ping = JSONRPCRequest(jsonrpc="2.0", id=state.heartbeat_id, method="ping")
        await destination.send(SessionMessage(JSONRPCMessage(ping)))
        with anyio.move_on_after(HEARTBEAT_TIMEOUT_SECONDS) as timeout:
            await state.heartbeat_done.wait()
        if timeout.cancel_called:
            print("neohive proxy: MCP heartbeat timed out", file=sys.stderr)
            await state.heartbeat_done.wait()
        if state.heartbeat_error is not None:
            print(
                "neohive proxy: MCP heartbeat failed; a new connection may be required",
                file=sys.stderr,
            )
            return
        state.heartbeat_id = None
        state.heartbeat_done = None


async def run_proxy() -> None:
    import httpx2

    settings = load_settings()
    token = _agent_token()
    base_url = f"http://{settings.local_host}:{settings.local_port}"
    timeout = httpx2.Timeout(connect=5.0, read=None, write=30.0, pool=30.0)
    async with httpx2.AsyncClient(
        base_url=base_url,
        headers={"Authorization": f"Bearer {token}"},
        timeout=timeout,
        trust_env=False,
        follow_redirects=False,
    ) as client:
        response = await client.post("/local/v1/resources", json=_constraints())
        if response.status_code >= 400:
            raise RuntimeError(
                f"the node refused the connection request: HTTP {response.status_code} "
                f"{response.text}"
            )
        resource = response.json()
        connection_id = resource["connection_id"]
        connection_token = resource["connection_token"]
        mcp_path = resource["mcp_path"]
        target = resource.get("target") or {}
        print(
            "neohive proxy: connected to "
            f"{target.get('name', target.get('node_id', 'unknown Neo'))}",
            file=sys.stderr,
        )
        client.headers["Authorization"] = f"Bearer {connection_token}"
        try:
            async with (
                streamable_http_client(
                    base_url + mcp_path,
                    http_client=client,
                    terminate_on_close=False,
                ) as (upstream_read, upstream_write),
                stdio_server() as (stdin_stream, stdout_stream),
                stdout_stream,  # Release the SDK writer when stdin reaches EOF.
                anyio.create_task_group() as group,
            ):
                state = RelayState()
                group.start_soon(
                    forward_downstream,
                    stdin_stream,
                    upstream_write,
                    group,
                    state,
                )
                group.start_soon(
                    forward_upstream,
                    upstream_read,
                    stdout_stream,
                    group,
                    state,
                )
                group.start_soon(keep_session_alive, upstream_write, state)
        finally:
            try:
                await client.delete(
                    f"/local/v1/connections/{connection_id}", timeout=5.0
                )
            except Exception as exc:  # noqa: BLE001 - cleanup is best effort
                print(f"neohive proxy: connection cleanup failed: {exc}", file=sys.stderr)


def main() -> int:
    try:
        anyio.run(run_proxy)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - report the relay failure to the host
        return _fail(_describe(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
