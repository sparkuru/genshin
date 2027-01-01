"""Local ReaHive views and node preferences. No network calls."""

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from protocol import FILE_OPS, SYMBOL_OPS

QUICK = [
    ("reahive node", "Show nodes and switch default"),
    ("reahive health", "Check current node"),
    ("reahive capabilities", "List analysis commands"),
    ("reahive config", "Show saved settings and overrides"),
    ("reahive doctor", "Check local configuration"),
    ("reahive -h", "Show all commands"),
]
USAGE = {
    "node": ("[NAME]", "Show nodes or save the default for future calls"),
    "add": ("NAME URL", "Register a trusted endpoint without switching"),
    "remove": ("NAME", "Remove an inactive saved node"),
    "health": ("", "Check whether the current node is ready"),
    "capabilities": ("", "List operations and limits on the current node"),
    "doctor": ("", "Check local node names and URLs without connecting"),
    "config": ("", "Show the config path, saved default and active selection"),
    "guide": ("[references/FILE.md]", "Read the upstream guide"),
}
OPTIONS = [
    ("--node NAME", "Override the node for one call"),
    ("--json", "Request JSON for local views or analysis"),
    ("--out FILE", "Save a remote result to a new file"),
    ("--version", "Show remote REA version"),
    ("-h, --help", "Show help"),
]


def style(value, code=36):
    if (
        not sys.stdout.isatty()
        or "NO_COLOR" in os.environ
        or os.getenv("TERM") == "dumb"
    ):
        return str(value)
    return f"\033[{code}m{value}\033[0m"


def section(title, rows, indent=2):
    print(style(title, 1))
    width = shutil.get_terminal_size().columns
    offset = max(21, indent + max((len(k) for k, _ in rows), default=0) + 2)
    for key, value in rows:
        gap = (
            "\n" + " " * (indent + 2)
            if width < 56 or width - offset < 24
            else " " * (offset - indent - len(key))
        )
        print(" " * indent + style(key) + gap + str(value))
    print()


def help_page(cmd="", action=""):
    if not cmd:
        print(style("ReaHive"))
        print(
            "Usage: reahive [options] [command] [args]\nRun reahive for a local overview.\n"
        )
        section(
            "Nodes",
            [
                (k + " " + args if args else k, desc)
                for k, (args, desc) in USAGE.items()
                if k not in ("add", "remove", "guide")
            ]
            + [
                ("nodes", "List nodes (legacy text in pipes)"),
                ("use NAME", "Alias for node NAME"),
            ],
            4,
        )
        section(
            "Analysis",
            [
                ("inspect-artifact @FILE", "Identify a local file"),
                ("decompile @FILE SYMBOL", "Decompile a function"),
                ("guide [PATH]", "Read the upstream guide"),
            ],
            4,
        )
        section(
            "Local server",
            [
                ("serve", "Start the HTTP service"),
                ("deploy", "Build and verify the analysis image"),
            ],
            4,
        )
        section("Options", OPTIONS)
        print("Run reahive COMMAND -h for details.")
        return
    key = action or ("node" if cmd in ("nodes", "use") else cmd)
    usage, desc = USAGE[key]
    label = " ".join(filter(None, [cmd, action]))
    print(f"Usage: reahive [options] {label} {usage}".rstrip())
    print(desc + "\n")
    section(
        "Options",
        [
            opt
            for opt in OPTIONS
            if opt[0] == "-h, --help"
            or (key != "guide" and opt[0] == "--json")
            or (key in ("guide", "health", "capabilities") and opt[0] == "--out FILE")
            or (key not in ("node", "add", "remove") and opt[0] == "--node NAME")
        ],
    )
    if key in ("node", "add", "remove"):
        section(
            "Examples",
            [
                ("reahive node", "List configured nodes"),
                ("reahive node add lab http://192.168.9.13:7891", "Register lab"),
                ("reahive node lab", "Save lab as default"),
                ("reahive node local", "Return to local"),
                ("reahive node remove lab", "Remove lab"),
            ],
        )
    else:
        print(f"Example: reahive {cmd}")


def save(path, cfg):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        try:
            json.dump(cfg, tmp, indent=2)
            tmp.write("\n")
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def local_view(args, cfg, path, local, check_url):
    cmd, *rest = args.command or [""]
    saved = cfg.get("default", "local")
    entries = cfg.get("nodes", {})
    if not isinstance(entries, dict) or not isinstance(saved, str):
        raise ValueError(f"invalid node configuration in {path}")
    nodes = {"local": local, **entries}
    env = os.getenv("REAHIVE_NODE")
    source = (
        "--node"
        if args.node
        else "REAHIVE_NODE"
        if env
        else "Saved preference"
        if "default" in cfg
        else "Built-in"
    )
    previous = saved
    message = ""
    if rest:
        if cmd in ("config", "doctor"):
            raise ValueError(f"unexpected arguments. Run reahive {cmd} -h")
        if cmd not in ("node", "nodes", "use") or args.node:
            raise ValueError("use reahive node -h for node changes without --node")
        action = rest[0]
        if action == "add" and len(rest) == 3:
            _, name, url = rest
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name) or name in nodes:
                raise ValueError(
                    "expected a new node name using letters, digits, _, . or -"
                )
            check_url(url)
            cfg.setdefault("nodes", {})[name] = nodes[name] = url.rstrip("/")
            message = f"Added {name}"
        elif action == "remove" and len(rest) == 2:
            name = rest[1]
            if name not in entries or name in ("local", saved, env):
                raise ValueError(
                    "only inactive saved nodes can be removed. Check reahive node"
                )
            del entries[name], nodes[name]
            message = f"Removed {name}"
        elif len(rest) == 1 and action in nodes:
            check_url(nodes[action])
            cfg["default"] = saved = action
            source = "REAHIVE_NODE" if env else "Saved preference"
            message = f"Default node saved · {previous} → {saved}"
        else:
            raise ValueError("unknown node or invalid arguments. Run reahive node -h")
        save(path, cfg)
    node = args.node or env or saved
    url = nodes.get(node)
    issues = []
    if not url:
        issues.append(f"Unknown node {node}. Run reahive node")
    if cmd == "doctor":
        if saved not in nodes and saved != node:
            issues.append(f"Unknown saved default {saved}")
        for name, address in nodes.items():
            try:
                check_url(address)
            except (TypeError, ValueError, AttributeError) as exc:
                issues.append(f"{name}: {exc}")
    if cmd == "nodes" and not rest and not args.json and not sys.stdout.isatty():
        for name, address in nodes.items():
            print("*" if node == name else " ", name, address)
    elif args.json or not sys.stdout.isatty():
        print(
            json.dumps(
                dict(
                    node=node,
                    endpoint=url,
                    source=source,
                    default=saved,
                    config=str(path),
                    nodes=nodes,
                    issues=issues,
                    message=message,
                )
            )
        )
    else:
        if not cmd:
            print(style("ReaHive") + "\n")
        if message:
            print(style("✓ " + message, 32))
        rows = [("Node", node), ("Endpoint", url or "Unknown"), ("Source", source)]
        if source in ("--node", "REAHIVE_NODE") or cmd in ("doctor", "config"):
            rows.append(("Saved default", saved))
        if cmd in ("doctor", "config"):
            rows.append(
                (
                    "Config",
                    str(path) if path.exists() else f"{path} (built-in defaults)",
                )
            )
        section("Current node", rows)
        if cmd:
            section(
                "Nodes",
                [
                    (n, f"{addr}  Selected" if n == node else addr)
                    for n, addr in nodes.items()
                ],
            )
        if cmd == "doctor" and not issues:
            print(style("✓ Local configuration valid\n", 32))
        for issue in issues:
            print(style("✗ " + issue, 31))
        steps = [(f"reahive node {n}", "Save as default") for n in nodes if n != saved]
        if env:
            steps.insert(0, ("unset REAHIVE_NODE", "Use saved default in this shell"))
        section(
            "Next steps" if cmd else "Quick commands",
            steps + [QUICK[1], ("reahive node -h", "Manage nodes")] if cmd else QUICK,
        )
    return int(bool(issues))


def remote_view(cmd, data, node):
    info = json.loads(data)
    if cmd == "health":
        ready = info.get("ready") is True
        print(
            style(
                ("✓ Ready" if ready else "✗ Not ready") + f" · {node}",
                32 if ready else 31,
            )
        )
        section("Service", [("API", info.get("api", "Unknown"))])
        section("Next steps", [QUICK[2] if ready else QUICK[0]])
        return int(not ready)
    section(
        f"Analysis · {node}",
        [
            (
                op,
                "@FILE SYMBOL"
                if op in SYMBOL_OPS
                else "@FILE"
                if op in FILE_OPS
                else "See command help",
            )
            for op in info["commands"]
        ],
    )
    section(
        "Limits",
        [
            ("Files", info["files"]),
            ("Max bytes", info["max_bytes"]),
            ("Options", " ".join(info["options"])),
        ],
    )
    return 0
