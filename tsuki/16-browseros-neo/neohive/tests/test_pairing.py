"""Two-node pairing, identity checks and status reporting."""

from __future__ import annotations

import pytest

from multi_neo.auth.service import ConflictError
from multi_neo.node.peers import PeerRejected


async def test_pairing_establishes_both_directions(linked_nodes) -> None:
    a, b = linked_nodes.a, linked_nodes.b
    a_peer = next(
        peer for peer in a.auth.list_peers() if peer["node_id"] == b.identity.node_id
    )
    b_peer = next(
        peer for peer in b.auth.list_peers() if peer["node_id"] == a.identity.node_id
    )
    assert a_peer["pair_state"] == "paired"
    assert b_peer["pair_state"] == "paired"
    assert a_peer["can_access_peer"] and a_peer["peer_can_access_us"]
    assert b_peer["can_access_peer"] and b_peer["peer_can_access_us"]


async def test_pairing_code_cannot_be_reused(linked_nodes, runtime_factory) -> None:
    b = linked_nodes.b
    code = b.auth.create_pairing_code()
    c = await runtime_factory(
        "node-c", transport=linked_nodes.transport, peer_port=19003
    )
    await c.pairing.pair("127.0.0.1", 19002, b.identity.fingerprint, code.raw)
    with pytest.raises(PeerRejected):
        await c.pairing.pair("127.0.0.1", 19002, b.identity.fingerprint, code.raw)


async def test_pairing_rejects_wrong_fingerprint(
    linked_nodes, runtime_factory
) -> None:
    b = linked_nodes.b
    code = b.auth.create_pairing_code()
    c = await runtime_factory(
        "node-c", transport=linked_nodes.transport, peer_port=19003
    )
    with pytest.raises(PeerRejected):
        await c.pairing.pair("127.0.0.1", 19002, "00" * 32, code.raw)


async def test_peer_cannot_pair_with_itself(linked_nodes) -> None:
    a = linked_nodes.a
    with pytest.raises(ConflictError):
        a.auth.upsert_peer(
            a.identity.node_id,
            name="copy",
            fingerprint=a.identity.fingerprint,
            address="127.0.0.1",
            port=19001,
            source="manual",
        )


async def test_status_report_updates_both_sides(linked_nodes) -> None:
    a, b = linked_nodes.a, linked_nodes.b
    counts = await a.status_reporter.report_once()
    assert counts["reported"] == 1
    b_peer = b.auth.get_peer(a.identity.node_id)
    assert b_peer is not None and b_peer["last_status_at"] is not None
    a_peer = next(
        peer for peer in a.auth.list_peers() if peer["node_id"] == b.identity.node_id
    )
    assert a_peer["status_fresh"]


async def test_peer_status_requires_matching_node_id(linked_nodes) -> None:
    a, b = linked_nodes.a, linked_nodes.b
    outbound = a.auth.active_outbound_peer_token(b.identity.node_id)
    certificate = a.auth.peer_certificate(b.identity.node_id)
    from multi_neo.node.peers import PeerRejected, peer_base_url

    with pytest.raises(PeerRejected):
        await a.peer_client.report_status(
            peer_base_url("127.0.0.1", 19002),
            {"node_id": "not-the-peer", "neo_ready": True},
            token=outbound["raw"],
            certificate_pem=certificate,
        )
