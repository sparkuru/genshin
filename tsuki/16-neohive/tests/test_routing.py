"""Routing, fallback rules and end-to-end MCP forwarding."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from multi_neo.auth.service import ServiceUnavailable


async def test_routes_to_ready_peer(linked_nodes) -> None:
    a, b = linked_nodes.a, linked_nodes.b
    token, _row = a.auth.create_agent_token()
    agent = a.auth.consume_agent_token(token.raw)
    connection, connection_token = await a.routing.open_connection(
        agent, requested_node_id=b.identity.node_id
    )
    assert connection["target_kind"] == "remote"
    assert connection["target_node_id"] == b.identity.node_id
    assert a.auth.remote_connection_credential(connection)
    assert connection_token.startswith("nhc_")


async def test_falls_back_to_local(runtime_factory) -> None:
    node = await runtime_factory("solo", peer_port=19010)
    token, _row = node.auth.create_agent_token()
    agent = node.auth.consume_agent_token(token.raw)
    connection, _token = await node.routing.open_connection(agent)
    assert connection["target_kind"] == "local"
    assert connection["target_node_id"] == node.identity.node_id


async def test_strict_node_does_not_fall_back(linked_nodes) -> None:
    a = linked_nodes.a
    token, _row = a.auth.create_agent_token()
    agent = a.auth.consume_agent_token(token.raw)
    with pytest.raises(ServiceUnavailable):
        await a.routing.open_connection(agent, requested_node_id="f" * 32)


async def test_labels_block_incompatible_local_fallback(runtime_factory) -> None:
    node = await runtime_factory("solo-labels", peer_port=19011)
    token, _row = node.auth.create_agent_token(labels=["profile:secret"])
    agent = node.auth.consume_agent_token(token.raw)
    with pytest.raises(ServiceUnavailable):
        await node.routing.open_connection(agent)


async def test_agent_token_labels_cannot_be_broadened(linked_nodes) -> None:
    a = linked_nodes.a
    token, _row = a.auth.create_agent_token(labels=["profile:a"])
    agent = a.auth.consume_agent_token(token.raw)
    from multi_neo.auth.service import Forbidden

    with pytest.raises(Forbidden):
        await a.routing.open_connection(agent, requested_labels=["profile:b"])


async def _install_fake_neo(linked_nodes) -> tuple[list[dict], FastAPI]:
    seen: list[dict] = []
    neo = FastAPI()

    @neo.post("/mcp")
    async def mcp(request: Request) -> JSONResponse:
        body = await request.body()
        seen.append(
            {
                "authorization": request.headers.get("authorization"),
                "host": request.headers.get("host"),
                "session": request.headers.get("mcp-session-id"),
                "body": json.loads(body or b"{}"),
            }
        )
        return JSONResponse(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "serverInfo": {"name": "fake-neo", "version": "1"},
                },
            },
            headers={"mcp-session-id": "sess-b-1"},
        )

    linked_nodes.transport.mount("127.0.0.1", 9010, neo)
    b = linked_nodes.b
    await b.http_client.aclose()
    b.http_client = httpx.AsyncClient(
        transport=linked_nodes.transport,
        timeout=httpx.Timeout(connect=5, read=None, write=30, pool=30),
    )
    return seen, neo


async def test_mcp_forwarding_keeps_auth_out_of_upstream(linked_nodes) -> None:
    seen, _neo = await _install_fake_neo(linked_nodes)
    a, b = linked_nodes.a, linked_nodes.b
    token, _row = a.auth.create_agent_token()
    agent = a.auth.consume_agent_token(token.raw)
    connection, connection_token = await a.routing.open_connection(
        agent, requested_node_id=b.identity.node_id
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=linked_nodes.a_apps["local"]),
        base_url="http://local-a",
    ) as client:
        url = f"/local/v1/connections/{connection['id']}/mcp"
        headers = {
            "Authorization": f"Bearer {connection_token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        body = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
        response = await client.post(url, headers=headers, json=body)
        assert response.status_code == 200, response.text
        assert response.json()["result"]["serverInfo"]["name"] == "fake-neo"
        assert seen[0]["authorization"] is None
        assert seen[0]["host"] == "127.0.0.1:9010"

        mismatch = await client.post(
            url, headers={**headers, "mcp-session-id": "someone-else"}, json=body
        )
        assert mismatch.status_code == 403

        matching = await client.post(
            url, headers={**headers, "mcp-session-id": "sess-b-1"}, json=body
        )
        assert matching.status_code == 200, matching.text
        assert seen[1]["session"] == "sess-b-1"


async def test_http_gateway_binds_sessions_to_agent_and_peer(linked_nodes) -> None:
    seen, _ = await _install_fake_neo(linked_nodes)
    a = linked_nodes.a
    agent, _ = a.auth.create_agent_token(once=True, fixed_node_id=linked_nodes.b.identity.node_id)
    other, _ = a.auth.create_agent_token()
    transport = httpx.ASGITransport(app=linked_nodes.a_apps["local"])
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    message = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
        assert (await client.post("/mcp", json=init)).status_code == 401
        client.headers["Authorization"] = f"Bearer {agent.raw}"
        response = await client.post("/mcp", json=init)
        session = response.headers["mcp-session-id"]
        assert session != "sess-b-1"
        assert (await client.post("/mcp", json=init)).status_code == 409
        client.headers["Mcp-Session-Id"] = session
        rejected = await client.post(
            "/mcp", json=message, headers={"Authorization": f"Bearer {other.raw}"}
        )
        assert rejected.status_code == 404
        assert (await client.post("/mcp", json=message)).status_code == 200
        assert seen[-1]["session"] == "sess-b-1"
        assert seen[-1]["authorization"] is None
        a.auth.revoke_agent_token(agent.token_id)
        assert (await client.post("/mcp", json=message)).status_code == 401
        assert len(seen) == 2


async def test_modern_gateway_discovers_once_and_reuses_target(linked_nodes) -> None:
    seen, _ = await _install_fake_neo(linked_nodes)
    token, _ = linked_nodes.a.auth.create_agent_token(once=True)
    transport = httpx.ASGITransport(app=linked_nodes.a_apps["local"])
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
        client.headers["Authorization"] = f"Bearer {token.raw}"
        for method in ("server/discover", "tools/list", "tools/call"):
            response = await client.post("/mcp", json={"method": method, "id": 1})
            assert response.status_code == 200
            assert "mcp-session-id" not in response.headers
        assert len(seen) == 3
        assert seen[1]["session"] == seen[2]["session"] == "sess-b-1"
        await client.delete("/mcp")
        assert (await client.get("/mcp")).status_code == 404


async def test_dashboard_setup_is_single_use_and_logout_invalidates_session(linked_nodes) -> None:
    transport = httpx.ASGITransport(app=linked_nodes.a_apps["admin"])
    admin = linked_nodes.a.settings.admin_token_path.read_text().strip()
    async with httpx.AsyncClient(transport=transport, base_url="https://test/api/v1/") as client:
        assert (await client.get("connections")).status_code == 401
        client.headers["Authorization"] = f"Bearer {admin}"
        code = (await client.post("setup-code")).json()["code"]
        client.headers["Authorization"] = f"Bearer {code}"
        session = (await client.post("login")).json()["token"]
        assert (await client.post("login")).status_code == 401
        client.headers["Authorization"] = f"Bearer {session}"
        assert (await client.get("connections")).json() == []
        assert (await client.post("logout")).status_code == 200
        assert (await client.get("connections")).status_code == 401


async def test_desktop_grant_is_scoped_and_revoked(linked_nodes, monkeypatch) -> None:
    transport = httpx.ASGITransport(app=linked_nodes.a_apps["admin"])
    admin = linked_nodes.a.settings.admin_token_path.read_text().strip()
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
        assert (await client.post("/api/v1/desktop")).status_code == 401
        headers = {"Authorization": f"Bearer {admin}"}
        for logout in (True, False):
            response = await client.post("/api/v1/desktop", headers=headers)
            assert response.status_code == 200
            # nginx forwards the cookie from /vnc/ to its internal subrequest.
            cookie = client.build_request("GET", "/vnc/websockify").headers["cookie"]
            grant = {"Cookie": cookie}
            assert (await client.get("/desktop-auth", headers=grant)).status_code == 200
            assert (await client.get("/api/v1/connections", headers=grant)).status_code == 401
            if logout:
                assert (await client.post("/api/v1/logout", headers=headers)).status_code == 200
            else:
                import time

                future = time.time() + 91
                monkeypatch.setattr(time, "time", lambda: future)
            assert (await client.get("/desktop-auth", headers=grant)).status_code == 403


async def test_dashboard_rejects_other_identity_on_address_change(linked_nodes) -> None:
    a, b = linked_nodes.a, linked_nodes.b
    transport = httpx.ASGITransport(app=linked_nodes.a_apps["admin"])
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
        admin = a.settings.admin_token_path.read_text().strip()
        client.headers["Authorization"] = f"Bearer {admin}"
        endpoint = f"/api/v1/nodes/{b.identity.node_id}"
        wrong = await client.patch(endpoint, json={"address": "127.0.0.1", "port": 19001})
        assert wrong.status_code == 403
        assert a.auth.get_peer(b.identity.node_id)["port"] == 19002
        linked_nodes.transport.mount("node-b", 7889, linked_nodes.b_apps["peer"])
        moved = await client.patch(endpoint, json={"address": "node-b", "port": 7889})
        assert moved.status_code == 200
        assert a.auth.get_peer(b.identity.node_id)["address"] == "node-b"


async def test_discovered_port_change_applies_to_first_report(linked_nodes) -> None:
    from multi_neo.discovery.service import DiscoveredPeer

    a, b = linked_nodes.a, linked_nodes.b
    linked_nodes.transport.mount("127.0.0.1", 19999, linked_nodes.b_apps["peer"])
    del linked_nodes.transport.apps[("127.0.0.1", 19002)]
    await a.registry.update(DiscoveredPeer(
        key="mdns:node-b",
        node_id=b.identity.node_id,
        name="node-b",
        address="127.0.0.1",
        port=19999,
    ))
    assert await a.status_reporter.report_once() == {"reported": 1, "failed": 0}
    assert a.auth.get_peer(b.identity.node_id)["port"] == 19999
