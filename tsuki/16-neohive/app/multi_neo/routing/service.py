"""Candidate selection and fixed connection binding for local agents."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from multi_neo.auth.service import AuthService, Forbidden, ServiceUnavailable
from multi_neo.config import Settings
from multi_neo.identity import NodeIdentity
from multi_neo.neo import NeoService
from multi_neo.node.peers import PeerClient, PeerError, peer_base_url

LOGGER = logging.getLogger(__name__)


@dataclass
class Candidate:
    node_id: str
    name: str
    address: str
    port: int
    ready: bool
    labels: list[str]
    certificate_pem: str | None
    source: str


class RoutingService:
    """Picks a paired, authorized peer or falls back to the local Neo.

    A connection is resolved once; later configuration or status changes do
    not move an established connection to another node.
    """

    def __init__(
        self,
        auth: AuthService,
        identity: NodeIdentity,
        settings: Settings,
        neo: NeoService,
        peer_client: PeerClient,
    ):
        self.auth = auth
        self.identity = identity
        self.settings = settings
        self.neo = neo
        self.peer_client = peer_client

    # -- candidate construction -----------------------------------------
    def _peer_labels(self, peer: dict[str, Any]) -> list[str]:
        status = peer.get("status")
        if status is None and peer.get("status_json"):
            try:
                import json

                status = json.loads(peer["status_json"])
            except ValueError:
                status = None
        labels = status.get("labels") if isinstance(status, dict) else None
        if isinstance(labels, list):
            return [str(item) for item in labels]
        return []

    def _status_fresh(self, peer: dict[str, Any]) -> bool:
        last = peer.get("last_status_at")
        return bool(last) and (
            self.auth.now() - float(last) <= self.settings.status_expiry_seconds
        )

    async def _refresh_peer_status(self, peer: dict[str, Any]) -> dict[str, Any]:
        if self._status_fresh(peer):
            return peer
        if not self.settings.active_check:
            return peer
        outbound = self.auth.active_outbound_peer_token(peer["node_id"])
        certificate = self.auth.peer_certificate(peer["node_id"])
        if outbound is None or not certificate:
            return peer
        try:
            report = await self.peer_client.get_status(
                peer_base_url(peer["address"], peer["port"]),
                token=outbound["raw"],
                certificate_pem=certificate,
            )
        except PeerError as exc:
            LOGGER.info("active status check for %s failed: %s", peer["name"], exc)
            return peer
        ready = bool(report.get("neo_ready"))
        self.auth.record_peer_status(peer["node_id"], ready, report)
        refreshed = self.auth.get_peer(peer["node_id"])
        return refreshed or peer

    async def candidates(self) -> list[Candidate]:
        result: list[Candidate] = []
        for peer in self.auth.list_peers():
            if not peer["can_access_peer"] or not peer["address"]:
                continue
            peer = await self._refresh_peer_status(peer)
            result.append(
                Candidate(
                    node_id=peer["node_id"],
                    name=peer["name"] or peer["node_id"][:12],
                    address=peer["address"],
                    port=int(peer["port"]),
                    ready=bool(peer.get("neo_ready")) and self._status_fresh(peer),
                    labels=self._peer_labels(peer),
                    certificate_pem=self.auth.peer_certificate(peer["node_id"]),
                    source="remote",
                )
            )
        return result

    def _local_labels(self) -> list[str]:
        return list(self.settings.labels)

    async def _local_candidate(self) -> Candidate | None:
        readiness = await self.neo.readiness()
        return Candidate(
            node_id=self.identity.node_id,
            name=f"{self.settings.name} (local)",
            address="127.0.0.1",
            port=self.settings.local_port,
            ready=readiness.ready,
            labels=self._local_labels(),
            certificate_pem=None,
            source="local",
        )

    @staticmethod
    def _labels_satisfied(candidate: Candidate, required: list[str]) -> bool:
        return set(required).issubset(set(candidate.labels))

    # -- public entry ----------------------------------------------------
    async def open_connection(
        self,
        agent_token: dict[str, Any],
        *,
        requested_node_id: str | None = None,
        requested_labels: list[str] | None = None,
    ) -> tuple[dict[str, Any], str]:
        token_node = agent_token.get("fixed_node_id")
        if token_node and requested_node_id and token_node != requested_node_id:
            raise Forbidden("this agent token is fixed to a different node")
        target_node = token_node or requested_node_id
        token_labels = [str(item) for item in agent_token.get("labels") or []]
        requested = [str(item) for item in (requested_labels or [])]
        if token_labels and not set(requested).issubset(token_labels):
            raise Forbidden("requested labels exceed the agent token's restrictions")
        required_labels = sorted(set(token_labels) | set(requested))

        strict = target_node is not None
        errors: list[str] = []
        if target_node == self.identity.node_id:
            local = await self._local_candidate()
            if local is not None and local.ready and self._labels_satisfied(local, required_labels):
                return self.auth.create_local_connection(
                    agent_token,
                    target_kind="local",
                    target_node_id=self.identity.node_id,
                    target_name=local.name,
                    ttl_seconds=self.settings.connection_ttl_seconds,
                )
            raise ServiceUnavailable("the fixed local Neo node is not ready")

        remote_candidates = [
            candidate
            for candidate in await self.candidates()
            if (target_node is None or candidate.node_id == target_node)
            and self._labels_satisfied(candidate, required_labels)
        ]
        remote_candidates.sort(key=lambda item: (not item.ready, item.name))
        if self.settings.routing_prefer != "local_only":
            for candidate in remote_candidates:
                if not candidate.ready:
                    errors.append(f"{candidate.name}: not ready")
                    continue
                try:
                    connection = await self._open_remote(agent_token, candidate)
                except PeerError as exc:
                    errors.append(f"{candidate.name}: {exc.message}")
                    LOGGER.info("remote candidate %s failed: %s", candidate.name, exc)
                    continue
                return connection
            if strict and target_node not in (self.identity.node_id,):
                detail = "; ".join(errors) or "no paired node with that id is authorized"
                raise ServiceUnavailable(f"fixed node {target_node} is unavailable: {detail}")

        if self.settings.routing_prefer == "remote_only" and not strict:
            raise ServiceUnavailable(
                "no remote Neo is available: " + ("; ".join(errors) or "none paired")
            )
        local = await self._local_candidate()
        if (
            local is not None
            and local.ready
            and self._labels_satisfied(local, required_labels)
        ):
            return self.auth.create_local_connection(
                agent_token,
                target_kind="local",
                target_node_id=self.identity.node_id,
                target_name=local.name,
                ttl_seconds=self.settings.connection_ttl_seconds,
            )
        detail = "; ".join(errors) or "local Neo is not ready"
        raise ServiceUnavailable(f"no Neo resource is available: {detail}")

    async def _open_remote(
        self, agent_token: dict[str, Any], candidate: Candidate
    ) -> tuple[dict[str, Any], str]:
        outbound = self.auth.active_outbound_peer_token(candidate.node_id)
        if outbound is None:
            raise PeerError("no active peer token; pair again")
        if not candidate.certificate_pem:
            raise PeerError("peer certificate is missing; pair again")
        response = await self.peer_client.request_connection(
            peer_base_url(candidate.address, candidate.port),
            {
                "labels": [str(item) for item in agent_token.get("labels") or []],
                "ttl_seconds": self.settings.connection_ttl_seconds,
                "purpose": "mcp",
            },
            token=outbound["raw"],
            certificate_pem=candidate.certificate_pem,
        )
        token = response.get("token")
        connection_id = response.get("connection_id")
        if not isinstance(token, str) or not isinstance(connection_id, str):
            raise PeerError("peer returned an incomplete connection")
        return self.auth.create_local_connection(
            agent_token,
            target_kind="remote",
            target_node_id=candidate.node_id,
            target_name=candidate.name,
            remote_credential=token,
            remote_connection_id=connection_id,
            remote_expires_at=response.get("expires_at"),
            ttl_seconds=self.settings.connection_ttl_seconds,
        )
