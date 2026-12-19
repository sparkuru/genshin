"""mDNS/DNS-SD discovery plus the in-memory candidate registry."""

from __future__ import annotations

import asyncio
import ipaddress
import time
from dataclasses import dataclass, field
from typing import Any

from multi_neo.config import ManualPeer, Settings
from multi_neo.identity import NodeIdentity

SERVICE_TYPE = "_neohive._tcp.local."
PROTOCOL_VERSION = 1


@dataclass
class DiscoveredPeer:
    """An unauthenticated discovery result; never an authorization."""

    key: str
    node_id: str
    name: str
    address: str
    port: int
    fingerprint: str = ""
    source: str = "mdns"
    protocol_version: int = PROTOCOL_VERSION
    last_seen: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "node_id": self.node_id,
            "name": self.name,
            "address": self.address,
            "port": self.port,
            "fingerprint": self.fingerprint,
            "source": self.source,
            "protocol_version": self.protocol_version,
            "last_seen": self.last_seen,
        }


class DiscoveryRegistry:
    """Candidates seen over mDNS or configured manually, with a TTL."""

    def __init__(self, ttl_seconds: int = 90):
        self.ttl_seconds = ttl_seconds
        self._peers: dict[str, DiscoveredPeer] = {}
        self._lock = asyncio.Lock()

    async def update(self, peer: DiscoveredPeer) -> None:
        async with self._lock:
            self._peers[peer.key] = peer

    async def remove(self, key: str) -> None:
        async with self._lock:
            self._peers.pop(key, None)

    async def merge_manual(self, manual_peers: tuple[ManualPeer, ...]) -> None:
        now = time.time()
        async with self._lock:
            for peer in manual_peers:
                key = f"manual:{peer.address}:{peer.port}"
                self._peers[key] = DiscoveredPeer(
                    key=key,
                    node_id="",
                    name=peer.name or peer.address,
                    address=peer.address,
                    port=peer.port,
                    source="manual",
                    last_seen=now,
                )

    async def snapshot(self, now: float | None = None) -> list[DiscoveredPeer]:
        current = time.time() if now is None else now
        async with self._lock:
            expired = [
                key
                for key, peer in self._peers.items()
                if peer.source != "manual"
                and current - peer.last_seen > self.ttl_seconds
            ]
            for key in expired:
                self._peers.pop(key, None)
            return sorted(
                self._peers.values(), key=lambda peer: (peer.source, peer.name, peer.address)
            )

    async def conflicts(self, own_node_id: str) -> list[DiscoveredPeer]:
        """Peers advertising our node ID mean a copied data directory."""
        return [
            peer
            for peer in await self.snapshot()
            if peer.node_id and peer.node_id == own_node_id
        ]


def _decode_properties(properties: dict[bytes, bytes]) -> dict[str, str]:
    return {
        key.decode(errors="replace"): value.decode(errors="replace")
        for key, value in properties.items()
    }


def _choose_address(addresses: list[str]) -> str:
    parsed = []
    for raw in addresses:
        try:
            parsed.append(ipaddress.ip_address(raw.split("%", 1)[0]))
        except ValueError:
            continue
    for address in parsed:
        if address.version == 4 and not address.is_loopback:
            return str(address)
    for address in parsed:
        if not address.is_loopback:
            return str(address)
    return str(parsed[0]) if parsed else ""


class MdnsDiscovery:
    """Advertise this node and browse ``_neohive._tcp`` with zeroconf."""

    def __init__(
        self,
        settings: Settings,
        identity: NodeIdentity,
        registry: DiscoveryRegistry,
    ):
        self.settings = settings
        self.identity = identity
        self.registry = registry
        self._zeroconf: Any = None
        self._browser: Any = None
        self._service_info: Any = None
        self._tasks: set[asyncio.Task[Any]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._started = False

    def _addresses(self) -> list[bytes]:
        from multi_neo.identity import local_addresses

        result = []
        for raw in local_addresses():
            try:
                address = ipaddress.ip_address(raw)
            except ValueError:
                continue
            if address.version == 4:
                result.append(address.packed)
        if not result:
            result.append(ipaddress.ip_address("127.0.0.1").packed)
        return result

    async def start(self) -> None:
        if self._started:
            return
        from zeroconf import InterfaceChoice, ServiceInfo
        from zeroconf.asyncio import AsyncServiceBrowser, AsyncZeroconf

        self._loop = asyncio.get_running_loop()
        interfaces: Any = InterfaceChoice.All
        if self.settings.discovery_interfaces:
            interfaces = list(self.settings.discovery_interfaces)
        self._zeroconf = AsyncZeroconf(interfaces=interfaces)
        service_name = f"neohive-{self.identity.short_id}.{SERVICE_TYPE}"
        self._service_info = ServiceInfo(
            SERVICE_TYPE,
            service_name,
            addresses=self._addresses(),
            port=self.settings.peer_port,
            properties={
                "node_id": self.identity.node_id,
                "name": self.settings.name,
                "fingerprint": self.identity.fingerprint,
                "proto": str(PROTOCOL_VERSION),
            },
            server=f"neohive-{self.identity.short_id}.local.",
        )
        await self._zeroconf.async_register_service(self._service_info)
        self._browser = AsyncServiceBrowser(
            self._zeroconf.zeroconf, SERVICE_TYPE, handlers=[self._on_service]
        )
        self._started = True

    def _on_service(self, zeroconf: Any, service_type: str, name: str, state_change: Any) -> None:
        if self._loop is None:
            return
        from zeroconf import ServiceStateChange

        if state_change is ServiceStateChange.Removed:
            key = f"mdns:{name}"
            task = self._loop.create_task(self.registry.remove(key))
        else:
            task = self._loop.create_task(self._refresh(zeroconf, service_type, name))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _refresh(self, zeroconf: Any, service_type: str, name: str) -> None:
        from zeroconf.asyncio import AsyncServiceInfo

        info = AsyncServiceInfo(service_type, name)
        if not await info.async_request(zeroconf, 3000):
            return
        properties = _decode_properties(info.properties or {})
        node_id = properties.get("node_id", "")
        if not node_id or node_id == self.identity.node_id:
            return
        address = _choose_address(list(info.parsed_addresses()))
        if not address:
            return
        await self.registry.update(
            DiscoveredPeer(
                key=f"mdns:{name}",
                node_id=node_id,
                name=properties.get("name", node_id[:12]),
                address=address,
                port=int(info.port or self.settings.peer_port),
                fingerprint=properties.get("fingerprint", ""),
                source="mdns",
                protocol_version=int(properties.get("proto", "0") or 0),
            )
        )

    async def stop(self) -> None:
        if not self._started:
            return
        for task in list(self._tasks):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._browser is not None:
            await self._browser.async_cancel()
            self._browser = None
        if self._zeroconf is not None:
            if self._service_info is not None:
                await self._zeroconf.async_unregister_service(self._service_info)
                self._service_info = None
            await self._zeroconf.async_close()
            self._zeroconf = None
        self._started = False
