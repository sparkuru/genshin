# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=1.12,<2", "json5>=0.10"]
# ///
"""Host-side checks and local MCP registration."""

import argparse
import asyncio
import json
import os
import re
import shutil
import ssl
import subprocess
import tempfile
import tomllib
import urllib.request
from pathlib import Path

import json5
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from client_skills import ensure_skill

DEPLOY = str(Path(__file__).resolve().with_name("deploy.sh"))
CLIENTS = ("codex", "opencode", "claude")
HOME = Path.home()


def run(*args: str) -> str:
    return subprocess.run(
        args, check=True, text=True, capture_output=True, timeout=20
    ).stdout.strip()


async def browser_check(session: ClientSession) -> None:
    """Exercise the actual browser without visiting any external site."""

    async def call(name: str, **args: object) -> str:
        result = await session.call_tool(
            name, {"taskName": "NeoHive verification", **args}
        )
        if result.isError:
            raise RuntimeError(f"{name} failed during browser verification")
        return "\n".join(block.text for block in result.content if block.type == "text")

    await call("tabs", action="list")
    opened = await call("tabs", action="new", url="about:blank")
    match = re.match(r"opened page (\d+)\b", opened, re.I)
    if not match:
        raise RuntimeError(
            "Neo did not identify the new page. Check the verification tab."
        )
    page = int(match[1])
    try:
        await call("snapshot", page=page)
    finally:
        await call("tabs", action="close", page=page)
    print("✓ Browser tab opened, inspected and closed")


async def probe(*, verify_browser: bool) -> int:
    # Never redeem a user's supplied single-use token for a diagnostic.
    env = {
        k: v for k, v in os.environ.items() if not k.startswith("NEOHIVE_AGENT_TOKEN")
    }
    server = StdioServerParameters(command=DEPLOY, args=["mcp"], env=env)
    async with (
        asyncio.timeout(40),
        stdio_client(server) as streams,
        ClientSession(*streams) as session,
    ):
        await session.initialize()
        print("✓ MCP initialize (fresh connection, existing client sessions not tested)")
        page = await session.list_tools()
        count = len(page.tools)
        while page.nextCursor:
            page = await session.list_tools(cursor=page.nextCursor)
            count += len(page.tools)
        if not count:
            raise RuntimeError("empty tools/list")
        if verify_browser:
            await browser_check(session)
        return count


def gateway() -> None:
    host = os.getenv("NEOHIVE_BIND", "127.0.0.1")
    if host == "0.0.0.0":
        host = "127.0.0.1"
    port = int(os.getenv("NEOHIVE_PORT") or os.getenv("NEOHIVE_NOVNC_PORT", "7889"))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=run(DEPLOY, "gateway-certificate"))
    context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context)
    )
    with opener.open(f"https://{host}:{port}/healthz", timeout=5) as response:
        if json.load(response).get("ready") is not True:
            raise RuntimeError("browser unavailable")


def service(*, fix: bool, verify_browser: bool) -> tuple[bool, bool]:
    try:
        run("docker", "info")
        print("✓ Docker")
        cid = run("docker", "compose", "ps", "-q", "neohive")
        if not cid and fix:
            stopped = run("docker", "compose", "ps", "-aq", "neohive")
            if stopped:
                owner = run(
                    "docker",
                    "inspect",
                    "-f",
                    '{{index .Config.Labels "com.docker.compose.project.working_dir"}}',
                    stopped,
                )
                if Path(owner).resolve() != Path(DEPLOY).parent:
                    raise RuntimeError("container belongs to another installation")
                subprocess.run(
                    [
                        "docker",
                        "compose",
                        "up",
                        "-d",
                        "--no-build",
                        "--no-recreate",
                        "--wait",
                        "--wait-timeout",
                        "180",
                        "neohive",
                    ],
                    check=True,
                    timeout=200,
                )
                cid = run("docker", "compose", "ps", "-q", "neohive")
        if not cid:
            raise RuntimeError("container stopped or missing. Run neohive start")
        state = run("docker", "inspect", "-f", "{{.State.Health.Status}}", cid)
        healthy = state == "healthy"
        print("✓ NeoHive healthy" if healthy else f"✗ NeoHive: {state}")
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"✗ Docker / container: {exc}. Check docker compose ps")
        return False, False
    try:
        gateway()
        print("✓ HTTPS gateway and browser ready")
    except Exception as exc:
        print(f"✗ HTTPS / browser: {exc}")
        healthy = False
    try:
        print(
            f"✓ MCP tools/list: {asyncio.run(probe(verify_browser=verify_browser))} tools"
        )
        return healthy, True
    except Exception as exc:
        print(f"✗ MCP: {exc}. Check neohive logs")
        return False, False


def config(client: str) -> tuple[Path, tuple[str, ...]]:
    if client == "codex":
        return Path(os.getenv("CODEX_HOME", HOME / ".codex")) / "config.toml", (
            "mcp_servers",
        )
    if client == "claude":
        return Path(os.getenv("CLAUDE_CONFIG_DIR", HOME)) / ".claude.json", (
            "mcpServers",
        )
    root = Path(os.getenv("XDG_CONFIG_HOME", HOME / ".config")) / "opencode"
    files = [
        p
        for p in (root / "opencode.jsonc", root / "opencode.json", root / "config.json")
        if p.exists()
    ]
    if (
        len(files) > 1
        or os.getenv("OPENCODE_CONFIG")
        or os.getenv("OPENCODE_CONFIG_DIR")
    ):
        raise ValueError("ambiguous OpenCode config, check global config paths")
    if files and "servers" in entries(files[0], ("mcp",)):
        return files[0], ("mcp", "servers")
    version = run("opencode", "--version").removeprefix("opencode ").lstrip("v")
    keys = ("mcp", "servers") if int(version.split(".")[0]) >= 2 else ("mcp",)
    return files[0] if files else root / "opencode.json", keys


def entries(path: Path, keys: tuple[str, ...]) -> dict:
    if not path.exists():
        return {}
    parse = {".toml": tomllib.loads, ".json": json.loads, ".jsonc": json5.loads}
    data = parse[path.suffix](path.read_text())
    for key in keys:
        data = data.get(key, {})
    if not isinstance(data, dict):
        raise ValueError("invalid MCP section")
    return data


def matches(client: str, item: dict) -> bool:
    if item.get("enabled") is False or item.get("disabled") or "url" in item:
        return False
    if client == "opencode":
        return item.get("type") == "local" and item.get("command") == [DEPLOY, "mcp"]
    return item.get("command") == DEPLOY and item.get("args") == ["mcp"]


def register(client: str, path: Path) -> None:
    if path.is_symlink():
        raise ValueError("refusing to replace a symlink")
    if path.exists():
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=path.name + ".bak-", delete=False
        ) as backup:
            backup.write(path.read_bytes())
            print(f"Backup: {backup.name}")
    if client == "claude":
        data = json.loads(path.read_text()) if path.exists() else {}
        data.setdefault("mcpServers", {})["neohive"] = {
            "type": "stdio",
            "command": DEPLOY,
            "args": ["mcp"],
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", dir=path.parent, delete=False
        ) as out:
            json.dump(data, out, indent=2, ensure_ascii=False)
        os.replace(out.name, path)
    else:
        flags = ["--global"] if client == "opencode" else []
        run(client, "mcp", "add", *flags, "neohive", "--", DEPLOY, "mcp")


def check_client(client: str, install: bool, fix: bool, replace: bool) -> bool:
    path, keys = config(client)
    servers = entries(path, keys)
    for name, entry in servers.items():
        if (
            name != "neohive"
            and isinstance(entry, dict)
            and entry.get("url")
            in ("http://localhost:9010/mcp", "http://127.0.0.1:9010/mcp")
        ):
            print(f"! {client}: {name} uses raw port 9010 (left unchanged)")
    item = servers.get("neohive", {})
    if not isinstance(item, dict):
        raise ValueError(f"invalid neohive entry in {path}")
    if matches(client, item):
        print(f"✓ {client} config")
        return ensure_skill(client, repair=install or fix)
    if not install and "neohive" not in servers:
        print(f"- {client}: no neohive entry")
        return True
    command = item.get("command")
    local = (
        command
        if client == "opencode"
        else [command, "mcp"]
        if item.get("args") == ["mcp"]
        else []
    )
    stale = (
        isinstance(local, list)
        and len(local) == 2
        and local[1] == "mcp"
        and isinstance(local[0], str)
        and local[0].endswith("/deploy.sh")
        and not Path(local[0]).exists()
    )
    legacy = item.get("url") in (
        "http://localhost:9010/mcp",
        "http://127.0.0.1:9010/mcp",
    )
    managed_repair = (
        (legacy or stale)
        and item.get("enabled") is not False
        and not item.get("disabled")
    )
    if "neohive" in servers and not (replace or ((fix or install) and managed_repair)):
        issue = "raw port 9010" if legacy else "different neohive config"
        action = "doctor --fix" if managed_repair else f"install {client} --replace"
        print(f"✗ {client}: {issue}. Review {path} before running neohive {action}")
        return False
    register(client, path)
    if not matches(client, entries(path, keys).get("neohive", {})):
        raise ValueError(f"registration verification failed in {path}")
    print(f"✓ {client} registered")
    return ensure_skill(client, repair=True)


def main() -> int:
    parser = argparse.ArgumentParser(prog="neohive")
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor")
    doctor.add_argument("--fix", action="store_true")
    doctor.add_argument(
        "--browser", action="store_true", help="open, inspect and close a blank tab"
    )
    registration = commands.add_parser("install")
    registration.add_argument(
        "--replace",
        action="store_true",
        help="replace a conflicting neohive entry for one client",
    )
    target = registration.add_mutually_exclusive_group(required=True)
    target.add_argument("client", nargs="?", choices=CLIENTS)
    target.add_argument("--all", action="store_true")
    args = parser.parse_args()
    install = args.command == "install"
    replace = getattr(args, "replace", False)
    if replace and args.all:
        parser.error("--replace requires one named client")
    fix = getattr(args, "fix", False)
    healthy, connected = service(fix=fix, verify_browser=install or args.browser)
    if install and not healthy:
        print("Registration skipped. Resolve the failed checks first.")
        return 1
    selected = getattr(args, "client", None)
    clients = [selected] if selected else [c for c in CLIENTS if shutil.which(c)]
    if install and not clients:
        print(
            "No supported clients found on PATH. Run neohive install --all after installing a client."
        )
        return 0
    repair = fix and healthy and connected
    for client in clients:
        try:
            if not shutil.which(client):
                raise ValueError("client missing from PATH")
            if not check_client(client, install, repair, replace):
                healthy = False
        except (OSError, ValueError, AttributeError, subprocess.SubprocessError) as exc:
            print(f"✗ {client}: {exc}")
            healthy = False
    return int(not healthy)


if __name__ == "__main__":
    raise SystemExit(main())
