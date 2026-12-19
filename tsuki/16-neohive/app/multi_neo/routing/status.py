"""Periodic authenticated Neo status reporting between paired nodes."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any

from multi_neo import __version__
from multi_neo.auth.service import AuthService
from multi_neo.config import Settings
from multi_neo.discovery.service import DiscoveryRegistry
from multi_neo.identity import NodeIdentity
from multi_neo.neo import NeoService
from multi_neo.node.peers import PeerClient, PeerError, peer_base_url

LOGGER = logging.getLogger(__name__)


class StatusReporter:
    """Pushes this node's readiness to peers and refreshes their observed state."""

    def __init__(
        self,
        auth: AuthService,
        identity: NodeIdentity,
        settings: Settings,
        neo: NeoService,
        peer_client: PeerClient,
        registry: DiscoveryRegistry | None = None,
    ):
        self.auth = auth
        self.identity = identity
        self.settings = settings
        self.neo = neo
        self.peer_client = peer_client
        self.registry = registry

    async def payload(self) -> dict[str, Any]:
        readiness = await self.neo.readiness()
        return {
            "node_id": self.identity.node_id,
            "name": self.settings.name,
            "neo_ready": readiness.ready,
            "readiness": readiness.to_dict(),
            "labels": list(self.settings.labels),
            "novnc": {
                "scheme": "https",
                "port": self.settings.novnc_port,
            },
            "version": __version__,
            "reported_at": time.time(),
        }

    async def _verified_endpoint(self, peer: dict[str, Any]) -> tuple[str, int]:
        """Adopt a discovered address only after the pinned identity proves it."""
        address, port = peer["address"], peer["port"]
        if self.registry is None or not address:
            return address, port
        for candidate in await self.registry.snapshot():
            if candidate.node_id != peer["node_id"] or (candidate.address, candidate.port) == (address, port):
                continue
            outbound = self.auth.active_outbound_peer_token(peer["node_id"])
            certificate = self.auth.peer_certificate(peer["node_id"])
            if outbound is None or certificate is None:
                return address, port
            try:
                await self.peer_client.get_status(
                    peer_base_url(candidate.address, candidate.port),
                    token=outbound["raw"],
                    certificate_pem=certificate,
                )
            except PeerError as exc:
                LOGGER.info(
                    "not adopting discovered address %s for %s: %s",
                    candidate.address,
                    peer["name"],
                    exc,
                )
                continue
            self.auth.update_peer_address(
                peer["node_id"], candidate.address, candidate.port
            )
            LOGGER.info("peer %s moved to %s", peer["name"], candidate.address)
            return candidate.address, candidate.port
        return address, port

    async def report_once(self) -> dict[str, int]:
        payload = await self.payload()
        counts = {"reported": 0, "failed": 0}
        for peer in self.auth.list_peers():
            if not peer["can_access_peer"]:
                continue
            outbound = self.auth.active_outbound_peer_token(peer["node_id"])
            certificate = self.auth.peer_certificate(peer["node_id"])
            if outbound is None or certificate is None:
                continue
            address, port = await self._verified_endpoint(peer)
            if not address:
                counts["failed"] += 1
                continue
            try:
                report = await self.peer_client.report_status(
                    peer_base_url(address, port),
                    payload,
                    token=outbound["raw"],
                    certificate_pem=certificate,
                )
            except PeerError as exc:
                counts["failed"] += 1
                LOGGER.info("status report to %s failed: %s", peer["name"], exc)
                continue
            counts["reported"] += 1
            self.auth.record_peer_status(
                peer["node_id"], bool(report.get("neo_ready")), report
            )
        return counts

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self.report_once()
            except Exception:  # keep the node alive across one bad report
                LOGGER.exception("status reporting round failed")
            jitter = random.uniform(
                -self.settings.status_jitter_seconds,
                self.settings.status_jitter_seconds,
            )
            delay = max(1.0, self.settings.status_interval_seconds + jitter)
            try:
                await asyncio.wait_for(stop.wait(), timeout=delay)
            except TimeoutError:
                pass
