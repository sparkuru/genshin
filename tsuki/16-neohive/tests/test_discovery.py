"""Discovery registry TTL, manual sources and copied-node conflict detection."""

from __future__ import annotations

from multi_neo.config import ManualPeer
from multi_neo.discovery.service import DiscoveredPeer, DiscoveryRegistry


async def test_mdns_entries_expire() -> None:
    registry = DiscoveryRegistry(ttl_seconds=10)
    await registry.update(
        DiscoveredPeer(
            key="mdns:one",
            node_id="a" * 32,
            name="one",
            address="10.0.0.1",
            port=7889,
            last_seen=0,
        )
    )
    assert await registry.snapshot(now=5)
    assert await registry.snapshot(now=100) == []


async def test_manual_entries_do_not_expire() -> None:
    registry = DiscoveryRegistry(ttl_seconds=10)
    await registry.merge_manual((ManualPeer("10.0.0.9", 7889, "manual"),))
    snapshot = await registry.snapshot(now=10_000)
    assert len(snapshot) == 1
    assert snapshot[0].source == "manual"
    assert snapshot[0].address == "10.0.0.9"


async def test_copied_node_id_is_reported_as_conflict() -> None:
    registry = DiscoveryRegistry(ttl_seconds=90)
    await registry.update(
        DiscoveredPeer(
            key="mdns:copy",
            node_id="b" * 32,
            name="copy",
            address="10.0.0.2",
            port=7889,
        )
    )
    conflicts = await registry.conflicts("b" * 32)
    assert len(conflicts) == 1
    assert conflicts[0].address == "10.0.0.2"
    assert await registry.conflicts("c" * 32) == []
