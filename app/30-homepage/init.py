"""Prepare a local Homepage installation without replacing user settings."""
import argparse
import ipaddress
import os
from pathlib import Path
import re
import secrets
import subprocess
from zipfile import ZipFile

os.chdir(Path(__file__).resolve().parent)
parser = argparse.ArgumentParser()
parser.add_argument("host", help="IPv4 address or DNS name")
args = parser.parse_args()
host = args.host
try:
    ipaddress.IPv4Address(host)
    san = "IP:" + host
except ValueError:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", host) or not re.search("[a-zA-Z]", host):
        parser.error("Enter an IPv4 address or DNS name without scheme or port")
    san = "DNS:" + host

os.umask(0o077)
env = Path(".env")
if env.exists() and f"HOMEPAGE_HOST={host}" not in env.read_text().splitlines():
    parser.error("Host differs from .env. Check the deployment directory and TLS certificate.")

def seed(path, text):
    if not path.exists():
        path.write_text(text)

seed(env, f"HOMEPAGE_HOST={host}\nPUID={os.getuid()}\nPGID={os.getgid()}\n")
private = Path("private")
private.mkdir(exist_ok=True)
seed(private / "password", secrets.token_hex(16) + "\n")
cert, key = private / "cert.pem", private / "key.pem"
if cert.exists() != key.exists():
    parser.error("Incomplete TLS pair. Restore the missing file first.")
if not cert.exists():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-days", "825", "-subj", "/CN=" + host, "-addext",
                    "subjectAltName=" + san, "-keyout", key, "-out", cert], check=True)
config = Path("config")
config.mkdir(exist_ok=True)
seed(config / "services.yaml", "[]\n")
seed(config / "settings.yaml", "title: 导航\nlanguage: zh-CN\nheaderStyle: clean\n")
for name in ["widgets", "bookmarks", "docker", "kubernetes"]:
    seed(config / (name + ".yaml"), "[]\n" if name in ("widgets", "bookmarks") else "{}\n")
for name in ["custom.css", "custom.js"]:
    seed(config / name, "")

assets = Path("code-server")
user = Path("editor/.local/share/code-server/User")
user.mkdir(parents=True, exist_ok=True)
seed(user / "settings.json", (assets / "settings.json").read_text())
layout = assets / "layout"
with ZipFile("editor/config-layout.vsix", "w") as archive:
    for path in layout.rglob("*"):
        if path.is_file():
            archive.write(path, path.relative_to(layout))
