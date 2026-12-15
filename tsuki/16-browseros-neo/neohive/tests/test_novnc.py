"""noVNC htpasswd generation and APR1 compatibility."""

from __future__ import annotations

import pytest

from multi_neo.node.novnc import NovncAuth, apr1_hash


@pytest.mark.parametrize(
    ("password", "salt", "expected"),
    [
        ("secret", "abc12345", "$apr1$abc12345$/mlc75ojIlVbhY7wisKii0"),
        ("another-password", "Neohive1", "$apr1$Neohive1$zbkbTv3NV9L.6BMwle.SU/"),
    ],
)
def test_apr1_matches_openssl(password: str, salt: str, expected: str) -> None:
    assert apr1_hash(password, salt) == expected


def test_password_files(settings) -> None:
    auth = NovncAuth(settings)
    auth.set_password("a-long-enough-password")
    assert settings.novnc_password_path.read_text().strip() == "a-long-enough-password"
    assert oct(settings.novnc_password_path.stat().st_mode & 0o777) == "0o600"
    line = settings.htpasswd_path.read_text().strip()
    assert line.startswith(f"{settings.novnc_username}:$apr1$")
    assert settings.htpasswd_path.stat().st_mode & 0o777 in (0o640, 0o644)
    with pytest.raises(ValueError):
        auth.set_password("short")


def test_ensure_password_regenerates_ephemeral_htpasswd(settings) -> None:
    auth = NovncAuth(settings)
    password = auth.ensure_password()
    assert settings.htpasswd_path.exists()
    settings.htpasswd_path.unlink()
    assert auth.ensure_password() == password
    assert settings.htpasswd_path.exists()
