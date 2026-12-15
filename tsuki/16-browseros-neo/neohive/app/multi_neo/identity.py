"""Persistent node identity and its self-signed TLS material."""

from __future__ import annotations

import hashlib
import ipaddress
import os
import re
import secrets
import socket
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from multi_neo.config import Settings

NODE_ID_BYTES = 16
CERT_VALID_DAYS = 3650


class IdentityError(RuntimeError):
    """Raised when node identity material is missing, invalid or inconsistent."""


def display_fingerprint(fingerprint: str) -> str:
    """Format a hex SHA-256 fingerprint as colon-separated uppercase pairs."""
    compact = fingerprint.replace(":", "").lower()
    return ":".join(compact[index : index + 2] for index in range(0, len(compact), 2)).upper()


def normalize_fingerprint(fingerprint: str) -> str:
    """Accept ``sha256:``, colon or plain hex fingerprints and return lowercase hex."""
    value = fingerprint.strip().lower()
    value = value.removeprefix("sha256:")
    value = value.replace(":", "").replace(" ", "")
    if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
        raise IdentityError("fingerprint must be a SHA-256 hex digest")
    return value


def local_addresses() -> list[str]:
    """Best-effort list of this host's non-loopback addresses for certificate SANs."""
    addresses: set[str] = set()
    hostname = socket.gethostname()
    try:
        infos = socket.getaddrinfo(hostname, None)
    except OSError:
        infos = []
    for info in infos:
        raw = info[4][0]
        try:
            address = ipaddress.ip_address(raw.split("%", 1)[0])
        except ValueError:
            continue
        if not address.is_loopback and not address.is_link_local:
            addresses.add(str(address))
    # The getaddrinfo answer can miss the primary interface; a UDP connect does
    # not send packets but makes the kernel choose a source address.
    for family, target in ((socket.AF_INET, "192.0.2.1"), (socket.AF_INET6, "2001:db8::1")):
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as probe:
                probe.connect((target, 9))
                raw = probe.getsockname()[0]
                address = ipaddress.ip_address(raw.split("%", 1)[0])
                if not address.is_loopback and not address.is_link_local:
                    addresses.add(str(address))
        except OSError:
            continue
    return sorted(addresses)


def _write_private(path: Path, data: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _read_node_id(path: Path) -> str:
    try:
        node_id = path.read_text().strip()
    except OSError as exc:
        raise IdentityError(f"cannot read node id from {path}: {exc}") from exc
    if len(node_id) != NODE_ID_BYTES * 2 or any(
        char not in "0123456789abcdef" for char in node_id
    ):
        raise IdentityError(f"node id in {path} is invalid")
    return node_id


def _create_node_id(path: Path) -> str:
    node_id = secrets.token_hex(NODE_ID_BYTES)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return _read_node_id(path)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(node_id + "\n")
    return node_id


def _load_certificate(cert_path: Path) -> x509.Certificate:
    try:
        return x509.load_pem_x509_certificate(cert_path.read_bytes())
    except (OSError, ValueError) as exc:
        raise IdentityError(f"cannot read TLS certificate {cert_path}: {exc}") from exc


def _certificate_fingerprint(certificate: x509.Certificate) -> str:
    return hashlib.sha256(
        certificate.public_bytes(serialization.Encoding.DER)
    ).hexdigest()


def _certificate_matches_key(certificate: x509.Certificate, key_path: Path) -> bool:
    try:
        private_key = serialization.load_pem_private_key(
            key_path.read_bytes(), password=None
        )
    except (OSError, ValueError) as exc:
        raise IdentityError(f"cannot read TLS private key {key_path}: {exc}") from exc
    public_der = certificate.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    private_der = private_key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return public_der == private_der


def _extra_tls_names() -> list[x509.GeneralName]:
    """Parse externally reachable names only at first certificate issuance."""
    entries: list[x509.GeneralName] = []
    for value in os.environ.get("NEOHIVE_TLS_NAMES", "").split(","):
        name = value.strip()
        if not name:
            continue
        try:
            address = ipaddress.ip_address(name)
        except ValueError:
            dns = name.removesuffix(".").lower()
            if (
                len(dns) > 253
                or re.fullmatch(r"[0-9.]+", dns)
                or not all(
                    re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                    for label in dns.split(".")
                )
            ):
                raise IdentityError(
                    "NEOHIVE_TLS_NAMES requires comma-separated DNS names or IP addresses"
                ) from None
            entries.append(x509.DNSName(dns))
        else:
            if "%" in name:
                raise IdentityError("NEOHIVE_TLS_NAMES does not accept scoped IPv6 addresses")
            entries.append(x509.IPAddress(address))
    return entries


def _create_certificate(
    node_id: str, key_path: Path, cert_path: Path, *, issuer_dir: Path | None = None
) -> x509.Certificate:
    private_key = ec.generate_private_key(ec.SECP256R1())
    subject = issuer = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, f"neohive-{node_id[:12]}")]
    )
    signer = private_key
    if issuer_dir:
        issuer = _load_certificate(issuer_dir / "cert.pem").subject
        signer = serialization.load_pem_private_key((issuer_dir / "key.pem").read_bytes(), None)
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "neohive-gateway")])
    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
        x509.IPAddress(ipaddress.ip_address("::1")),
    ]
    hostname = socket.gethostname()
    if hostname:
        san_entries.append(x509.DNSName(hostname))
    for address in local_addresses():
        san_entries.append(x509.IPAddress(ipaddress.ip_address(address)))
    san_entries.extend(_extra_tls_names())
    san_entries = list(dict.fromkeys(san_entries))
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=CERT_VALID_DAYS))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(private_key.public_key()), False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), False)
        .sign(signer, hashes.SHA256())
    )
    key_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    _write_private(key_path, key_pem)
    _write_private(cert_path, certificate.public_bytes(serialization.Encoding.PEM))
    return certificate


@dataclass(frozen=True)
class NodeIdentity:
    """Stable node ID plus the TLS certificate that represents it on the LAN."""

    node_id: str
    cert_path: Path
    key_path: Path
    fingerprint: str

    @property
    def short_id(self) -> str:
        return self.node_id[:12]

    @property
    def display_fingerprint(self) -> str:
        return display_fingerprint(self.fingerprint)

    @classmethod
    def load_or_create(cls, settings: Settings) -> NodeIdentity:
        settings.ensure_directories()
        id_path = settings.identity_dir / "node_id"
        if id_path.exists():
            node_id = _read_node_id(id_path)
        else:
            node_id = _create_node_id(id_path)

        if settings.cert_path.exists() != settings.key_path.exists():
            raise IdentityError(
                "TLS certificate and key must either both exist or both be absent"
            )
        if settings.cert_path.exists():
            certificate = _load_certificate(settings.cert_path)
            if not _certificate_matches_key(certificate, settings.key_path):
                raise IdentityError("TLS certificate does not match its private key")
        else:
            certificate = _create_certificate(
                node_id, settings.key_path, settings.cert_path
            )
        settings.key_path.chmod(0o600)
        return cls(
            node_id=node_id,
            cert_path=settings.cert_path,
            key_path=settings.key_path,
            fingerprint=_certificate_fingerprint(certificate),
        )

def gateway_tls(settings: Settings) -> tuple[Path, Path]:
    """Keep legacy CA identities intact and serve a dedicated HTTPS leaf."""
    identity = NodeIdentity.load_or_create(settings)
    anchor = _load_certificate(identity.cert_path)
    if not anchor.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
        return identity.cert_path, identity.key_path
    cert = settings.tls_dir / "gateway.pem"
    key = settings.tls_dir / "gateway-key.pem"
    if not (cert.exists() and key.exists()):
        _create_certificate(identity.node_id, key, cert, issuer_dir=settings.tls_dir)
    leaf = _load_certificate(cert)
    leaf.verify_directly_issued_by(anchor)
    if not _certificate_matches_key(leaf, key):
        raise IdentityError("gateway key and certificate do not match")
    return cert, key
