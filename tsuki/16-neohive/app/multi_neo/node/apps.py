"""FastAPI surfaces: peer HTTPS, loopback administration and local agent API."""

from __future__ import annotations

import json
import logging
import re
import secrets
import time
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

from multi_neo import __version__
from multi_neo.auth.service import (
    AuthError,
    BadRequest,
    Forbidden,
    InvalidCredential,
    NotFoundError,
    ServiceUnavailable,
)
from multi_neo.auth.tokens import PERM_RESOURCES, PERM_STATUS, hash_token
from multi_neo.node.gateway import GatewaySessions
from multi_neo.node.peers import PeerError, peer_base_url
from multi_neo.node.runtime import NodeRuntime
from multi_neo.transport.forward import forward_stream
from multi_neo.web.status import STATUS_HTML

LOGGER = logging.getLogger(__name__)


# -- shared helpers ------------------------------------------------------
def bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, separator, value = header.partition(" ")
    if separator and scheme.lower() == "bearer" and value.strip():
        return value.strip()
    return None


async def json_object(request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except ValueError as exc:
        raise BadRequest("request body must be JSON") from exc
    if not isinstance(payload, dict):
        raise BadRequest("request body must be a JSON object")
    return payload


def permissions(token_row: dict[str, Any]) -> list[str]:
    try:
        parsed = json.loads(token_row.get("permissions") or "[]")
    except ValueError:
        return []
    return [str(item) for item in parsed] if isinstance(parsed, list) else []


def require_permission(token_row: dict[str, Any], permission: str) -> None:
    if permission not in permissions(token_row):
        raise Forbidden(f"this token lacks the {permission} permission")


def public_connection(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "connection_id": row["id"],
        "target_kind": row["target_kind"],
        "target_node_id": row["target_node_id"],
        "target_name": row["target_name"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "closed_at": row["closed_at"],
    }


def _install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AuthError)
    async def auth_error(_: Request, exc: AuthError) -> JSONResponse:
        return JSONResponse(
            {"code": exc.code, "message": exc.message},
            status_code=exc.status_code,
        )

    @app.exception_handler(PeerError)
    async def peer_error(_: Request, exc: PeerError) -> JSONResponse:
        status = exc.status_code if exc.status_code in {400, 401, 403, 404, 409, 503} else 502
        return JSONResponse(
            {"code": exc.code or "peer_error", "message": exc.message},
            status_code=status,
        )

    @app.exception_handler(httpx.HTTPError)
    async def upstream_error(_: Request, exc: httpx.HTTPError) -> JSONResponse:
        return JSONResponse(
            {"code": "upstream_error", "message": str(exc)}, status_code=502
        )


def _app(title: str) -> FastAPI:
    app = FastAPI(
        title=title,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    _install_error_handlers(app)
    return app


# -- peer HTTPS API ------------------------------------------------------
def build_peer_app(runtime: NodeRuntime) -> FastAPI:
    app = _app("neohive peer API")

    @app.get("/peer/v1/identity")
    async def identity() -> dict[str, Any]:
        return runtime.pairing.identity_payload()

    @app.post("/peer/v1/pair")
    async def pair(request: Request) -> dict[str, Any]:
        payload = await json_object(request)
        address = request.client.host if request.client else ""
        return runtime.pairing.handle_pair_request(payload, address)

    @app.post("/peer/v1/pair/confirm")
    async def pair_confirm(request: Request) -> dict[str, Any]:
        payload = await json_object(request)
        return runtime.pairing.handle_pair_confirm(payload, bearer(request))

    @app.get("/peer/v1/status")
    async def get_status(request: Request) -> dict[str, Any]:
        token_row, _peer = runtime.auth.verify_inbound_peer_token(bearer(request))
        require_permission(token_row, PERM_STATUS)
        return await runtime.status_reporter.payload()

    @app.post("/peer/v1/status")
    async def post_status(request: Request) -> dict[str, Any]:
        token_row, peer = runtime.auth.verify_inbound_peer_token(bearer(request))
        require_permission(token_row, PERM_STATUS)
        payload = await json_object(request)
        if payload.get("node_id") != peer["node_id"]:
            raise Forbidden("status report node does not match the peer token")
        runtime.auth.record_peer_status(
            peer["node_id"], bool(payload.get("neo_ready")), payload
        )
        return await runtime.status_reporter.payload()

    @app.post("/peer/v1/connections")
    async def create_connection(request: Request) -> dict[str, Any]:
        token_row, peer = runtime.auth.verify_inbound_peer_token(bearer(request))
        require_permission(token_row, PERM_RESOURCES)
        payload = await json_object(request)
        readiness = await runtime.neo.readiness()
        if not readiness.ready:
            raise ServiceUnavailable(
                f"this node's Neo is not ready: {readiness.detail or readiness.status}"
            )
        ttl = payload.get("ttl_seconds")
        ttl_seconds = int(ttl) if isinstance(ttl, (int, float, str)) and str(ttl).isdigit() else None
        row, raw = runtime.auth.issue_peer_connection(
            peer["node_id"], token_row["token_id"], ttl_seconds
        )
        return {
            "connection_id": row["id"],
            "token": raw,
            "expires_at": row["expires_at"],
            "node_id": runtime.identity.node_id,
            "name": runtime.settings.name,
            "labels": list(runtime.settings.labels),
            "mcp_path": "/peer/v1/mcp",
        }

    @app.api_route("/peer/v1/mcp", methods=["GET", "POST", "DELETE"])
    async def peer_mcp(request: Request) -> StreamingResponse:
        connection, _parent = runtime.auth.verify_peer_connection(bearer(request))
        upstream = runtime.settings.neo_mcp_url
        return await forward_stream(
            request,
            runtime.http_client,
            upstream,
            upstream_headers={"host": urlsplit(upstream).netloc},
            check_session=lambda session: runtime.auth.check_peer_session(
                connection, session
            ),
            record_session=lambda session: runtime.auth.bind_peer_upstream_session(
                connection["id"], session
            ),
        )

    return app


# -- loopback administration API ----------------------------------------
def build_admin_app(runtime: NodeRuntime) -> FastAPI:
    app = _app("neohive administration")

    codes: dict[str, tuple[float, str]] = {}
    sessions: dict[str, tuple[float, str]] = {}
    desktop_codes: dict[str, tuple[float, str]] = {}
    desktop_grants: dict[str, tuple[float, str, str]] = {}
    desktop_cookie = "__Secure-neohive-desktop"

    def admin_generation() -> str:
        row = runtime.database.query_one("SELECT token_hash FROM admin_credentials WHERE id=1")
        return str(row["token_hash"]) if row else ""

    def require_admin(request: Request) -> None:
        raw = bearer(request)
        if raw and raw.startswith("nhweb_"):
            expires, generation = sessions.get(hash_token(raw), (0, ""))
            if expires <= time.time() or generation != admin_generation():
                raise InvalidCredential("dashboard session expired")
            return
        runtime.auth.verify_admin_token(raw)

    @app.post("/api/v1/setup-code")
    async def setup_code(request: Request) -> dict[str, str]:
        runtime.auth.verify_admin_token(bearer(request))
        code = "nhsetup_" + secrets.token_urlsafe(24)
        codes.clear()
        codes[hash_token(code)] = (time.time() + 300, admin_generation())
        return {"code": code}

    @app.post("/api/v1/login")
    async def login(request: Request) -> dict[str, str]:
        expires, generation = codes.pop(hash_token(bearer(request) or ""), (0, ""))
        if expires <= time.time() or generation != admin_generation():
            raise InvalidCredential("setup code expired or invalid")
        for key, (deadline, _) in list(sessions.items()):
            if deadline <= time.time():
                del sessions[key]
        token = "nhweb_" + secrets.token_urlsafe(32)
        sessions[hash_token(token)] = (time.time() + 3600, generation)
        return {"token": token}

    @app.post("/api/v1/logout", dependencies=[Depends(require_admin)])
    async def logout(request: Request) -> dict[str, bool]:
        owner = hash_token(bearer(request) or "")
        sessions.pop(owner, None)
        for key, (_, _, issuer) in list(desktop_grants.items()):
            if issuer == owner:
                del desktop_grants[key]
        return {"ok": True}

    @app.post("/desktop-code")
    async def desktop_code(request: Request) -> dict[str, str]:
        runtime.auth.verify_admin_token(bearer(request))
        now = time.time()
        for key, (deadline, _) in list(desktop_codes.items()):
            if deadline <= now:
                del desktop_codes[key]
        code = "nhweb_desktop_" + secrets.token_urlsafe(32)
        desktop_codes[hash_token(code)] = (now + 90, admin_generation())
        return {"code": code}

    @app.post("/api/v1/desktop")
    async def open_desktop(request: Request) -> JSONResponse:
        raw = bearer(request) or ""
        owner = hash_token(raw)
        now = time.time()
        if raw.startswith("nhweb_desktop_"):
            deadline, generation = desktop_codes.pop(owner, (0, ""))
            if deadline <= now or generation != admin_generation():
                raise InvalidCredential("desktop code expired or invalid")
            expires = now + 90
        else:
            require_admin(request)
            expires, generation = sessions.get(owner, (now + 90, admin_generation()))
        for key, (deadline, _, _) in list(desktop_grants.items()):
            if deadline <= now:
                del desktop_grants[key]
        grant = secrets.token_urlsafe(32)
        desktop_grants[hash_token(grant)] = (min(expires, now + 90), generation, owner)
        response = JSONResponse({"ok": True})
        response.set_cookie(desktop_cookie, grant, max_age=90, path="/vnc/",
                            secure=True, httponly=True, samesite="strict")
        return response

    # Only nginx can reach this loopback route. Never accept desktop cookies as admin auth.
    @app.get("/desktop-auth")
    async def desktop_auth(request: Request) -> JSONResponse:
        key = hash_token(request.cookies.get(desktop_cookie, ""))
        expires, generation, _ = desktop_grants.get(key, (0, "", ""))
        valid = expires > time.time() and generation == admin_generation()
        return JSONResponse({"ok": valid}, status_code=200 if valid else 403)

    @app.get("/", response_class=HTMLResponse)
    async def index() -> str:
        return STATUS_HTML

    @app.get("/ready")
    async def ready() -> JSONResponse:
        available = (await runtime.neo.readiness()).ready
        return JSONResponse({"ready": available}, status_code=200 if available else 503)

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        readiness = await runtime.neo.readiness()
        return {
            "node": "ok",
            "version": __version__,
            "neo": readiness.to_dict(),
        }

    @app.get("/api/v1/status", dependencies=[Depends(require_admin)])
    async def status() -> dict[str, Any]:
        readiness = await runtime.neo.readiness()
        return {
            "node_id": runtime.identity.node_id,
            "name": runtime.settings.name,
            "fingerprint": runtime.identity.fingerprint,
            "display_fingerprint": runtime.identity.display_fingerprint,
            "labels": list(runtime.settings.labels),
            "neo": readiness.to_dict(),
            "peer_port": runtime.settings.peer_port,
            "novnc": {
                "https_port": runtime.settings.novnc_port,
                "username": runtime.settings.novnc_username,
            },
            "routing": runtime.settings.routing_prefer,
            "version": __version__,
        }

    @app.get("/api/v1/connections", dependencies=[Depends(require_admin)])
    async def connections() -> list[dict[str, Any]]:
        rows = runtime.database.query_all(
            "SELECT * FROM local_connections WHERE closed_at IS NULL AND expires_at > ? "
            "ORDER BY created_at DESC", (time.time(),)
        )
        return [public_connection(dict(row)) for row in rows]

    @app.get("/api/v1/nodes", dependencies=[Depends(require_admin)])
    async def nodes() -> dict[str, Any]:
        discovered = [peer.to_dict() for peer in await runtime.registry.snapshot()]
        return {
            "self": {
                "node_id": runtime.identity.node_id,
                "name": runtime.settings.name,
                "fingerprint": runtime.identity.fingerprint,
                "display_fingerprint": runtime.identity.display_fingerprint,
            },
            "peers": runtime.auth.list_peers(),
            "discovered": discovered,
            "conflicts": await runtime.conflicts(),
        }

    @app.post("/api/v1/nodes/pair", dependencies=[Depends(require_admin)])
    async def pair_node(request: Request) -> dict[str, Any]:
        payload = await json_object(request)
        address = str(payload.get("address") or "").strip()
        if not address:
            raise BadRequest("address is required")
        result = await runtime.pairing.pair(
            address,
            int(payload.get("port") or runtime.settings.peer_port),
            str(payload.get("fingerprint") or ""),
            str(payload.get("pairing_code") or ""),
            name=str(payload.get("name") or ""),
        )
        return {"complete": result.get("complete"), "peer": result.get("peer")}

    @app.patch("/api/v1/nodes/{node_id}", dependencies=[Depends(require_admin)])
    async def move_peer(node_id: str, request: Request) -> dict[str, bool]:
        peer = runtime.auth.get_peer(node_id)
        if not peer:
            raise NotFoundError("peer not found")
        payload = await json_object(request)
        address = str(payload.get("address") or "").strip()
        port = payload.get("port")
        if not re.fullmatch(r"[a-zA-Z0-9.:-]+", address):
            raise BadRequest("enter an IP address or DNS name without scheme or port")
        if type(port) is not int or not 1 <= port <= 65535:
            raise BadRequest("invalid peer port")
        identity = await runtime.peer_client.identity(
            peer_base_url(address, port), expected_fingerprint=peer["fingerprint"]
        )
        if identity.get("node_id") != node_id or identity.get("fingerprint") != peer["fingerprint"]:
            raise Forbidden("peer identity mismatch")
        runtime.auth.update_peer_address(node_id, address, port)
        return {"updated": True}

    @app.delete("/api/v1/nodes/{node_id}", dependencies=[Depends(require_admin)])
    async def forget_node(node_id: str) -> dict[str, Any]:
        if runtime.auth.get_peer(node_id) is None:
            raise NotFoundError("peer not found")
        runtime.auth.forget_peer(node_id)
        return {"forgotten": node_id}

    @app.post("/api/v1/pairing-codes", dependencies=[Depends(require_admin)])
    async def pairing_code() -> dict[str, Any]:
        code = runtime.auth.create_pairing_code()
        return {
            "pairing_code": code.raw,
            "code_id": code.code_id,
            "expires_at": time.time() + runtime.settings.pairing_ttl_seconds,
        }

    @app.get("/api/v1/tokens", dependencies=[Depends(require_admin)])
    async def list_tokens() -> list[dict[str, Any]]:
        return runtime.auth.list_agent_tokens()

    @app.post("/api/v1/tokens", dependencies=[Depends(require_admin)])
    async def create_token(request: Request) -> dict[str, Any]:
        payload = await json_object(request)
        ttl = payload.get("ttl_seconds")
        if ttl is not None:
            try:
                ttl = int(ttl)
            except (TypeError, ValueError) as exc:
                raise BadRequest("ttl_seconds must be an integer") from exc
            if ttl <= 0:
                raise BadRequest("ttl_seconds must be positive")
        labels = payload.get("labels") or []
        if not isinstance(labels, list) or not all(isinstance(item, str) for item in labels):
            raise BadRequest("labels must be a list of strings")
        token, row = runtime.auth.create_agent_token(
            name=str(payload.get("name") or ""),
            ttl_seconds=ttl,
            once=bool(payload.get("once")),
            fixed_node_id=str(payload["node_id"]) if payload.get("node_id") else None,
            labels=labels,
        )
        return {"token": token.raw, "token_id": token.token_id, **row}

    @app.delete("/api/v1/tokens/{token_id}", dependencies=[Depends(require_admin)])
    async def revoke_token(token_id: str) -> dict[str, Any]:
        if not runtime.auth.revoke_agent_token(token_id):
            raise NotFoundError("agent token not found or already revoked")
        return {"revoked": token_id}

    @app.post("/api/v1/novnc-password", dependencies=[Depends(require_admin)])
    async def novnc_password(request: Request) -> dict[str, Any]:
        payload = await json_object(request)
        password = payload.get("password")
        if not isinstance(password, str):
            raise BadRequest("password must be a string")
        try:
            runtime.novnc.set_password(password)
        except ValueError as exc:
            raise BadRequest(str(exc)) from exc
        return {
            "ok": True,
            "username": runtime.settings.novnc_username,
            "nginx_reloaded": runtime.novnc.reload_nginx(),
        }

    return app


# -- local agent API -----------------------------------------------------
def build_local_app(runtime: NodeRuntime) -> FastAPI:
    app = _app("neohive local agent API")

    @app.post("/local/v1/resources")
    async def request_resource(request: Request) -> dict[str, Any]:
        agent_token = runtime.auth.consume_agent_token(bearer(request))
        payload = await json_object(request)
        labels = payload.get("labels") or []
        if not isinstance(labels, list) or not all(isinstance(item, str) for item in labels):
            raise BadRequest("labels must be a list of strings")
        requested_node = payload.get("node_id")
        row, raw = await runtime.routing.open_connection(
            agent_token,
            requested_node_id=str(requested_node) if requested_node else None,
            requested_labels=labels,
        )
        return {
            "connection_id": row["id"],
            "connection_token": raw,
            "mcp_path": f"/local/v1/connections/{row['id']}/mcp",
            "target": {
                "kind": row["target_kind"],
                "node_id": row["target_node_id"],
                "name": row["target_name"],
            },
            "expires_at": row["expires_at"],
        }

    @app.get("/local/v1/connections/{connection_id}")
    async def get_connection(connection_id: str, request: Request) -> dict[str, Any]:
        row = runtime.auth.verify_local_connection(bearer(request))
        if row["id"] != connection_id:
            raise Forbidden("connection token does not match this connection")
        return public_connection(row)

    @app.delete("/local/v1/connections/{connection_id}")
    async def close_connection(connection_id: str, request: Request) -> dict[str, Any]:
        row = runtime.auth.verify_local_connection(bearer(request))
        if row["id"] != connection_id:
            raise Forbidden("connection token does not match this connection")
        runtime.auth.close_local_connection(connection_id)
        return {"closed": connection_id}

    @app.api_route(
        "/local/v1/connections/{connection_id}/mcp",
        methods=["GET", "POST", "DELETE"],
    )
    async def local_mcp(
        connection_id: str, request: Request
    ) -> StreamingResponse:
        connection = runtime.auth.verify_local_connection(bearer(request))
        if connection["id"] != connection_id:
            raise Forbidden("connection token does not match this connection")
        return await relay(request, connection)

    sessions = GatewaySessions(runtime)

    @app.api_route("/mcp", methods=["GET", "POST", "DELETE"])
    async def gateway_mcp(request: Request) -> StreamingResponse:
        connection, key, created = await sessions.resolve(request, bearer(request))
        # The gateway ID never reaches Neo. Its private upstream ID never
        # becomes a client credential, including on the peer route.
        headers = [(k, v) for k, v in request.scope["headers"] if k != b"mcp-session-id"]
        if upstream_id := connection.get("upstream_session_id"):
            headers.append((b"mcp-session-id", upstream_id.encode("latin1")))
        forwarded = Request({**request.scope, "headers": headers}, request.receive)

        try:
            response = await relay(forwarded, connection, await request.body())
        except BaseException:
            if created:
                sessions.close(key, connection["id"])
            raise
        if "mcp-session-id" in response.headers:
            del response.headers["mcp-session-id"]
        if request.method == "DELETE" or (created and response.status_code >= 400):
            sessions.close(key, connection["id"])
        elif created and key[1]:
            response.headers["mcp-session-id"] = key[1]
        return response

    async def relay(
        request: Request, connection: dict[str, Any], body: bytes | None = None
    ) -> StreamingResponse:
        if connection["target_kind"] == "local":
            upstream = runtime.settings.neo_mcp_url
            client = runtime.http_client
            upstream_headers = {"host": urlsplit(upstream).netloc}
        else:
            peer = runtime.auth.get_peer(connection["target_node_id"])
            credential = runtime.auth.remote_connection_credential(connection)
            if peer is None or not peer["address"]:
                raise ServiceUnavailable("the target peer is no longer known")
            if credential is None:
                raise ServiceUnavailable("the remote connection credential is missing")
            upstream = (
                peer_base_url(peer["address"], int(peer["port"])) + "/peer/v1/mcp"
            )
            client = runtime.peer_http_client(peer)
            upstream_headers = {"authorization": f"Bearer {credential}"}
        return await forward_stream(
            request,
            client,
            upstream,
            upstream_headers=upstream_headers,
            body=body,
            check_session=lambda session: runtime.auth.check_local_session(
                connection, session
            ),
            record_session=lambda session: runtime.auth.bind_local_upstream_session(
                connection["id"], session
            ),
        )

    return app


def build_apps(runtime: NodeRuntime) -> dict[str, FastAPI]:
    return {
        "peer": build_peer_app(runtime),
        "admin": build_admin_app(runtime),
        "local": build_local_app(runtime),
    }
