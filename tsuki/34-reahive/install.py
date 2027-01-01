#!/usr/bin/env python3
"""Install the HTTP client or build a local ReaHive node."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import json
import re
import sys
import tempfile
import time
from urllib.parse import urlsplit


FILES = (
    "installer/AGENTS.md",
    "README.md",
    "SKILL.md",
    ".gitignore",
    "install.py",
    "nodes.example.json",
    "scripts/reahive",
    "scripts/server.py",
    "scripts/node.py",
    "scripts/protocol.py",
    "scripts/cli_ui.py",
    "service.py",
    "runtime/Dockerfile",
    "runtime/entry.sh",
    "runtime/ghidra.Dockerfile",
    "runtime/sample.c",
    "tests/smoke.py",
)
UPSTREAM = "https://github.com/morluto/rea.git"
source = Path(__file__).resolve().parent


# In a distribution the installation guide is at the archive root. Keep
# it scoped to installer/ in source and installed trees for normal use.
def source_file(item):
    path = source / item
    if item == "installer/AGENTS.md" and not path.exists():
        return source / "AGENTS.md"
    return path


p = argparse.ArgumentParser(description=__doc__)
p.add_argument(
    "--prefix", type=Path, default=source, help="installation root (default: in place)"
)
p.add_argument("--pack", type=Path, help="create a wrapper-only tar.gz and exit")
p.add_argument("--codex", action="store_true")
p.add_argument("--opencode", action="store_true")
p.add_argument("--dsh-home", type=Path)
p.add_argument("--skills-dir", action="append", type=Path, default=[])
p.add_argument("--server", action="store_true", help="clone and build a local node")
p.add_argument(
    "--service",
    action="store_true",
    help="install and start systemd service (requires --server)",
)
p.add_argument("--bind", help="specific IPv4 address for --service")
p.add_argument("--port", type=int)
p.add_argument(
    "--allow", action="append", default=[], help="trusted source CIDR for --service"
)
p.add_argument(
    "--connect", metavar="NAME=URL", help="add a client node and make it the default"
)
p.add_argument("--cli", action="store_true", help="link ~/.local/bin/reahive")
a = p.parse_args()
if a.pack:
    with tarfile.open(a.pack, "x:gz") as package:
        for item in FILES:
            name = "AGENTS.md" if item == "installer/AGENTS.md" else item
            package.add(source_file(item), arcname="reahive/" + name, recursive=False)
    print(a.pack)
    raise SystemExit
root = a.prefix.expanduser().resolve()
checkout = root / "rea"
if a.service and not a.server:
    p.error("--service needs --server")
if not a.service and (a.bind or a.allow or a.port is not None):
    p.error("use --bind/--port/--allow with --service or scripts/reahive serve")
opts = []
if a.service:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(source / "scripts"))
    from server import settings

    if a.bind:
        opts.extend(["--bind", a.bind])
    if a.port is not None:
        opts.extend(["--port", str(a.port)])
    for net in a.allow:
        opts.extend(["--allow", net])
    listener, _ = settings(opts)
    if not a.connect and (a.codex or a.opencode or a.dsh_home or a.skills_dir or a.cli):
        a.connect = f"local=http://{listener.bind}:{listener.port}"
if a.connect:
    name, _, url = a.connect.partition("=")
    u = urlsplit(url)
    if (
        not re.fullmatch(r"[a-zA-Z0-9_.-]+", name)
        or u.scheme not in ("http", "https")
        or not u.hostname
        or u.username is not None
        or u.path not in ("", "/")
        or u.query
        or u.fragment
    ):
        p.error("use --connect NAME=http://HOST:PORT")
    config = Path(
        os.getenv("REAHIVE_CONFIG", "~/.config/reahive/nodes.json")
    ).expanduser()
    cfg = json.loads(config.read_text()) if config.exists() else {}
    if not 1 <= (u.port if u.port is not None else 80) <= 65535:
        p.error("invalid node port")
    cfg.setdefault("nodes", {})[name] = url.rstrip("/")
    cfg["default"] = name
    cfg.pop("ssh_config", None)
dirs = a.skills_dir
if a.codex:
    dirs.append(Path(os.getenv("CODEX_HOME", "~/.codex")) / "skills")
if a.opencode:
    dirs.append(Path(os.getenv("XDG_CONFIG_HOME", "~/.config")) / "opencode/skills")
if a.dsh_home:
    dirs.append(a.dsh_home / "skills")
links = {d.expanduser().resolve() / "reahive": root for d in dirs}
if a.cli:
    links[Path.home() / ".local/bin/reahive"] = root / "scripts/reahive"
for link, target in links.items():
    if os.path.lexists(link) and link.resolve() != target:
        p.error(f"existing skill preserved: {link} -> {link.resolve()}")

if root != source:
    if root.is_relative_to(source / "rea"):
        p.error("choose an installation outside the upstream checkout")
    if (
        root.exists()
        and any(child != checkout for child in root.iterdir())
        and not (root / "scripts/reahive").is_file()
    ):
        p.error(f"not a ReaHive installation: {root}")

if a.server:
    if os.path.lexists(checkout):
        if checkout.is_symlink() or not (checkout / ".git").is_dir():
            p.error(f"expected an independent Git clone at {checkout}, left untouched")
        origin = subprocess.check_output(
            ["git", "-C", checkout, "config", "--get", "remote.origin.url"], text=True
        ).strip()
        if origin.removesuffix(".git") not in (
            "https://github.com/morluto/rea",
            "git@github.com:morluto/rea",
        ):
            p.error(f"unexpected Git origin at {checkout}, left untouched")
    else:
        root.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--depth", "1", UPSTREAM, checkout], check=True)

if root != source:
    for item in FILES:
        dest = root / item
        if dest.is_symlink() or dest.parent.resolve() != dest.parent:
            p.error(f"refusing symlink destination: {dest}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file(item), dest)
print(f"ReaHive: {root}")
if a.server:
    subprocess.run([root / "scripts/reahive", "deploy"], check=True)
    if a.service:
        subprocess.run([sys.executable, root / "service.py", *opts], check=True)
    else:
        print(f"Start with {root}/scripts/reahive serve")
if a.connect:
    config.parent.mkdir(parents=True, exist_ok=True)
    if config.exists() and json.loads(config.read_text()) != cfg:
        shutil.copy2(config, config.with_name(config.name + f".bak.{time.time_ns()}"))
    with tempfile.NamedTemporaryFile(dir=config.parent, mode="w", delete=False) as t:
        json.dump(cfg, t, indent=2)
        t.write("\n")
    os.replace(t.name, config)
    print(f"{config}: {name} -> {url}")
for link, target in sorted(links.items()):
    link.parent.mkdir(parents=True, exist_ok=True)
    if not link.exists():
        link.symlink_to(target, target_is_directory=target.is_dir())
    print(f"{link} -> {target}")
