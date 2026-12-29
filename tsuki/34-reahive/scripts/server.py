"""IPv4 HTTP service for an explicitly trusted network."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address, ip_network
import json
import subprocess
import tempfile
import threading

from node import IMAGE, docker, run
from protocol import LIMIT, MAX_RESULT, OPS, validate


class Server(ThreadingHTTPServer):
    # Bound slow clients separately from expensive analysis calls.
    slots = threading.BoundedSemaphore(12)
    jobs = threading.BoundedSemaphore(2)

    def verify_request(self, request, address):
        return any(
            ip_address(address[0]) in net for net in self.allowed
        ) and self.slots.acquire(False)

    def process_request_thread(self, request, address):
        try:
            request.settimeout(30)
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, data, status=0):
        if isinstance(data, dict):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header(
            "Content-Type",
            "application/octet-stream"
            if code == 200 and self.command == "POST"
            else "application/json",
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-ReaHive-Exit", str(status))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if "Origin" in self.headers or "Sec-Fetch-Site" in self.headers:
            return self.reply(403, {"error": "use the node client"})
        if self.path == "/health":
            check = subprocess.run(
                docker("image", "inspect", "--format", "{{.Id}}", IMAGE),
                capture_output=True,
                timeout=8,
            )
            return self.reply(
                503 if check.returncode else 200,
                {"ready": not check.returncode, "api": 1},
            )
        if self.path == "/v1/capabilities":
            return self.reply(
                200,
                {
                    "commands": sorted(OPS),
                    "max_bytes": LIMIT,
                    "options": ["--json"],
                    "files": 1,
                },
            )
        self.reply(404, {"error": "unknown endpoint"})

    def do_POST(self):
        if self.path != "/v1/run":
            return self.reply(404, {"error": "unknown endpoint"})
        if (
            "Origin" in self.headers
            or "Sec-Fetch-Site" in self.headers
            or self.headers.get("Content-Type") != "application/octet-stream"
            or self.headers.get("X-ReaHive") != "1"
            or "Transfer-Encoding" in self.headers
            or len(self.headers.get_all("Content-Length", [])) != 1
        ):
            return self.reply(400, {"error": "invalid request headers"})
        if not self.server.jobs.acquire(False):
            return self.reply(429, {"error": "node busy"})
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= LIMIT + 8192:
                return self.reply(413, {"error": "invalid request length"})
            line = self.rfile.readline(min(length, 8192))
            if not line.endswith(b"\n"):
                raise ValueError("missing metadata")
            meta = json.loads(line)
            if not isinstance(meta, dict):
                raise ValueError("invalid metadata")
            args, name, size = (
                meta.get("args"),
                meta.get("name", ""),
                length - len(line),
            )
            validate(args, name, size)
            if name:
                args[1] = "/tmp/inputs/0/" + name
            with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
                status = run(
                    IMAGE, args, out, self.rfile if name else None, size, name, err
                )
                if out.tell() > MAX_RESULT:
                    return self.reply(502, {"error": "result exceeds 32 MiB"})
                out.seek(0)
                data = out.read()
                if status and not data:
                    err.seek(0)
                    data = err.read(4096) or b"analysis failed"
                self.reply(200, data, status)
        except (ValueError, UnicodeError) as exc:
            self.reply(400, {"error": str(exc)[:200]})
        except (TimeoutError, subprocess.TimeoutExpired):
            self.reply(504, {"error": "request timed out"})
        except OSError:
            self.reply(500, {"error": "input incomplete or node unavailable"})
        finally:
            self.server.jobs.release()


def settings(argv):
    p = argparse.ArgumentParser(prog="reahive serve")
    p.add_argument("--bind", default="127.0.0.1")
    p.add_argument("--port", type=int, default=7891)
    p.add_argument("--allow", action="append", default=[])
    a = p.parse_args(argv)
    addr = ip_address(a.bind)
    if (
        addr.version != 4
        or addr.is_unspecified
        or addr.is_multicast
        or not 1 <= a.port <= 65535
    ):
        p.error("choose a single IPv4 interface and valid port")
    if not addr.is_loopback and not a.allow:
        p.error("LAN requires --allow CIDR")
    nets = [ip_network(s) for s in a.allow]
    if any(net.version != 4 or not net.prefixlen for net in nets):
        p.error("choose trusted IPv4 ranges")
    if not nets:
        nets = [ip_network("127.0.0.0/8")]
    nets.append(ip_network(str(addr) + "/32"))
    return a, nets


def serve(argv):
    a, nets = settings(argv)
    addr = a.bind
    with Server((str(addr), a.port), Handler, bind_and_activate=False) as server:
        server.allowed = nets
        server.server_bind()
        server.server_activate()
        print(f"ReaHive http://{addr}:{a.port} allowed={nets}", flush=True)
        server.serve_forever()
