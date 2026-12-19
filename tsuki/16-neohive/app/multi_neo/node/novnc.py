"""noVNC Basic Auth password handling and nginx reloading."""

from __future__ import annotations

import hashlib
import logging
import os
import secrets
import subprocess
from pathlib import Path

from multi_neo.config import Settings

LOGGER = logging.getLogger(__name__)
APR1_ALPHABET = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def _to64(value: int, length: int) -> str:
    result = []
    for _ in range(length):
        result.append(APR1_ALPHABET[value & 0x3F])
        value >>= 6
    return "".join(result)


def apr1_hash(password: str, salt: str | None = None) -> str:
    """Apache's ``$apr1$`` MD5 hash, accepted by nginx auth_basic."""
    raw_password = password.encode()
    raw_salt = (salt or secrets.token_urlsafe(6))[:8].encode()
    magic = b"$apr1$"
    inner = hashlib.md5(raw_password + magic + raw_salt)
    alternate = hashlib.md5(raw_password + raw_salt + raw_password).digest()
    length = len(raw_password)
    remaining = length
    while remaining > 0:
        inner.update(alternate[: min(16, remaining)])
        remaining -= 16
    remaining = length
    while remaining:
        inner.update(b"\x00" if remaining & 1 else raw_password[:1])
        remaining >>= 1
    digest = inner.digest()
    for index in range(1000):
        context = hashlib.md5()
        context.update(raw_password if index & 1 else digest)
        if index % 3:
            context.update(raw_salt)
        if index % 7:
            context.update(raw_password)
        context.update(digest if index & 1 else raw_password)
        digest = context.digest()
    encoded = "".join(
        (
            _to64((digest[0] << 16) | (digest[6] << 8) | digest[12], 4),
            _to64((digest[1] << 16) | (digest[7] << 8) | digest[13], 4),
            _to64((digest[2] << 16) | (digest[8] << 8) | digest[14], 4),
            _to64((digest[3] << 16) | (digest[9] << 8) | digest[15], 4),
            _to64((digest[4] << 16) | (digest[10] << 8) | digest[5], 4),
            _to64(digest[11], 2),
        )
    )
    return f"$apr1${raw_salt.decode()}${encoded}"


class NovncAuth:
    """Keeps the noVNC password file and nginx's htpasswd file in sync."""

    def __init__(self, settings: Settings, nginx_config: Path | None = None):
        self.settings = settings
        self.nginx_config = nginx_config or Path(
            os.environ.get("NEOHIVE_NGINX_CONFIG", "/etc/neohive/nginx.conf")
        )

    def ensure_password(self) -> str:
        path = self.settings.novnc_password_path
        if path.exists():
            password = path.read_text().strip()
            # /run is ephemeral: the htpasswd file must be regenerated after
            # every container restart even when the password itself persists.
            self.write_htpasswd()
            return password
        password = secrets.token_urlsafe(12)
        self.set_password(password)
        return password

    def current_password(self) -> str | None:
        try:
            return self.settings.novnc_password_path.read_text().strip()
        except OSError:
            return None

    def set_password(self, password: str) -> None:
        if len(password) < 8:
            raise ValueError("noVNC password must have at least 8 characters")
        path = self.settings.novnc_password_path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w") as handle:
            handle.write(password + "\n")
        path.chmod(0o600)
        self.write_htpasswd()

    def write_htpasswd(self) -> Path:
        password = self.current_password()
        if password is None:
            raise RuntimeError("noVNC password is not configured")
        path = self.settings.htpasswd_path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
        with os.fdopen(descriptor, "w") as handle:
            handle.write(f"{self.settings.novnc_username}:{apr1_hash(password)}\n")
        os.replace(temporary, path)
        try:
            import grp

            gid = grp.getgrnam("www-data").gr_gid
            os.chown(path, 0, gid)
        except (KeyError, OSError, ImportError):
            path.chmod(0o640)
        return path

    def reload_nginx(self) -> bool:
        """Ask nginx to re-read htpasswd; a missing nginx is not fatal in tests."""
        try:
            result = subprocess.run(
                ["nginx", "-s", "reload", "-c", str(self.nginx_config)],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            LOGGER.info("nginx reload skipped: %s", exc)
            return False
        if result.returncode != 0:
            LOGGER.info("nginx reload failed: %s", result.stderr.strip())
            return False
        return True
