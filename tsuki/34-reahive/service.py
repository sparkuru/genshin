"""Install a systemd service for this checkout as the current Docker user."""

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import http.client

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "scripts"))
from server import settings  # noqa: E402

a, _ = settings(sys.argv[1:])
if not re.fullmatch(r"[/a-zA-Z0-9._-]+", str(root)) or root.is_relative_to("/tmp"):
    sys.exit("Use a persistent service path with no spaces or special characters")
if not os.getuid():
    sys.exit("Run as the intended unprivileged Docker user")
unit = Path("/etc/systemd/system/reahive.service")
mark = "# Managed by ReaHive"
old = unit.read_text() if unit.exists() else None
if unit.is_symlink() or (old is not None and not old.startswith(mark + "\n")):
    sys.exit(f"Existing unmanaged unit preserved: {unit}")
args = f"--bind {a.bind} --port {a.port}" + "".join(
    f" --allow {net}" for net in a.allow
)
content = f"""{mark}
[Unit]
Description=ReaHive static analysis node
After=network-online.target docker.service
Wants=network-online.target docker.service

[Service]
User={os.getuid()}
WorkingDirectory={root}
ExecStart=/usr/bin/python3 {root}/scripts/reahive serve {args}
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
Environment=HOME=/tmp
Environment=DOCKER_CONFIG=/tmp/docker
ProtectSystem=strict
ProtectHome=read-only
RestrictSUIDSGID=true
LimitFSIZE=320M

[Install]
WantedBy=multi-user.target
"""


def admin(*cmd):
    subprocess.run(["sudo", *cmd], check=True)


with tempfile.TemporaryDirectory() as tmp:
    f = Path(tmp) / unit.name
    f.write_text(content)
    subprocess.run(["systemd-analyze", "verify", f], check=True)
    if old and content != old:
        admin("cp", "-p", unit, str(unit) + f".bak.{time.time_ns()}")
    admin("install", "-m", "0644", f, unit)
admin("systemctl", "daemon-reload")
admin("systemctl", "enable", unit.name)
admin("systemctl", "restart", unit.name)
for attempt in range(20):
    conn = http.client.HTTPConnection(a.bind, a.port, timeout=3)
    try:
        conn.request("GET", "/health")
        if (
            conn.getresponse().status == 200
            and subprocess.call(["systemctl", "is-active", "--quiet", unit.name]) == 0
        ):
            print(f"Ready: http://{a.bind}:{a.port}")
            break
    except OSError:
        pass
    finally:
        conn.close()
    time.sleep(0.5)
else:
    sys.exit("Service not ready; check journalctl -u reahive")
