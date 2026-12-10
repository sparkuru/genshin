#!/usr/bin/env python3
"""Apply selected ELYTerminal settings without discarding other settings."""

from __future__ import annotations

import argparse
import copy
import fcntl
import json
import os
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SOURCE_PATH = Path(__file__).resolve().with_name("sync.config.json")


class CLIStyle:
    """Color terminal output when it is connected to a terminal."""

    COLORS = {"title": "36", "option": "32", "error": "31", "success": "32"}

    @classmethod
    def color(cls, text: str, role: str, stream: Any = sys.stdout) -> str:
        if not stream.isatty() or os.environ.get("NO_COLOR"):
            return text
        return f"\033[{cls.COLORS[role]}m{text}\033[0m"


class ColoredArgumentParser(argparse.ArgumentParser):
    """Style help headings and option names on interactive terminals."""

    def format_help(self) -> str:
        help_text = super().format_help()
        for heading in ("usage:", "options:", "Examples:"):
            help_text = help_text.replace(heading, CLIStyle.color(heading, "title"))
        for option in ("--force", "--path", "--help"):
            help_text = help_text.replace(option, CLIStyle.color(option, "option"))
        return help_text


@dataclass(frozen=True)
class Snapshot:
    """File content and metadata observed while holding the sync lock."""

    content: bytes
    mode: int
    identity: tuple[int, int, int, int]


def identity(info: os.stat_result) -> tuple[int, int, int, int]:
    """Identify a file and its observed modification state."""
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate JSON object keys, as ELYTerminal does."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    """Reject non-standard JSON numeric constants."""
    raise ValueError(f"invalid JSON constant: {value}")


def parse_object(content: bytes, path: Path) -> dict[str, Any]:
    """Read a JSON object without accepting duplicate or invalid values."""
    try:
        value = json.loads(
            content.decode("utf-8"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
        if not isinstance(value, dict):
            raise ValueError("the top-level value must be an object")
        json.dumps(value, allow_nan=False)
    except (UnicodeError, ValueError) as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    return value


def merge_settings(current: dict[str, Any], managed: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge objects and replace explicitly managed values."""
    result = copy.deepcopy(current)
    for key, value in managed.items():
        if isinstance(value, dict):
            previous = result.get(key, {})
            if not isinstance(previous, dict):
                raise ValueError(f"cannot merge object into non-object setting: {key}")
            result[key] = merge_settings(previous, value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def canonical_json(value: dict[str, Any]) -> str:
    """Compare JSON values without depending on whitespace or key order."""
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)


def target_path(explicit_path: str | None) -> Path:
    """Select an explicit, environment, or platform settings path."""
    selected = explicit_path or os.environ.get("ELYTERMINAL_CONFIG_PATH")
    if selected:
        return Path(os.path.abspath(os.path.expanduser(selected)))

    home = Path.home()
    if sys.platform == "darwin":
        config_dir = home / "Library" / "Application Support"
    elif sys.platform.startswith("linux"):
        xdg_config = os.environ.get("XDG_CONFIG_HOME", "")
        config_dir = Path(xdg_config) if os.path.isabs(xdg_config) else home / ".config"
    else:
        raise ValueError(
            "automatic config location is supported only on Linux and macOS; use --path"
        )
    return config_dir / "ELYTerminal" / "settings.json"


def read_snapshot(path: Path) -> Snapshot | None:
    """Read a regular file without following a symbolic-link target."""
    try:
        before = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f"configuration is not a regular file: {path}")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as file:
        opened = os.fstat(file.fileno())
        if identity(before) != identity(opened):
            raise ValueError(f"configuration changed while being read: {path}")
        content = file.read()
        if identity(opened) != identity(os.fstat(file.fileno())):
            raise ValueError(f"configuration changed while being read: {path}")
    return Snapshot(content, stat.S_IMODE(opened.st_mode), identity(opened))


def create_backup(snapshot: Snapshot) -> Path:
    """Save the original in a private temporary directory."""
    backup_dir = Path(tempfile.mkdtemp(prefix="elyterminal-config-backup-"))
    backup_path = backup_dir / "settings.json"
    descriptor = os.open(backup_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as backup:
        backup.write(snapshot.content)
        backup.flush()
        os.fsync(backup.fileno())
    return backup_path


def replace_config(path: Path, content: bytes, original: Snapshot | None) -> None:
    """Write beside the target, then replace it if it has not changed."""
    descriptor, temporary = tempfile.mkstemp(prefix=".settings-sync-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as output:
            os.fchmod(output.fileno(), original.mode if original else 0o600)
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        if read_snapshot(path) != original:
            raise ValueError(f"configuration changed during sync: {path}")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def sync(path: Path, managed: dict[str, Any], force: bool) -> None:
    """Merge settings under a directory lock and preserve an existing file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    directory = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        original = read_snapshot(path)
        current = parse_object(original.content, path) if original else {}
        updated = merge_settings(current, managed)
        if original and canonical_json(updated) == canonical_json(current):
            print(
                CLIStyle.color(
                    f"Configuration is already up to date: {path}", "success"
                )
            )
            return
        if original and not force:
            raise ValueError(
                f"configuration would change: {path}; pass --force to update it"
            )

        content = (
            json.dumps(updated, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        ).encode("utf-8")
        if original:
            backup = create_backup(original)
            print(f"Backup: {backup}")
        replace_config(path, content, original)
        print(CLIStyle.color(f"Configuration synced: {path}", "success"))
    finally:
        os.close(directory)


def main() -> int:
    """Parse options and synchronize the selected settings."""
    parser = ColoredArgumentParser(
        prog="sync.sh",
        description="Sync selected ELYTerminal settings from sync.config.json.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n  ./sync.sh --force\n  ./sync.sh --path /path/to/data/settings.json --force",
    )
    parser.add_argument(
        "--force", action="store_true", help="update an existing configuration"
    )
    parser.add_argument(
        "--path",
        metavar="FILE",
        help="target settings.json (also supports portable data folders)",
    )
    args = parser.parse_args()

    try:
        managed = parse_object(SOURCE_PATH.read_bytes(), SOURCE_PATH)
        sync(target_path(args.path), managed, args.force)
    except (OSError, ValueError) as exc:
        print(CLIStyle.color(f"Error: {exc}", "error", sys.stderr), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
