"""Install a standalone Linux deployment without copying another node's state."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
LINK = HOME / ".local/bin/neohive"
REPO = "https://github.com/sparkuru/genshin.git"
SUBDIR = Path("tsuki/16-neohive")
FILES = (
    "deploy.sh",
    "bootstrap.sh",
    "bootstrap.py",
    "manage.py",
    "client_skills.py",
    "README.md",
    "Dockerfile",
    ".dockerignore",
    "compose.yaml",
    "compose.local.yaml",
    ".env.example",
    "config/node.example.toml",
    "app/pyproject.toml",
    "app/uv.lock",
    "app/README.md",
    "docker/entrypoint.sh",
    "docker/healthcheck.sh",
    "docker/nginx.conf",
)


def run(*args: str, cwd: Path, capture: bool = False) -> str:
    result = subprocess.run(
        args,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        check=True,
    )
    return (result.stdout or "").strip()


def check_host(dest: Path) -> None:
    if sys.platform != "linux" or sys.version_info < (3, 9):
        raise RuntimeError("Requires Linux and Python 3.9+")
    if (
        dest.exists()
        and any(dest.iterdir())
        and not all(
            (dest / f).is_file()
            for f in ("deploy.sh", "compose.yaml", "app/multi_neo/config.py")
        )
    ):
        raise RuntimeError(f"Not a NeoHive installation: {dest}")
    if (LINK.exists() or LINK.is_symlink()) and LINK.resolve() != dest / "deploy.sh":
        raise RuntimeError(f"Another installation owns {LINK}")
    if os.environ.get("COMPOSE_FILE"):
        raise RuntimeError(
            "Unset COMPOSE_FILE before installing. Use the deployment .env for overrides."
        )
    if not shutil.which("docker"):
        raise RuntimeError("Install Docker Engine and the Docker Compose plugin first")
    run("docker", "info", cwd=HERE, capture=True)
    run("docker", "compose", "version", cwd=HERE)


def guard_project(dest: Path, project: str, image: str) -> None:
    containers = run(
        "docker",
        "ps",
        "-aq",
        "--filter",
        "label=com.docker.compose.service=neohive",
        cwd=HERE,
        capture=True,
    )
    for cid in containers.splitlines():
        name = run(
            "docker",
            "inspect",
            "-f",
            '{{index .Config.Labels "com.docker.compose.project"}}',
            cid,
            cwd=dest,
            capture=True,
        )
        tag = run(
            "docker", "inspect", "-f", "{{.Config.Image}}", cid, cwd=dest, capture=True
        )
        if name != project and tag != image:
            continue
        owner = run(
            "docker",
            "inspect",
            "-f",
            '{{index .Config.Labels "com.docker.compose.project.working_dir"}}',
            cid,
            cwd=HERE,
            capture=True,
        )
        if not owner or Path(owner).resolve() != dest:
            raise RuntimeError(
                f"Existing NeoHive container {cid} belongs to {owner}. Update there instead."
            )


def ensure_uv(work: Path) -> None:
    if shutil.which("uv"):
        return
    binary = HOME / ".local/bin/uv"
    if binary.is_symlink() or binary.exists():
        raise RuntimeError(f"Check existing uv installation at {binary}")
    # A temporary venv avoids modifying the system interpreter or invoking sudo.
    run(sys.executable, "-m", "venv", "tools", cwd=work)
    run(
        "tools/bin/python",
        "-m",
        "pip",
        "install",
        "--only-binary=:all:",
        "--no-deps",
        "uv==0.8.17",
        cwd=work,
    )
    binary.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(work / "tools/bin/uv", binary)
    run(str(binary), "--version", cwd=work)


def checkout(work: Path) -> Path:
    run(
        "git",
        "clone",
        "--depth=1",
        "--filter=blob:none",
        "--sparse",
        "--branch",
        "main",
        REPO,
        "repo",
        cwd=work,
    )
    repo = work / "repo"
    run("git", "sparse-checkout", "set", str(SUBDIR), cwd=repo)
    return repo / SUBDIR


def stage(source: Path, release: Path) -> list[Path]:
    if (source / SUBDIR).is_dir():
        source /= SUBDIR
    elif (
        not (source / "deploy.sh").is_file()
        and (source / "neohive/deploy.sh").is_file()
    ):
        source /= "neohive"
    paths = [Path(name) for name in FILES]
    for directory, pattern in (("app/multi_neo", "*.py"), ("skills/neohive", "*.md")):
        paths.extend(p.relative_to(source) for p in (source / directory).rglob(pattern))
    for name in paths:
        src = source / name
        if not src.is_file() or src.resolve() != src:
            raise RuntimeError(f"Missing or linked release file: {src}")
        target = release / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    for required in ("skills/neohive/SKILL.md", "app/multi_neo/node/cli.py"):
        if not (release / required).is_file():
            raise RuntimeError(f"Incomplete release: {required}")
    (release / "deploy.sh").chmod(0o755)
    run("bash", "-n", "deploy.sh", cwd=release)
    run(
        "uv",
        "run",
        "--no-project",
        "--script",
        "manage.py",
        "--help",
        cwd=release,
        capture=True,
    )

    return paths


def defaults(dest: Path, port: int | None) -> None:
    (dest / "config").mkdir(exist_ok=True)
    (dest / "data").mkdir(exist_ok=True)
    if not (dest / ".env").exists():
        env = (dest / ".env.example").read_text()
        project = os.getenv("COMPOSE_PROJECT_NAME") or "neohive"
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project):
            raise RuntimeError("Invalid COMPOSE_PROJECT_NAME")
        scope = hashlib.sha256(str(dest).encode()).hexdigest()[:12]
        env = env.replace(
            "NEOHIVE_IMAGE=neohive:gateway", f"NEOHIVE_IMAGE=neohive:node-{scope}"
        )
        env += f"\nCOMPOSE_PROJECT_NAME={project}\n"
        if port is not None:
            env = env.replace("NEOHIVE_PORT=7889", f"NEOHIVE_PORT={port}")
        if os.getuid() and os.getgid():
            env = env.replace("PUID=1000", f"PUID={os.getuid()}").replace(
                "PGID=1000", f"PGID={os.getgid()}"
            )
        (dest / ".env").write_text(env)
    config = dest / "config/node.toml"
    if not config.exists():
        template = (dest / "config/node.example.toml").read_text()
        config.write_text(
            template.replace("enabled = true", "enabled = false").replace(
                'prefer = "remote_then_local"', 'prefer = "local_only"'
            )
        )


def build(
    release: Path, dest: Path, service: dict, image_id: str | None
) -> tuple[str, str]:
    image = service["image"]
    base = service["build"]["args"]["NEO_IMAGE"]
    digest = hashlib.sha256(base.encode())
    for name in ("Dockerfile", ".dockerignore", "app", "docker"):
        for file in (
            sorted((release / name).rglob("*"))
            if (release / name).is_dir()
            else [release / name]
        ):
            if file.is_file():
                digest.update(str(file.relative_to(release)).encode())
                digest.update(file.read_bytes())
    key = digest.hexdigest()
    old = run(
        "docker",
        "image",
        "ls",
        "--no-trunc",
        "--format",
        "{{.ID}}",
        image,
        cwd=dest,
        capture=True,
    )
    marker = dest / ".bootstrap-image"
    if image_id:
        metadata = json.loads(
            run("docker", "image", "inspect", image_id, cwd=dest, capture=True)
        )[0]
        if (
            metadata["Id"] != image_id
            or (metadata["Config"].get("Labels") or {}).get("neohive.admin-init") != "1"
        ):
            raise RuntimeError("Not a supported NeoHive image")
        run("docker", "tag", image_id, image, cwd=dest)
    elif not old or not marker.exists() or marker.read_text() != f"{key} {old}":
        run(
            "docker",
            "build",
            "--build-arg",
            f"NEO_IMAGE={base}",
            "-t",
            image,
            ".",
            cwd=release,
        )
    return image, key


def deploy(
    dest: Path,
    release: Path,
    managed: list[Path],
    port: int | None,
    image_id: str | None,
) -> None:
    fresh = not (dest / ".env").exists()
    for path in ("config", "data", ".env", "config/node.toml", ".bootstrap-image"):
        if (dest / path).is_symlink():
            raise RuntimeError(f"Unexpected link at {dest / path}")
    for path in managed:
        if (dest / path).resolve() != dest / path:
            raise RuntimeError(f"Refusing to overwrite a linked path: {path}")
    if fresh:
        # Reject a conflicting project before writing persistent defaults.
        guard_project(dest, os.getenv("COMPOSE_PROJECT_NAME") or "neohive", "")
    changed = [
        name
        for name in managed
        if not (dest / name).exists()
        or (release / name).read_bytes() != (dest / name).read_bytes()
    ]
    backup = Path(tempfile.mkdtemp(prefix=".rollback-", dir=dest))
    print(f"Release backup: {backup}", flush=True)
    for name in managed + [
        Path(".env"),
        Path("config/node.toml"),
        Path(".bootstrap-image"),
    ]:
        if (dest / name).is_file():
            (backup / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest / name, backup / name)
    compose = ("docker", "compose")
    previous = ""
    image = ""
    started = False
    try:
        for name in changed:
            target = dest / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(release / name, target)
        (dest / "deploy.sh").chmod(0o755)
        defaults(dest, port)
        config = json.loads(
            run(*compose, "config", "--format", "json", cwd=dest, capture=True)
        )
        service = config["services"]["neohive"]
        guard_project(dest, config["name"], service["image"])
        ports = service.get("ports", [])
        if fresh and (
            service.get("network_mode") == "host"
            or len(ports) != 1
            or ports[0].get("host_ip") != "127.0.0.1"
        ):
            raise RuntimeError(
                "New installations require a single loopback binding. Check Compose environment overrides."
            )
        cid = run(*compose, "ps", "-q", "neohive", cwd=dest, capture=True)
        if cid:
            previous = run(
                "docker", "inspect", "-f", "{{.Image}}", cid, cwd=dest, capture=True
            )
            run("docker", "tag", previous, f"neohive:{backup.name[1:]}", cwd=dest)
        image, key = build(release, dest, service, image_id)
        started = True
        run(
            *compose,
            "up",
            "-d",
            "--no-build",
            "--wait",
            "--wait-timeout",
            "300",
            "neohive",
            cwd=dest,
        )
        current = run(
            "docker", "image", "inspect", "-f", "{{.Id}}", image, cwd=dest, capture=True
        )
        (dest / ".bootstrap-image").write_text(f"{key} {current}")
    except (Exception, KeyboardInterrupt):
        if not fresh:
            for source in backup.rglob("*"):
                if source.is_file():
                    shutil.copy2(source, dest / source.relative_to(backup))
            if previous and started:
                run("docker", "tag", previous, image, cwd=dest)
                run(*compose, "up", "-d", "--no-build", "--wait", "neohive", cwd=dest)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(prog="NeoHive bootstrap")
    parser.add_argument("action", choices=["install", "update"])
    parser.add_argument("--install-path", type=Path)
    parser.add_argument(
        "--port", type=int, help="Loopback HTTPS port for a new deployment"
    )
    parser.add_argument(
        "--source", type=Path, help="Local release directory instead of GitHub main"
    )
    parser.add_argument(
        "--no-clients", action="store_true", help="Skip client registration"
    )
    parser.add_argument(
        "--image-id",
        help="Use an already loaded, trusted image built from this release (full sha256 ID)",
    )
    args = parser.parse_args()
    if args.image_id and not re.fullmatch(r"sha256:[0-9a-f]{64}", args.image_id):
        parser.error("use the full sha256 image ID")
    if args.action == "update" and args.install_path:
        parser.error("--install-path applies only to installation")
    caller = Path(os.getenv("NEOHIVE_CALLER_DIR", os.getcwd()))
    dest = (
        HERE
        if args.action == "update"
        else (args.install_path or HOME / "cargo/bin/neohive").expanduser().resolve()
    )
    if args.port is not None and (
        not 1 <= args.port <= 65535
        or (dest / ".env").exists()
        or args.action != "install"
    ):
        parser.error("--port requires a new installation and a valid TCP port")
    source = (
        (caller / args.source.expanduser()).resolve()
        if args.source
        else HERE
        if args.action == "install"
        else None
    )
    os.umask(0o077)
    check_host(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="neohive-") as tmp:
        work = Path(tmp)
        ensure_uv(work)
        release = work / "release"
        managed = stage(source or checkout(work), release)
        dest.mkdir(exist_ok=True)
        fd = os.open(dest, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            deploy(dest, release, managed, args.port, args.image_id)
            run("./deploy.sh", "link", cwd=dest)
            if args.no_clients:
                run("./deploy.sh", "doctor", "--browser", cwd=dest)
            else:
                run("./deploy.sh", "install", "--all", cwd=dest)
        finally:
            os.close(fd)
    print(f"NeoHive ready at {dest}. Run {LINK} open or restart your MCP client.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        subprocess.CalledProcessError,
    ) as exc:
        sys.exit(f"NeoHive bootstrap failed: {exc}")
