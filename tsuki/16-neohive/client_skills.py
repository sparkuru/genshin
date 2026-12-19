"""Install the bundled NeoHive skill without overwriting user customizations."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent / "skills" / "neohive"
MANIFEST = ".neohive-files.json"


def _destination(client: str) -> Path:
    home = Path.home()
    roots = {
        "codex": home / ".agents",
        "opencode": Path(os.getenv("XDG_CONFIG_HOME", home / ".config")) / "opencode",
        "claude": Path(os.getenv("CLAUDE_CONFIG_DIR", home / ".claude")),
    }
    return roots[client] / "skills" / "neohive"


def _read_tree(root: Path) -> dict[str, bytes]:
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f"unsupported skill path: {path}")
        if path.is_file():
            files[path.relative_to(root).as_posix()] = path.read_bytes()
    return files


def _hashes(files: dict[str, bytes]) -> dict[str, str]:
    return {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


def ensure_skill(client: str, *, repair: bool) -> bool:
    """Check the skill and optionally install or upgrade an unmodified copy."""
    dest = _destination(client)
    for root in sorted({dest.parent, Path.home() / ".agents/skills"}):
        legacy = root / "browseros-neo/SKILL.md"
        if legacy.is_file():
            print(
                f"! {client}: existing BrowserOS skill left enabled at {legacy}. Choose NeoHive explicitly if needed."
            )
    if not dest.is_absolute() or any(p.is_symlink() for p in (dest, *dest.parents)):
        raise ValueError(f"unsafe skill path: {dest}")
    if BUNDLE.is_symlink() or not (BUNDLE / "SKILL.md").is_file():
        raise ValueError(f"missing or unsafe NeoHive skill bundle: {BUNDLE}")
    expected = _read_tree(BUNDLE)
    if dest.exists():
        if not dest.is_dir():
            raise ValueError(f"skill path is occupied: {dest}")
        current = _read_tree(dest)
        marker = current.pop(MANIFEST, None)
        if current == expected:
            print(f"✓ {client} skill")
            return True
        old = json.loads(marker) if marker else {}
        if (
            not isinstance(old, dict)
            or "SKILL.md" not in old
            or any(old.get(name) != digest for name, digest in _hashes(current).items())
        ):
            print(f"✗ {client}: custom skill left unchanged at {dest}")
            return False
    if not repair:
        print(f"✗ {client}: missing or outdated skill. Run neohive doctor --fix")
        return False

    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent.parent) as directory:
        staged = Path(directory) / "neohive"
        for name, content in expected.items():
            path = staged / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (staged / MANIFEST).write_text(json.dumps(_hashes(expected), sort_keys=True))
        backup = None
        if dest.exists():
            backup = (
                Path(tempfile.mkdtemp(prefix="neohive-backup-", dir=dest.parent.parent))
                / "neohive"
            )
            dest.rename(backup)
            print(f"Skill backup: {backup}")
        try:
            staged.rename(dest)
        except OSError:
            if backup:
                backup.rename(dest)
            raise
    print(f"✓ {client} skill installed at {dest}")
    return True
