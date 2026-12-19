"""HTTP client for talking to another neohive node over pinned TLS."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import socket
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from multi_neo.identity import display_fingerprint, normalize_fingerprint

PEER_API_PREFIX = "/peer/v1"


class PeerError(RuntimeError):
    """Base class for failures talking to a peer."""

    def __init__(self, message: str, *, status_code: int | None = None, code: str = ""):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class PeerUnreachable(PeerError):
    """The peer could not be reached or did not complete TLS."""


class PeerRejected(PeerError):
    """The peer answered with an authentication or request error."""


def peer_base_url(address: str, port: int) -> str:
    """Build an HTTPS origin, bracketing IPv6 literals."""
    host = address.strip()
    try:
        parsed = ipaddress.ip_address(host)
        host = f"[{host}]" if parsed.version == 6 else host
    except ValueError:
        pass
    return f"https://{host}:{int(port)}"


def certificate_fingerprint(certificate_pem: str) -> str:
    """SHA-256 of a PEM certificate's DER encoding."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    certificate = x509.load_pem_x509_certificate(certificate_pem.encode())
    return hashlib.sha256(
        certificate.public_bytes(serialization.Encoding.DER)
    ).hexdigest()


def fetch_peer_certificate(
    host: str, port: int, timeout: float = 5.0
) -> tuple[str, str]:
    """Connect without verification once and return (fingerprint, PEM).

    The caller compares the fingerprint with an out-of-band value before
    trusting the certificate for the actual request.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with (
            socket.create_connection((host, int(port)), timeout=timeout) as raw,
            context.wrap_socket(raw, server_hostname=host) as tls,
        ):
            der = tls.getpeercert(binary_form=True)
    except (OSError, ssl.SSLError) as exc:
        raise PeerUnreachable(f"cannot connect to {host}:{port}: {exc}") from exc
    if not der:
        raise PeerUnreachable(f"{host}:{port} did not present a TLS certificate")
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    certificate = x509.load_der_x509_certificate(der)
    pem = certificate.public_bytes(serialization.Encoding.PEM).decode()
    return hashlib.sha256(der).hexdigest(), pem


def pinned_ssl_context(certificate_pem: str) -> ssl.SSLContext:
    """Trust exactly one certificate, ignoring hostname matching.

    Peer addresses may change while node identity must not; the certificate
    itself is the identity, so DNS/IP names are deliberately not checked.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=certificate_pem)
    return context


class PeerClient:
    """Small async HTTP client used by pairing, status and routing.

    Tests inject an ``httpx.AsyncBaseTransport`` that maps peer origins to
    in-process ASGI applications; production always uses pinned TLS.
    """

    def __init__(
        self,
        timeout: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.timeout = timeout
        self.transport = transport

    async def _certificate(
        self, base_url: str, certificate_pem: str | None, expected_fingerprint: str | None
    ) -> str | None:
        if self.transport is not None:
            return certificate_pem
        if expected_fingerprint:
            expected_fingerprint = normalize_fingerprint(expected_fingerprint)
        if certificate_pem:
            if expected_fingerprint and certificate_fingerprint(certificate_pem) != expected_fingerprint:
                raise PeerUnreachable(
                    "the stored peer certificate does not match the expected fingerprint"
                )
            return certificate_pem
        if not expected_fingerprint:
            raise PeerUnreachable(
                "an expected fingerprint is required before trusting a new peer"
            )
        from urllib.parse import urlsplit

        parsed = urlsplit(base_url)
        fingerprint, pem = await asyncio.to_thread(
            fetch_peer_certificate,
            parsed.hostname or "",
            parsed.port or 443,
            self.timeout,
        )
        if fingerprint != expected_fingerprint:
            # A legacy node presents a leaf signed by its original identity.
            # Fetch only public metadata over this leaf-pinned connection.
            # Never send a pairing code until the chain and original pin agree.
            from cryptography import x509
            from cryptography.exceptions import InvalidSignature
            from cryptography.hazmat.primitives.serialization import Encoding

            leaf = x509.load_pem_x509_certificate(pem.encode())
            if leaf.subject != leaf.issuer:
                context = pinned_ssl_context(pem)
                context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
                try:
                    async with httpx.AsyncClient(
                        verify=context, trust_env=False, timeout=self.timeout
                    ) as client:
                        response = await client.get(base_url + "/peer/v1/identity")
                        response.raise_for_status()
                        anchor = x509.load_pem_x509_certificate(response.json()["certificate"].encode())
                    leaf.verify_directly_issued_by(anchor)
                    canonical = anchor.public_bytes(Encoding.PEM).decode()
                    if certificate_fingerprint(canonical) == expected_fingerprint:
                        return canonical
                except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, InvalidSignature) as exc:
                    raise PeerUnreachable("could not verify gateway certificate chain") from exc
            raise PeerUnreachable(
                "peer certificate fingerprint does not match the expected value: "
                f"got {display_fingerprint(fingerprint)}"
            )
        return pem

    @asynccontextmanager
    async def client(
        self,
        base_url: str,
        *,
        certificate_pem: str | None = None,
        expected_fingerprint: str | None = None,
    ) -> AsyncIterator[httpx.AsyncClient]:
        if self.transport is not None:
            async with httpx.AsyncClient(
                transport=self.transport,
                base_url=base_url,
                timeout=self.timeout,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                yield client
            return
        certificate = await self._certificate(
            base_url, certificate_pem, expected_fingerprint
        )
        assert certificate is not None
        async with httpx.AsyncClient(
            verify=pinned_ssl_context(certificate),
            base_url=base_url,
            timeout=self.timeout,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            yield client

    async def request(
        self,
        base_url: str,
        method: str,
        path: str,
        *,
        json: Any = None,
        headers: dict[str, str] | None = None,
        certificate_pem: str | None = None,
        expected_fingerprint: str | None = None,
    ) -> httpx.Response:
        try:
            async with self.client(
                base_url,
                certificate_pem=certificate_pem,
                expected_fingerprint=expected_fingerprint,
            ) as client:
                response = await client.request(method, path, json=json, headers=headers)
        except httpx.HTTPError as exc:
            raise PeerUnreachable(f"peer request failed: {exc}") from exc
        if response.status_code >= 400:
            message = response.text
            code = ""
            try:
                payload = response.json()
                if isinstance(payload, dict):
                    message = str(payload.get("message") or payload.get("detail") or message)
                    code = str(payload.get("code") or "")
            except ValueError:
                pass
            raise PeerRejected(
                f"peer returned HTTP {response.status_code}: {message}",
                status_code=response.status_code,
                code=code,
            )
        return response

    # Convenience wrappers ------------------------------------------------
    async def identity(
        self,
        base_url: str,
        *,
        certificate_pem: str | None = None,
        expected_fingerprint: str | None = None,
    ) -> dict[str, Any]:
        response = await self.request(
            base_url,
            "GET",
            f"{PEER_API_PREFIX}/identity",
            certificate_pem=certificate_pem,
            expected_fingerprint=expected_fingerprint,
        )
        return response.json()

    async def pair(
        self,
        base_url: str,
        payload: dict[str, Any],
        *,
        expected_fingerprint: str,
    ) -> dict[str, Any]:
        response = await self.request(
            base_url,
            "POST",
            f"{PEER_API_PREFIX}/pair",
            json=payload,
            expected_fingerprint=expected_fingerprint,
        )
        return response.json()

    async def confirm_pair(
        self,
        base_url: str,
        payload: dict[str, Any],
        *,
        token: str,
        certificate_pem: str,
    ) -> dict[str, Any]:
        response = await self.request(
            base_url,
            "POST",
            f"{PEER_API_PREFIX}/pair/confirm",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            certificate_pem=certificate_pem,
        )
        return response.json()

    async def get_status(
        self, base_url: str, *, token: str, certificate_pem: str
    ) -> dict[str, Any]:
        response = await self.request(
            base_url,
            "GET",
            f"{PEER_API_PREFIX}/status",
            headers={"Authorization": f"Bearer {token}"},
            certificate_pem=certificate_pem,
        )
        return response.json()

    async def report_status(
        self, base_url: str, payload: dict[str, Any], *, token: str, certificate_pem: str
    ) -> dict[str, Any]:
        response = await self.request(
            base_url,
            "POST",
            f"{PEER_API_PREFIX}/status",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            certificate_pem=certificate_pem,
        )
        return response.json()

    async def request_connection(
        self,
        base_url: str,
        payload: dict[str, Any],
        *,
        token: str,
        certificate_pem: str,
    ) -> dict[str, Any]:
        response = await self.request(
            base_url,
            "POST",
            f"{PEER_API_PREFIX}/connections",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            certificate_pem=certificate_pem,
            )
        return response.json()
