"""Configuration parsing and environment overrides."""

from __future__ import annotations

from pathlib import Path

import pytest

from multi_neo.config import ConfigError, ManualPeer, load_settings


def test_toml_and_environment_overrides(tmp_path: Path) -> None:
    config = tmp_path / "node.toml"
    config.write_text(
        """
[node]
name = "lab"
data_dir = "/tmp/lab-data"
peer_port = 19000
[discovery]
enabled = false
status_interval_seconds = 15
manual_peers = [{ address = "10.0.0.5", port = 7889, name = "lab-b" }]
[routing]
prefer = "local_only"
labels = ["profile:lab"]
[security]
pairing_code_ttl_seconds = 60
"""
    )
    settings = load_settings(
        config,
        environ={
            "NEOHIVE_PEER_PORT": "19001",
            "NEOHIVE_DATA_DIR": "/tmp/override",
        },
    )
    assert settings.name == "lab"
    assert settings.peer_port == 19001
    assert settings.data_dir == Path("/tmp/override")
    assert settings.discovery_enabled is False
    assert settings.status_interval_seconds == 15
    assert settings.manual_peers == (ManualPeer("10.0.0.5", 7889, "lab-b"),)
    assert settings.routing_prefer == "local_only"
    assert settings.labels == ("profile:lab",)
    assert settings.pairing_ttl_seconds == 60


def test_invalid_routing_preference(tmp_path: Path) -> None:
    config = tmp_path / "node.toml"
    config.write_text("[routing]\nprefer = \"fastest\"\n")
    with pytest.raises(ConfigError):
        load_settings(config, environ={})


def test_invalid_port(tmp_path: Path) -> None:
    config = tmp_path / "node.toml"
    config.write_text("[node]\npeer_port = 70000\n")
    with pytest.raises(ConfigError):
        load_settings(config, environ={})


def test_missing_file_uses_defaults(tmp_path: Path) -> None:
    settings = load_settings(tmp_path / "absent.toml", environ={})
    assert settings.peer_port == 7889
    assert settings.admin_host == "127.0.0.1"
