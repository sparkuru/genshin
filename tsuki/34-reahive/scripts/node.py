"""Local-only build and sandbox execution. Never accept Docker arguments over HTTP."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
import json

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "reahive:active"


def docker(*args):
    return ["docker", "--context", "default", *args]


def run(image, args, output=None, upload=None, size=0, name="", errors=None):
    cid = "reahive-" + uuid.uuid4().hex
    invocation = [
        "run",
        "--name",
        cid,
        "--rm",
        "--pull=never",
        "-i",
        "--init",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=1000:1000",
        "--memory=4g",
        "--cpus=2",
        "--pids-limit=512",
        "--tmpfs=/tmp:rw,nosuid,nodev,size=2g,mode=1777",
        image,
    ]
    # Build the archive here. Never extract a client-provided archive on the host.
    with tempfile.TemporaryFile() as data:
        if args[0] == "guide":
            cmd = ["guide", args[1] if len(args) > 1 else "SKILL.md"]
        else:
            with tarfile.open(fileobj=data, mode="w") as archive:
                if upload is not None:
                    info = tarfile.TarInfo("0/" + name)
                    info.size, info.mode = size, 0o400
                    archive.addfile(info, upload)
            data.seek(0)
            cmd = ["run", *args]
        try:
            return subprocess.call(
                docker(*invocation, *cmd),
                stdin=data,
                stdout=output,
                stderr=errors,
                timeout=600,
            )
        except subprocess.TimeoutExpired:
            subprocess.run(docker("rm", "-f", cid), capture_output=True, timeout=15)
            raise


def deploy(argv):
    p = argparse.ArgumentParser(prog="reahive deploy")
    source = p.add_mutually_exclusive_group()
    source.add_argument(
        "--source", type=Path, help="trusted official Git checkout, committed HEAD"
    )
    source.add_argument(
        "--version", help="use npm instead of local rea/ (latest or X.Y.Z)"
    )
    p.add_argument("--lite", action="store_true", help="omit Ghidra and JDK")
    a = p.parse_args(argv)
    if a.version is None:
        a.source = (a.source or ROOT / "rea").resolve()
        # Reject parent Git repository discovery when the nested clone is missing.
        if (
            not (a.source / ".git").exists()
            or not (a.source / "scripts/rea.mjs").is_file()
        ):
            p.error(f"missing REA checkout at {a.source}, run python3 install.py")
    runtime = ROOT / "runtime"
    candidate = "reahive:build-" + uuid.uuid4().hex[:12]
    opts = []
    if not a.lite:
        base = "reahive-ghidra:12.2-jdk25"
        with (runtime / "ghidra.Dockerfile").open("rb") as f:
            subprocess.run(docker("build", "-t", base, "-"), stdin=f, check=True)
        opts.extend(["--build-arg", "BASE=" + base])
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        if a.source:
            git = ["git", "-C", str(a.source)]
            rev = subprocess.check_output(
                [*git, "rev-parse", "HEAD"], text=True
            ).strip()
            subprocess.run(
                [*git, "archive", "--format=tar", "-o", str(tmp / "source.tar"), rev],
                check=True,
            )
            opts.extend(["--target", "source", "--label", "reahive.revision=" + rev])
        else:
            if not re.fullmatch(r"latest|[0-9]+\.[0-9]+\.[0-9]+", a.version):
                raise ValueError("expected latest or X.Y.Z")
            opts.extend(["--target", "release", "--build-arg", "VERSION=" + a.version])
            if a.version == "latest":
                opts.append("--no-cache")
        for name in ("Dockerfile", "entry.sh", "sample.c"):
            shutil.copyfile(runtime / name, tmp / name)
        with tempfile.TemporaryFile() as context:
            with tarfile.open(fileobj=context, mode="w:gz", compresslevel=1) as archive:
                archive.add(tmp, arcname=".")
            context.seek(0)
            subprocess.run(
                docker("build", *opts, "-t", candidate, "-"),
                stdin=context,
                check=True,
            )
    if run(candidate, ["--version"]):
        raise ValueError("candidate failed startup")
    check = (
        ["decompile", "/opt/reahive/sample", "ticket_price", "--json"]
        if not a.lite
        else ["inspect-artifact", "/opt/reahive/sample", "--json"]
    )
    with tempfile.TemporaryFile() as result:
        if run(candidate, ["guide"], result):
            raise ValueError("missing official guide")
        result.seek(0)
        result.truncate()
        status = run(candidate, check, result)
        result.seek(0)
        if status:
            shutil.copyfileobj(result, sys.stderr.buffer)
            raise ValueError(f"{candidate} failed {check[0]}")
        evidence = json.load(result)
        if not evidence.get("evidence_id") or evidence.get("error"):
            raise ValueError("missing analysis evidence")
        if not a.lite:
            code = evidence.get("normalized_result")
            if (
                not isinstance(code, str)
                or "ticket_price" not in code
                or "return" not in code
            ):
                raise ValueError("no usable sample pseudocode, keeping current image")
    subprocess.run(docker("tag", candidate, IMAGE), check=True)
    print(f"local: {IMAGE} = {candidate}")
