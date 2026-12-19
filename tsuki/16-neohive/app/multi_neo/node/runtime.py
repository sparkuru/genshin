"""Wiring and lifecycle for one neohive node process."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

import httpx

from multi_neo.auth.pairing import PairingService
from multi_neo.auth.service import AuthService
from multi_neo.config import Settings
from multi_neo.discovery.service import DiscoveryRegistry, MdnsDiscovery
from multi_neo.identity import NodeIdentity
from multi_neo.neo import NeoService
from multi_neo.node.novnc import NovncAuth
from multi_neo.node.peers import PeerClient, pinned_ssl_context
from multi_neo.routing.service import RoutingService
from multi_neo.routing.status import StatusReporter
from multi_neo.storage import Database

LOGGER = logging.getLogger(__name__)
CLEANUP_INTERVAL_SECONDS = 60.0


class NodeRuntime:
    """Owns every node service for one process or one test."""

    def __init__(
        self,
        settings: Settings,
        *,
        peer_transport: httpx.AsyncBaseTransport | None = None,
        nginx_config: Path | None = None,
    ):
        self.settings = settings
        self.settings.ensure_directories()
        self.identity = NodeIdentity.load_or_create(settings)
        self.database = Database(settings.database_path)
        self.auth = AuthService(self.database, settings, self.identity)
        self.neo = NeoService(settings)
        self.peer_client = PeerClient(
            settings.peer_request_timeout_seconds, transport=peer_transport
        )
        self.pairing = PairingService(
            self.auth, self.identity, settings, self.peer_client
        )
        self.registry = DiscoveryRegistry(settings.discovery_ttl_seconds)
        self.mdns = (
            MdnsDiscovery(settings, self.identity, self.registry)
            if settings.discovery_enabled
            else None
        )
        self.status_reporter = StatusReporter(
            self.auth,
            self.identity,
            settings,
            self.neo,
            self.peer_client,
            self.registry,
        )
        self.routing = RoutingService(
            self.auth, self.identity, settings, self.neo, self.peer_client
        )
        self.novnc = NovncAuth(settings, nginx_config)
        self.http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=5.0, read=None, write=30.0, pool=30.0),
            trust_env=False,
            follow_redirects=False,
        )
        self._peer_clients: dict[str, httpx.AsyncClient] = {}
        self._stop = asyncio.Event()
        self._tasks: list[asyncio.Task[Any]] = []
        self.started = False

    # -- lifecycle -------------------------------------------------------
    async def startup(self, *, start_background: bool = True) -> dict[str, Any]:
        if self.started:
            return {}
        admin_token = self.auth.ensure_admin_token()
        password = self.novnc.ensure_password()
        await self.registry.merge_manual(self.settings.manual_peers)
        if self.mdns is not None:
            try:
                await self.mdns.start()
            except Exception as exc:  # noqa: BLE001 - discovery failure must not hide the node
                LOGGER.warning("mDNS discovery could not start: %s", exc)
        if start_background:
            self._tasks.append(asyncio.create_task(self.status_reporter.run(self._stop)))
            self._tasks.append(asyncio.create_task(self._cleanup_loop()))
        self.started = True
        return {
            "admin_token_available": admin_token is not None,
            "novnc_password_available": password is not None,
        }

    async def _cleanup_loop(self) -> None:
        while not self._stop.is_set():
            try:
                result = self.auth.cleanup()
                if any(result.values()):
                    LOGGER.info("connection cleanup: %s", result)
            except Exception:
                LOGGER.exception("connection cleanup failed")
            try:
                await asyncio.wait_for(
                    self._stop.wait(), timeout=CLEANUP_INTERVAL_SECONDS
                )
            except TimeoutError:
                pass

    async def shutdown(self) -> None:
        self._stop.set()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        if self.mdns is not None:
            await self.mdns.stop()
        for client in self._peer_clients.values():
            await client.aclose()
        self._peer_clients.clear()
        await self.http_client.aclose()
        self.database.close()
        self.started = False

    # -- shared HTTP clients --------------------------------------------
    def peer_http_client(self, peer: dict[str, Any]) -> httpx.AsyncClient:
        """Pinned, long-lived client for MCP traffic to one peer."""
        key = peer["node_id"]
        cached = self._peer_clients.get(key)
        if cached is not None:
            return cached
        timeout = httpx.Timeout(connect=5.0, read=None, write=30.0, pool=30.0)
        if self.peer_client.transport is not None:
            client = httpx.AsyncClient(
                transport=self.peer_client.transport,
                timeout=timeout,
                trust_env=False,
                follow_redirects=False,
            )
        else:
            certificate = self.auth.peer_certificate(key)
            if certificate is None:
                raise RuntimeError("peer certificate is missing; pair again")
            client = httpx.AsyncClient(
                verify=pinned_ssl_context(certificate),
                timeout=timeout,
                trust_env=False,
                follow_redirects=False,
            )
        self._peer_clients[key] = client
        return client

    async def conflicts(self) -> list[dict[str, Any]]:
        return [peer.to_dict() for peer in await self.registry.conflicts(self.identity.node_id)]
