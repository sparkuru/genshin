"""Shared fixtures for neohive tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pytest
from starlette.applications import Starlette

from multi_neo.auth.service import AuthService
from multi_neo.config import Settings
from multi_neo.identity import NodeIdentity
from multi_neo.neo import Readiness
from multi_neo.node.apps import build_apps
from multi_neo.node.runtime import NodeRuntime
from multi_neo.storage import Database


class RoutingTransport(httpx.AsyncBaseTransport):
    """Map (host, port) to an in-process ASGI app for node-to-node tests."""

    def __init__(self) -> None:
        self.apps: dict[tuple[str, int], Starlette] = {}

    def mount(self, host: str, port: int, app: Starlette) -> None:
        self.apps[(host, port)] = app

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        key = (request.url.host, request.url.port or 80)
        try:
            app = self.apps[key]
        except KeyError as exc:
            raise httpx.ConnectError(
                f"no test app mounted for {key[0]}:{key[1]}", request=request
            ) from exc
        transport = httpx.ASGITransport(app=app)
        return await transport.handle_async_request(request)


async def _ready() -> Readiness:
    return Readiness(True, "ready")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", discovery_enabled=False)


@pytest.fixture
def identity(settings: Settings) -> NodeIdentity:
    return NodeIdentity.load_or_create(settings)


@pytest.fixture
def database(settings: Settings):
    db = Database(settings.database_path)
    yield db
    db.close()


@pytest.fixture
def auth(settings: Settings, identity: NodeIdentity, database: Database) -> AuthService:
    return AuthService(database, settings, identity)


@pytest.fixture
async def runtime_factory(tmp_path: Path):
    created: list[NodeRuntime] = []

    async def make(
        name: str = "node",
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        peer_port: int = 7889,
        **overrides: Any,
    ) -> NodeRuntime:
        settings = Settings(
            name=name,
            data_dir=tmp_path / name,
            discovery_enabled=False,
            peer_port=peer_port,
            **overrides,
        )
        runtime = NodeRuntime(settings, peer_transport=transport)
        await runtime.startup(start_background=False)
        runtime.neo.readiness = _ready  # type: ignore[method-assign]
        created.append(runtime)
        return runtime

    yield make
    for runtime in created:
        await runtime.shutdown()


@dataclass
class LinkedNodes:
    a: NodeRuntime
    b: NodeRuntime
    transport: RoutingTransport
    a_apps: dict[str, Any] = field(default_factory=dict)
    b_apps: dict[str, Any] = field(default_factory=dict)


@pytest.fixture
async def linked_nodes(tmp_path: Path, runtime_factory) -> LinkedNodes:
    transport = RoutingTransport()
    a = await runtime_factory("node-a", transport=transport, peer_port=19001)
    b = await runtime_factory("node-b", transport=transport, peer_port=19002)
    a_apps = build_apps(a)
    b_apps = build_apps(b)
    transport.mount("127.0.0.1", 19001, a_apps["peer"])
    transport.mount("127.0.0.1", 19002, b_apps["peer"])
    code = b.auth.create_pairing_code()
    await a.pairing.pair(
        "127.0.0.1", 19002, b.identity.fingerprint, code.raw
    )
    return LinkedNodes(a=a, b=b, transport=transport, a_apps=a_apps, b_apps=b_apps)
