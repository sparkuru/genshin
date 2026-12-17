"""Run a project matrix from a trusted JSON file. Python 3.9+, Docker or SSH."""
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid


def run(args, timeout=60, data=None):
    p = subprocess.run(args, input=data, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=timeout)
    if p.returncode:
        raise RuntimeError(f"exit {p.returncode}: " + p.stdout.decode(errors="replace"))
    return p.stdout.decode(errors="replace").strip()


def probe(device, record):
    cid = None
    token = uuid.uuid4().hex
    stage = "prepare"
    try:
        if device["backend"] == "docker":
            image = device["image"]
            record["image"] = run(["docker", "image", "inspect", "-f", "{{.Id}}", image])
            args = ["docker", "create", "--label", "ego.run=" + token,
                    "--network", "none", "--cap-drop=ALL", "--security-opt",
                    "no-new-privileges", "--user", "65534:65534",
                    "--tmpfs", "/work:rw,exec,mode=1777,size=" + device.get("size", "64m")]
            if "platform" in device:
                args += ["--platform", device["platform"]]
            cid = run(args + ["--entrypoint", "/bin/sh", record["image"],
                              "-c", "sleep 1800"])
            record.update(container=cid, owner=token)
            run(["docker", "start", cid])
            prefix = ["docker", "exec", "-w", "/work", cid, "/bin/sh", "-ec"]
            for src in device.get("files", []):
                path = Path(src)
                if not path.is_file() or path.is_symlink():
                    raise ValueError("expected regular file: " + src)
                run(["docker", "exec", "-i", "-w", "/work", cid, "/bin/sh",
                     "-ec", 'cat > "./$1"; chmod 700 "./$1"', "copy", path.name],
                    data=path.read_bytes())
            record["system"] = run(prefix + ["uname -sm; cat /etc/os-release; id"])
        elif device["backend"] == "ssh":
            prefix = ["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
                      "-oForwardAgent=no", "-oConnectTimeout=5", "-T", "--", device["host"]]
            record["system"] = run(prefix + ["hostname"])
            if record["system"] != device["hostname"]:
                raise ValueError("unexpected guest hostname")
        else:
            raise ValueError("unknown backend")
        stage = "check"
        record["output"] = run(prefix + [device["check"]], device.get("timeout", 90))
        record["result"] = "pass"
    except Exception as exc:
        record.update(result="blocked" if stage == "prepare" else "fail", error=str(exc))
    finally:
        if cid:
            try:
                owner = run(["docker", "inspect", "-f",
                             '{{index .Config.Labels "ego.run"}}', cid])
                if owner != token:
                    raise ValueError("owner mismatch")
                run(["docker", "rm", "-f", "-v", cid])
                record["cleanup"] = "removed"
            except Exception as exc:
                record["cleanup_error"] = str(exc)


def main():
    os.umask(0o077)
    config = Path(sys.argv[1]).resolve()
    os.chdir(config.parent)
    devices = json.loads(config.read_text(encoding="utf-8"))
    if not isinstance(devices, list) or not devices:
        raise ValueError("expected nonempty list")
    folder = Path(tempfile.mkdtemp(prefix="ego-", dir=os.environ.get("EGO_RESULTS") or None))
    report = folder / "report.json"
    print(report, flush=True)
    rows = []
    for device in devices:
        row = dict(name=device["name"], backend=device["backend"],
                   started=datetime.datetime.now(datetime.timezone.utc).isoformat())
        rows.append(row)
        probe(device, row)
        report.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(row["name"], row["result"], row.get("cleanup_error", ""), flush=True)
    return int(any(r["result"] != "pass" or "cleanup_error" in r for r in rows))


if __name__ == "__main__":
    sys.exit(main())
