"""Administration CLI used by deploy.sh and inside the container."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import httpx

from multi_neo.auth.service import AuthService
from multi_neo.config import Settings, load_settings
from multi_neo.identity import NodeIdentity
from multi_neo.node.novnc import NovncAuth
from multi_neo.storage import Database


def _error(message: str) -> int:
    print(f"neohive: {message}", file=sys.stderr)
    return 1


def _admin_token(settings: Settings) -> str:
    try:
        token = settings.admin_token_path.read_text().strip()
    except OSError as exc:
        raise RuntimeError(
            "administrator token is not available; run deploy.sh admin-reset"
        ) from exc
    if not token:
        raise RuntimeError("administrator token file is empty")
    return token


async def _admin_request(
    settings: Settings, method: str, path: str, payload: Any = None
) -> Any:
    token = _admin_token(settings)
    async with httpx.AsyncClient(
        base_url=f"http://{settings.admin_host}:{settings.admin_port}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=60.0,
        trust_env=False,
        follow_redirects=False,
    ) as client:
        response = await client.request(method, path, json=payload)
    if response.status_code >= 400:
        message = response.text
        try:
            body = response.json()
            if isinstance(body, dict):
                message = str(body.get("message") or body.get("detail") or message)
        except ValueError:
            pass
        raise RuntimeError(f"HTTP {response.status_code}: {message}")
    return response.json()


def _run_admin(settings: Settings, method: str, path: str, payload: Any = None) -> Any:
    try:
        return asyncio.run(_admin_request(settings, method, path, payload))
    except httpx.HTTPError as exc:
        raise RuntimeError(
            f"cannot reach the node administration API: {exc}. Is the container running?"
        ) from exc


def _prompt(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    print(f"{label}{suffix}: ", end="", file=sys.stderr, flush=True)
    line = sys.stdin.readline()
    if not line:
        raise RuntimeError(f"no input for {label}")
    value = line.strip()
    return value or default


def _parse_duration(value: str) -> int:
    match = re.fullmatch(r"\s*(\d+)\s*([smhd]?)\s*", value)
    if match is None:
        raise argparse.ArgumentTypeError("duration must look like 30m, 1h or 3600")
    amount = int(match.group(1))
    unit = match.group(2) or "s"
    factor = {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]
    return amount * factor


# -- commands ------------------------------------------------------------
def command_status(settings: Settings) -> int:
    status = _run_admin(settings, "GET", "/api/v1/status")
    nodes = _run_admin(settings, "GET", "/api/v1/nodes")
    print(json.dumps({"status": status, "nodes": nodes}, indent=2, ensure_ascii=False))
    return 0


def command_admin_token(settings: Settings) -> int:
    print(_admin_token(settings))
    return 0


def command_admin_write(settings: Settings, command: str) -> int:
    settings.ensure_directories()
    identity = NodeIdentity.load_or_create(settings)
    database = Database(settings.database_path)
    try:
        auth = AuthService(database, settings, identity)
        if command == "admin-reset":
            token = auth.reset_admin_token()
        else:
            if command == "admin-init" and auth.admin_initialized():
                print("Existing administrator token preserved.")
                return 0
            if not sys.stdin.isatty():
                return _error("A terminal is required to set an administrator token.")
            print("Use a unique random administrator token (24–256 characters: A-Z a-z 0-9 ._~+/-).")
            while True:
                try:
                    raw = getpass.getpass("Administrator token: ")
                    if raw != getpass.getpass("Repeat administrator token: "):
                        print("Tokens do not match. Try again.", file=sys.stderr)
                        continue
                    if command == "admin-init":
                        auth.ensure_admin_token(raw)
                    else:
                        auth.reset_admin_token(raw)
                except ValueError as exc:
                    print(exc, file=sys.stderr)
                    continue
                except (EOFError, KeyboardInterrupt):
                    return _error("Administrator token setup cancelled.")
                print("Administrator token saved.")
                return 0
    finally:
        database.close()
    print("new administrator token (shown once, also saved for this host):")
    print(token)
    return 0


def command_novnc_password(settings: Settings, *, from_stdin: bool) -> int:
    if from_stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("new noVNC password: ")
        confirmation = getpass.getpass("repeat noVNC password: ")
        if password != confirmation:
            return _error("passwords do not match")
    if not password:
        return _error("password is empty")
    auth = NovncAuth(settings)
    try:
        auth.set_password(password)
    except ValueError as exc:
        return _error(str(exc))
    reloaded = auth.reload_nginx()
    print(
        f"noVNC password updated for user {settings.novnc_username}; "
        f"nginx reload {'ok' if reloaded else 'not needed or failed'}"
    )
    return 0


def command_pairing_code(settings: Settings) -> int:
    result = _run_admin(settings, "POST", "/api/v1/pairing-codes", {})
    print("pairing code (shown once):")
    print(result["pairing_code"])
    print(f"expires at: {result['expires_at']}")
    return 0


def command_peers(settings: Settings) -> int:
    nodes = _run_admin(settings, "GET", "/api/v1/nodes")
    paired = {p["node_id"] for p in nodes["peers"]}
    candidates = [
        {key: p[key] for key in ("key", "name", "address", "port", "source")}
        for p in nodes["discovered"]
        if p["node_id"] not in paired and p["node_id"] != nodes["self"]["node_id"]
    ]
    print(json.dumps({
        "discovery_enabled": settings.discovery_enabled,
        "paired": [{key: p.get(key) for key in (
            "name", "node_id", "address", "port", "pair_state", "status_fresh", "neo_ready"
        )} for p in nodes["peers"]],
        "unverified_candidates": candidates,
        "identity_conflicts": len(nodes["conflicts"]),
    }, indent=2))
    return 0


def command_pair(settings: Settings, candidate: str | None = None) -> int:
    if candidate:
        nodes = _run_admin(settings, "GET", "/api/v1/nodes")
        peer = next((p for p in nodes["discovered"] if p["key"] == candidate), None)
        if not peer or peer["node_id"] == nodes["self"]["node_id"]:
            raise ValueError("unknown or expired candidate. Run neohive peers")
        address, port = peer["address"], peer["port"]
        print(f"Unverified candidate {address!r} port {port}", file=sys.stderr)
    else:
        address = _prompt("peer address")
        port = _prompt("peer port", str(settings.peer_port))
    fingerprint = _prompt("peer SHA-256 fingerprint (verify on the peer)")
    pairing_code = _prompt("one-time pairing code")
    result = _run_admin(
        settings,
        "POST",
        "/api/v1/nodes/pair",
        {
            "address": address,
            "port": int(port),
            "fingerprint": fingerprint,
            "pairing_code": pairing_code,
        },
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def command_token(settings: Settings, args: argparse.Namespace) -> int:
    if args.token_command == "create":
        payload: dict[str, Any] = {
            "name": args.name,
            "ttl_seconds": args.ttl,
            "once": args.once,
            "node_id": args.node,
            "labels": args.label,
        }
        result = _run_admin(settings, "POST", "/api/v1/tokens", payload)
        print("agent token (shown once):")
        print(result.pop("token"))
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    if args.token_command == "list":
        print(
            json.dumps(
                _run_admin(settings, "GET", "/api/v1/tokens"),
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0
    if args.token_command == "revoke":
        print(
            json.dumps(
                _run_admin(settings, "DELETE", f"/api/v1/tokens/{args.token_id}"),
                indent=2,
            )
        )
        return 0
    return _error("unknown token command")


def command_client_config(args: argparse.Namespace) -> int:
    project_dir = Path(
        args.project_dir or os.environ.get("NEOHIVE_PROJECT_DIR") or Path.cwd()
    ).resolve()
    command = str(project_dir / "deploy.sh")
    if args.format == "https":
        print("[mcp_servers.neohive]")
        print(f'url = "https://127.0.0.1:{load_settings().novnc_port}/mcp"')
        print('bearer_token_env_var = "NEOHIVE_TOKEN"')
    elif args.format == "codex":
        print("[mcp_servers.neohive]")
        print(f"command = {json.dumps(command, ensure_ascii=False)}")
        print('args = ["mcp"]')
    else:
        server = {"command": command, "args": ["mcp"]}
        print(json.dumps({"mcpServers": {"neohive": server}}, indent=2))
    return 0


def command_identity(settings: Settings) -> int:
    settings.ensure_directories()
    identity = NodeIdentity.load_or_create(settings)
    print(
        json.dumps(
            {
                "node_id": identity.node_id,
                "fingerprint": identity.fingerprint,
                "display_fingerprint": identity.display_fingerprint,
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="neohive", description="neohive node and administration commands"
    )
    parser.add_argument("--config", help="path to node.toml")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("serve", help="run the node process")
    proxy = sub.add_parser("proxy", help="run the local stdio MCP proxy")
    proxy.add_argument("--issue-once", action="store_true", help="issue a local one-use token")
    sub.add_parser("status", help="show local node and pairing status")
    sub.add_parser("desktop-code", help="generate a one-time desktop code")
    sub.add_parser("setup-code", help="generate a one-time dashboard login code")
    sub.add_parser("admin-token", help="print the administrator token")
    sub.add_parser("admin-init", help="prompt only when no administrator token exists")
    sub.add_parser("admin-set", help="set an administrator token interactively")
    sub.add_parser("admin-reset", help="rotate the administrator token")
    sub.add_parser("identity", help="show this node's id and TLS fingerprint")

    novnc = sub.add_parser("novnc-password", help="set the noVNC password")
    novnc.add_argument(
        "--stdin", action="store_true", help="read the password from stdin"
    )

    sub.add_parser("pairing-code", help="create a one-time pairing code")
    sub.add_parser("peers", help="list paired and unverified discovered nodes")
    pair = sub.add_parser("pair", help="pair with a peer (interactive stdin)")
    pair.add_argument("--candidate", help="key from neohive peers")

    token = sub.add_parser("token", help="manage agent tokens")
    token_sub = token.add_subparsers(dest="token_command", required=True)
    create = token_sub.add_parser("create", help="create an agent token")
    create.add_argument("--agent", action="store_true", help="agent token (default)")
    create.add_argument("--ttl", type=_parse_duration, help="lifetime, e.g. 1h")
    create.add_argument("--once", action="store_true", help="single use")
    create.add_argument("--node", help="fix the token to one node id")
    create.add_argument("--label", action="append", default=[], help="required label")
    create.add_argument("--name", default="", help="human-readable token name")
    token_sub.add_parser("list", help="list agent tokens")
    revoke = token_sub.add_parser("revoke", help="revoke an agent token")
    revoke.add_argument("token_id")

    client = sub.add_parser("client-config", help="print an MCP client configuration")
    client.add_argument("--format", choices=["json", "codex", "https"], default="json")
    client.add_argument("--project-dir", help="absolute path of this project")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "client-config":
        return command_client_config(args)
    settings = load_settings(args.config)
    if args.command == "serve":
        from multi_neo.node.serve import serve

        asyncio.run(serve(settings))
        return 0
    if args.command == "proxy":
        from multi_neo.proxy.stdio import main as proxy_main

        if args.issue_once:
            try:
                issued = _run_admin(
                    settings, "POST", "/api/v1/tokens",
                    {"name": "deploy-mcp", "once": True, "ttl_seconds": 3600},
                )
            except (RuntimeError, OSError, ValueError) as exc:
                return _error(str(exc))
            os.environ["NEOHIVE_AGENT_TOKEN"] = issued["token"]
        return proxy_main()
    try:
        if args.command == "status":
            return command_status(settings)
        if args.command == "desktop-code":
            print(_run_admin(settings, "POST", "/desktop-code", {})["code"])
            return 0
        if args.command == "setup-code":
            print(_run_admin(settings, "POST", "/api/v1/setup-code", {})["code"])
            return 0
        if args.command == "admin-token":
            return command_admin_token(settings)
        if args.command in {"admin-init", "admin-set", "admin-reset"}:
            return command_admin_write(settings, args.command)
        if args.command == "novnc-password":
            return command_novnc_password(settings, from_stdin=args.stdin)
        if args.command == "pairing-code":
            return command_pairing_code(settings)
        if args.command == "pair":
            return command_pair(settings, args.candidate)
        if args.command == "peers":
            return command_peers(settings)
        if args.command == "token":
            return command_token(settings, args)
        if args.command == "identity":
            return command_identity(settings)
    except (RuntimeError, OSError, ValueError) as exc:
        return _error(str(exc))
    return _error(f"unknown command {args.command}")


if __name__ == "__main__":
    sys.exit(main())
