"""Readiness checks for the local BrowserOS neo service."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import httpx

from multi_neo.config import Settings

READY_TIMEOUT_SECONDS = 2.0


@dataclass(frozen=True)
class Readiness:
    ready: bool
    status: str
    detail: str = ""
    checked_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, object]:
        return {
            "ready": self.ready,
            "status": self.status,
            "detail": self.detail,
            "checked_at": self.checked_at,
        }


class NeoService:
    """Talks to the Neo MCP proxy over loopback only."""

    def __init__(self, settings: Settings):
        self.settings = settings

    async def readiness(self) -> Readiness:
        try:
            async with httpx.AsyncClient(
                timeout=READY_TIMEOUT_SECONDS,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                response = await client.get(self.settings.neo_ready_url)
        except httpx.HTTPError as exc:
            return Readiness(False, "unreachable", str(exc))
        try:
            report = response.json()
            browser = report.get("browser", {})
            connected = browser.get("connected")
        except (ValueError, AttributeError):
            return Readiness(
                False, "unrecognized", "the readiness endpoint returned unexpected data"
            )
        if response.status_code == 200 and report.get("status") == "ok" and connected is True:
            return Readiness(True, "ready", "")
        if response.status_code == 503 and connected is False:
            return Readiness(False, "browser_disconnected", "Neo cannot reach its browser")
        return Readiness(
            False,
            "unexpected",
            f"readiness returned HTTP {response.status_code}",
        )

    @property
    def mcp_url(self) -> str:
        return self.settings.neo_mcp_url
