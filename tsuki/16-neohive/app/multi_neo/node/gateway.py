"""Bind HTTP MCP exchanges to existing local resource connections."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any
from weakref import WeakValueDictionary

from fastapi import Request

from multi_neo.auth.service import BadRequest, NotFoundError
from multi_neo.node.runtime import NodeRuntime


@dataclass(frozen=True)
class Binding:
    credential: str
    expires: float


class GatewaySessions:
    """Keep opaque connection credentials in memory, scoped to the issuing agent."""

    def __init__(self, runtime: NodeRuntime):
        self.runtime = runtime
        self.bindings: dict[tuple[str, str], Binding] = {}
        self.locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
        self.next_cleanup = 0.0

    async def resolve(
        self, request: Request, raw: str | None
    ) -> tuple[dict[str, Any], tuple[str, str], bool]:
        auth = self.runtime.auth
        agent = auth.verify_agent_token(raw)
        session = request.headers.get("mcp-session-id", "")
        method = None
        if request.method == "POST":
            try:
                body = await request.json()
            except ValueError as exc:
                raise BadRequest("expected a JSON-RPC message") from exc
            if not isinstance(body, dict):
                raise BadRequest("expected a JSON-RPC object")
            method = body.get("method")
        if session and method == "initialize":
            raise BadRequest("initialize must not include a session")
        # Modern MCP uses server/discover without a transport session. A distinct
        # bearer per client keeps all subsequent requests on the selected node.
        key = (agent["token_id"], session)
        async with self.locks.setdefault(agent["token_id"], asyncio.Lock()):
            now = time.time()
            if now >= self.next_cleanup:
                self.bindings = {k: v for k, v in self.bindings.items() if v.expires > now}
                self.next_cleanup = now + 60
            if key in self.bindings and self.bindings[key].expires <= now:
                del self.bindings[key]
            existing = self.bindings.get(key)
            if existing and method != "initialize":
                return auth.verify_local_connection(existing.credential), key, False
            if session or method not in ("initialize", "server/discover"):
                raise NotFoundError("MCP session not found; start a new handshake")
            agent = auth.consume_agent_token(raw)
            row, credential = await self.runtime.routing.open_connection(agent)
            if method == "initialize":
                key = (agent["token_id"], row["id"])
            self.bindings[key] = Binding(credential, row["expires_at"])
            return row, key, True

    def close(self, key: tuple[str, str], connection_id: str) -> None:
        self.bindings.pop(key, None)
        self.runtime.auth.close_local_connection(connection_id)
