"""Two-way pairing between nodes that already share a one-time code."""

from __future__ import annotations

from typing import Any

from multi_neo.auth.service import (
    AuthService,
    BadRequest,
    ConflictError,
    Forbidden,
    InvalidCredential,
)
from multi_neo.auth.tokens import PEER_PERMISSIONS, parse_token
from multi_neo.config import Settings
from multi_neo.identity import (
    NodeIdentity,
    display_fingerprint,
    normalize_fingerprint,
)
from multi_neo.node.peers import (
    PeerClient,
    PeerError,
    PeerRejected,
    peer_base_url,
)

PROTOCOL_VERSION = 1


def _require(payload: dict[str, Any], key: str, expected: type | None = None) -> Any:
    value = payload.get(key)
    if value is None or value == "":
        raise BadRequest(f"pairing payload is missing {key}")
    if expected is not None and not isinstance(value, expected):
        raise BadRequest(f"pairing payload field {key} has the wrong type")
    return value


class PairingService:
    """Implements the initiator and responder halves of node pairing."""

    def __init__(
        self,
        auth: AuthService,
        identity: NodeIdentity,
        settings: Settings,
        peer_client: PeerClient,
    ):
        self.auth = auth
        self.identity = identity
        self.settings = settings
        self.peer_client = peer_client

    def _identity_payload(self) -> dict[str, Any]:
        try:
            certificate = self.identity.cert_path.read_text()
        except OSError as exc:
            raise RuntimeError(f"cannot read own TLS certificate: {exc}") from exc
        return {
            "node_id": self.identity.node_id,
            "name": self.settings.name,
            "fingerprint": self.identity.fingerprint,
            "certificate": certificate,
            "protocol_version": PROTOCOL_VERSION,
        }

    async def pair(
        self,
        address: str,
        port: int,
        fingerprint: str,
        pairing_code: str,
        *,
        name: str = "",
    ) -> dict[str, Any]:
        """Initiate pairing with a peer after the administrator verified its fingerprint."""
        expected = normalize_fingerprint(fingerprint)
        base_url = peer_base_url(address, port)
        remote = await self.peer_client.identity(
            base_url, expected_fingerprint=expected
        )
        self._check_identity(remote, expected)
        peer_node_id = str(remote["node_id"])
        if peer_node_id == self.identity.node_id:
            raise ConflictError("a node cannot pair with itself; copied node data?")
        peer_name = str(remote.get("name") or name or peer_node_id[:12])
        certificate = str(remote.get("certificate") or "")
        if not certificate:
            raise PeerRejected("peer did not provide its TLS certificate")

        response = await self.peer_client.pair(
            base_url,
            {
                "pairing_code": pairing_code,
                "node_id": self.identity.node_id,
                "name": self.settings.name,
                "fingerprint": self.identity.fingerprint,
                "certificate": self._identity_payload()["certificate"],
                "port": self.settings.peer_port,
                "protocol_version": PROTOCOL_VERSION,
            },
            expected_fingerprint=expected,
        )
        self._check_identity(response, expected)
        token = _require(response, "token", str)
        completion = _require(response, "completion", str)
        if parse_token(token).kind != "peer":
            raise PeerRejected("peer returned an invalid authorization token")

        self.auth.save_peer_certificate(peer_node_id, certificate)
        self.auth.upsert_peer(
            peer_node_id,
            name=peer_name,
            fingerprint=expected,
            address=address,
            port=port,
            source="paired",
        )
        self.auth.store_outbound_peer_token(
            peer_node_id,
            token,
            permissions=list(response.get("permissions") or PEER_PERMISSIONS),
            expires_at=response.get("expires_at"),
            origin="pairing",
        )

        inbound = self.auth.issue_inbound_peer_token(peer_node_id)
        try:
            await self.peer_client.confirm_pair(
                base_url,
                {
                    "node_id": self.identity.node_id,
                    "token": inbound.raw,
                    "token_id": inbound.token_id,
                    "completion": completion,
                },
                token=token,
                certificate_pem=certificate,
            )
        except PeerError as exc:
            raise PeerRejected(
                "pairing is partial: this node can reach the peer, but the reverse "
                f"direction was not confirmed ({exc.message}). Run status and pair again."
            ) from exc
        self.auth.mark_paired(peer_node_id)
        return {"peer": self.auth.get_peer(peer_node_id), "complete": True}

    def _check_identity(self, payload: dict[str, Any], expected: str) -> None:
        node_id = payload.get("node_id")
        fingerprint = payload.get("fingerprint")
        if not isinstance(node_id, str) or not node_id:
            raise PeerRejected("peer identity response has no node id")
        if not isinstance(fingerprint, str) or normalize_fingerprint(fingerprint) != expected:
            raise PeerRejected(
                "peer identity fingerprint does not match the expected value"
            )
        certificate = payload.get("certificate")
        if certificate:
            from multi_neo.node.peers import certificate_fingerprint

            try:
                actual = certificate_fingerprint(str(certificate))
            except ValueError as exc:
                raise PeerRejected("peer provided an invalid certificate") from exc
            if actual != expected:
                raise PeerRejected(
                    "peer certificate does not match the expected fingerprint"
                )

    # -- responder -------------------------------------------------------
    def handle_pair_request(
        self, payload: dict[str, Any], peer_address: str
    ) -> dict[str, Any]:
        """Redeem a pairing code and issue the first direction of trust."""
        if payload.get("protocol_version") != PROTOCOL_VERSION:
            raise BadRequest("unsupported pairing protocol version")
        pairing_code = _require(payload, "pairing_code", str)
        peer_node_id = _require(payload, "node_id", str)
        peer_name = str(payload.get("name") or peer_node_id[:12])
        peer_port = int(payload.get("port") or 7889)
        if peer_node_id == self.identity.node_id:
            raise ConflictError("a node cannot pair with itself; copied node data?")
        fingerprint = normalize_fingerprint(_require(payload, "fingerprint", str))
        certificate = _require(payload, "certificate", str)
        from multi_neo.node.peers import certificate_fingerprint

        if certificate_fingerprint(certificate) != fingerprint:
            raise BadRequest("peer certificate does not match its fingerprint")

        self.auth.consume_pairing_code(pairing_code, peer_node_id)
        self.auth.save_peer_certificate(peer_node_id, certificate)
        self.auth.upsert_peer(
            peer_node_id,
            name=peer_name,
            fingerprint=fingerprint,
            address=peer_address,
            port=peer_port,
            source="paired",
        )
        inbound = self.auth.issue_inbound_peer_token(peer_node_id)
        completion = self.auth.create_pairing_session(
            peer_node_id, inbound.token_id
        )
        result = self._identity_payload()
        result.update(
            {
                "token": inbound.raw,
                "token_id": inbound.token_id,
                "permissions": list(PEER_PERMISSIONS),
                "expires_at": None,
                "completion": completion,
            }
        )
        return result

    def handle_pair_confirm(
        self, payload: dict[str, Any], bearer_token: str | None
    ) -> dict[str, Any]:
        """Complete pairing by accepting the reverse-direction token."""
        _token_row, peer = self.auth.verify_inbound_peer_token(bearer_token)
        peer_node_id = _require(payload, "node_id", str)
        if peer_node_id != peer["node_id"]:
            raise Forbidden("pairing confirmation node does not match the token")
        completion = _require(payload, "completion", str)
        reverse_token = _require(payload, "token", str)
        reverse_token_id = _require(payload, "token_id", str)
        parsed = parse_token(reverse_token)
        if parsed.kind != "peer" or parsed.token_id != reverse_token_id:
            raise InvalidCredential("reverse-direction token is malformed")
        self.auth.complete_pairing_session(peer_node_id, completion)
        self.auth.store_outbound_peer_token(
            peer_node_id, reverse_token, origin="pairing"
        )
        self.auth.mark_paired(peer_node_id)
        return {"paired": True, "node_id": peer_node_id}

    def identity_payload(self) -> dict[str, Any]:
        payload = self._identity_payload()
        payload["display_fingerprint"] = display_fingerprint(self.identity.fingerprint)
        return payload
