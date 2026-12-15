"""Node configuration loaded from TOML with environment overrides."""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path("/etc/neohive/node.toml")
DEFAULT_DATA_DIR = Path("/data/node")


class ConfigError(RuntimeError):
    """Raised when node configuration is invalid."""


@dataclass(frozen=True)
class ManualPeer:
    """A peer address supplied by the administrator instead of mDNS."""

    address: str
    port: int = 7889
    name: str = ""


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings for one neohive node."""

    name: str = "neohive"
    data_dir: Path = DEFAULT_DATA_DIR
    peer_host: str = "0.0.0.0"
    peer_port: int = 7889
    admin_host: str = "127.0.0.1"
    admin_port: int = 18080
    local_host: str = "127.0.0.1"
    local_port: int = 18081
    novnc_port: int = 7889
    novnc_username: str = "neohive"
    novnc_upstream: str = "http://127.0.0.1:6080"
    neo_mcp_url: str = "http://127.0.0.1:9010/mcp"
    neo_ready_url: str = "http://127.0.0.1:9010/system/ready"
    labels: tuple[str, ...] = ()
    routing_prefer: str = "remote_then_local"
    discovery_enabled: bool = True
    discovery_interfaces: tuple[str, ...] = ()
    discovery_ttl_seconds: int = 90
    status_interval_seconds: int = 30
    status_jitter_seconds: int = 5
    status_expiry_seconds: int = 90
    active_check: bool = True
    pairing_ttl_seconds: int = 300
    connection_ttl_seconds: int = 3600
    peer_request_timeout_seconds: float = 15.0
    htpasswd_file: Path | None = None
    manual_peers: tuple[ManualPeer, ...] = field(default_factory=tuple)

    # Derived paths -------------------------------------------------------
    @property
    def identity_dir(self) -> Path:
        return self.data_dir / "identity"

    @property
    def tls_dir(self) -> Path:
        return self.identity_dir / "tls"

    @property
    def credentials_dir(self) -> Path:
        return self.data_dir / "credentials"

    @property
    def peers_dir(self) -> Path:
        return self.data_dir / "peers"

    @property
    def run_dir(self) -> Path:
        return self.data_dir / "run"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "state.db"

    @property
    def admin_token_path(self) -> Path:
        return self.data_dir / "admin.token"

    @property
    def novnc_password_path(self) -> Path:
        return self.data_dir / "novnc.password"

    @property
    def htpasswd_path(self) -> Path:
        return self.htpasswd_file or (self.run_dir / "htpasswd")

    @property
    def cert_path(self) -> Path:
        return self.tls_dir / "cert.pem"

    @property
    def key_path(self) -> Path:
        return self.tls_dir / "key.pem"

    def ensure_directories(self) -> None:
        """Create private runtime directories without touching Neo's data."""
        for path in (
            self.data_dir,
            self.identity_dir,
            self.tls_dir,
            self.credentials_dir,
            self.peers_dir,
            self.run_dir,
        ):
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            try:
                path.chmod(0o700)
            except OSError:
                pass


def _int(value: Any, name: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} must be an integer") from exc


def _float(value: Any, name: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} must be a number") from exc


def _bool(value: Any, name: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off"}:
            return False
    raise ConfigError(f"{name} must be a boolean")


def _port(value: Any, name: str) -> int:
    port = _int(value, name)
    if not 1 <= port <= 65535:
        raise ConfigError(f"{name} must be between 1 and 65535")
    return port


def _string_list(value: Any, name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return tuple(part.strip() for part in value.split(",") if part.strip())
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return tuple(item.strip() for item in value if item.strip())
    raise ConfigError(f"{name} must be a list of strings")


def _manual_peers(value: Any) -> tuple[ManualPeer, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ConfigError("discovery.manual_peers must be a list of tables")
    peers: list[ManualPeer] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict) or not item.get("address"):
            raise ConfigError(
                f"discovery.manual_peers[{index}] needs an address"
            )
        peers.append(
            ManualPeer(
                address=str(item["address"]),
                port=_port(item.get("port", 7889), "manual peer port"),
                name=str(item.get("name", "")),
            )
        )
    return tuple(peers)


def _read_toml(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    try:
        with path.open("rb") as handle:
            document = tomllib.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    if not isinstance(document, dict):
        raise ConfigError(f"{path} must contain a TOML table")
    return document


def _env(environ: Mapping[str, str], key: str) -> str | None:
    value = environ.get(key)
    if value is None or value == "":
        return None
    return value


def load_settings(
    config_path: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> Settings:
    """Load node.toml plus NEOHIVE_* environment overrides."""
    environ = os.environ if environ is None else environ
    if config_path is None:
        config_path = environ.get("NEOHIVE_CONFIG") or DEFAULT_CONFIG_PATH
    path = Path(config_path)
    document = _read_toml(path)

    node = document.get("node", {})
    discovery = document.get("discovery", {})
    routing = document.get("routing", {})
    neo = document.get("neo", {})
    vnc = document.get("vnc", {})
    security = document.get("security", {})
    for section_name, section in (
        ("node", node),
        ("discovery", discovery),
        ("routing", routing),
        ("neo", neo),
        ("vnc", vnc),
        ("security", security),
    ):
        if not isinstance(section, dict):
            raise ConfigError(f"[{section_name}] must be a TOML table")

    data_dir = _env(environ, "NEOHIVE_DATA_DIR") or node.get("data_dir")
    settings = Settings(
        name=str(node.get("name", "neohive")),
        data_dir=Path(data_dir) if data_dir else DEFAULT_DATA_DIR,
        peer_host=str(node.get("peer_host", "0.0.0.0")),
        peer_port=_port(
            _env(environ, "NEOHIVE_PEER_PORT") or node.get("peer_port", 7889),
            "node.peer_port",
        ),
        admin_host=str(node.get("admin_host", "127.0.0.1")),
        admin_port=_port(
            _env(environ, "NEOHIVE_ADMIN_PORT") or node.get("admin_port", 18080),
            "node.admin_port",
        ),
        local_host=str(node.get("local_host", "127.0.0.1")),
        local_port=_port(
            _env(environ, "NEOHIVE_LOCAL_PORT") or node.get("local_port", 18081),
            "node.local_port",
        ),
        novnc_port=_port(
            _env(environ, "NEOHIVE_NOVNC_PORT") or node.get("novnc_port", 7889),
            "node.novnc_port",
        ),
        novnc_username=str(vnc.get("username", "neohive")),
        novnc_upstream=str(vnc.get("upstream", "http://127.0.0.1:6080")),
        neo_mcp_url=str(neo.get("mcp_url", "http://127.0.0.1:9010/mcp")),
        neo_ready_url=str(neo.get("ready_url", "http://127.0.0.1:9010/system/ready")),
        labels=_string_list(routing.get("labels"), "routing.labels"),
        routing_prefer=str(routing.get("prefer", "remote_then_local")),
        discovery_enabled=_bool(
            discovery.get("enabled", True), "discovery.enabled"
        ),
        discovery_interfaces=_string_list(
            discovery.get("interfaces"), "discovery.interfaces"
        ),
        discovery_ttl_seconds=_int(
            discovery.get("ttl_seconds", 90), "discovery.ttl_seconds"
        ),
        status_interval_seconds=_int(
            discovery.get("status_interval_seconds", 30),
            "discovery.status_interval_seconds",
        ),
        status_jitter_seconds=_int(
            discovery.get("status_jitter_seconds", 5),
            "discovery.status_jitter_seconds",
        ),
        status_expiry_seconds=_int(
            discovery.get("status_expiry_seconds", 90),
            "discovery.status_expiry_seconds",
        ),
        active_check=_bool(
            routing.get("active_check", True), "routing.active_check"
        ),
        pairing_ttl_seconds=_int(
            security.get("pairing_code_ttl_seconds", 300),
            "security.pairing_code_ttl_seconds",
        ),
        connection_ttl_seconds=_int(
            security.get("connection_ttl_seconds", 3600),
            "security.connection_ttl_seconds",
        ),
        peer_request_timeout_seconds=_float(
            security.get("peer_request_timeout_seconds", 15.0),
            "security.peer_request_timeout_seconds",
        ),
        htpasswd_file=(
            Path(_env(environ, "NEOHIVE_HTPASSWD_PATH"))
            if _env(environ, "NEOHIVE_HTPASSWD_PATH")
            else (Path(str(node["htpasswd_path"])) if node.get("htpasswd_path") else None)
        ),
        manual_peers=_manual_peers(discovery.get("manual_peers")),
    )
    if settings.routing_prefer not in {"remote_then_local", "local_only", "remote_only"}:
        raise ConfigError(
            "routing.prefer must be remote_then_local, local_only or remote_only"
        )
    if settings.status_expiry_seconds <= 0 or settings.discovery_ttl_seconds <= 0:
        raise ConfigError("discovery TTLs must be positive")
    if settings.pairing_ttl_seconds <= 0 or settings.connection_ttl_seconds <= 0:
        raise ConfigError("security TTLs must be positive")
    return replace(settings)
