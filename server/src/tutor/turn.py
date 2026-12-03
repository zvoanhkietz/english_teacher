"""A relay for the direct path when the learner is not at home: Cloudflare Realtime TURN.

A device outside the home network cannot reach this Mac directly without learning its public
address, and that address is exactly what the Cloudflare tunnel hides. So both sides meet on a
TURN relay instead: the device only ever sees the relay's address (direct_link.py keeps every
other public address out of the descriptions).

Credentials are short-lived and made on this Mac from the TURN key (`TUTOR_TURN_KEY_ID`,
`TUTOR_TURN_KEY_TOKEN`; the key itself never leaves the Mac). They go only to a device that has
passed Cloudflare Access and the app's token, and live `TUTOR_TURN_TTL_S` at most: anyone holding
them could relay traffic through the account until then. One set is shared by the connections
of the next half TTL, so Cloudflare is asked at most twice per TTL.

Without a key nothing changes: the direct path works on the home network only, as before.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
import structlog

log = structlog.get_logger(__name__)

CLOUDFLARE_URL = (
    "https://rtc.live.cloudflare.com/v1/turn/keys/{key}/credentials/generate-ice-servers"
)
TIMEOUT_S = 5.0


@dataclass(frozen=True, slots=True)
class IceServer:
    urls: tuple[str, ...]
    username: str | None = None
    credential: str | None = None


class TurnSource(Protocol):
    async def ice_servers(self) -> tuple[IceServer, ...]: ...


class NoTurn:
    """No relay configured: the direct path stays on the home network."""

    async def ice_servers(self) -> tuple[IceServer, ...]:
        return ()


def _blocked(url: str) -> bool:
    """Browsers refuse port 53; a STUN url is already given separately."""
    host = url.split("?", 1)[0]
    return host.endswith(":53") or not url.startswith(("turn:", "turns:"))


def parse_ice(payload: Any) -> tuple[IceServer, ...]:
    """Cloudflare's answer (`{"iceServers": {...} | [...]}`) as TURN servers only."""
    raw = payload.get("iceServers") if isinstance(payload, dict) else None
    entries = raw if isinstance(raw, list) else [raw] if isinstance(raw, dict) else []
    out: list[IceServer] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        urls = entry.get("urls")
        listed = [urls] if isinstance(urls, str) else urls if isinstance(urls, list) else []
        kept = tuple(u for u in listed if isinstance(u, str) and not _blocked(u))
        if kept:
            out.append(IceServer(kept, entry.get("username"), entry.get("credential")))
    return tuple(out)


def for_this_mac(servers: tuple[IceServer, ...]) -> tuple[IceServer, ...]:
    """The same servers with UDP first: this Mac's WebRTC library uses only the first TURN url."""

    def rank(url: str) -> int:
        return 0 if url.startswith("turn:") and "transport=udp" in url else 1

    return tuple(
        IceServer(tuple(sorted(s.urls, key=rank)), s.username, s.credential) for s in servers
    )


class CloudflareTurn:
    def __init__(
        self,
        key_id: str,
        token: str,
        ttl_s: int = 3600,
        post: Callable[[str, dict[str, str], dict[str, Any]], Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._url = CLOUDFLARE_URL.format(key=key_id)
        self._token = token
        self._ttl_s = ttl_s
        self._post = post
        self._clock = clock
        self._servers: tuple[IceServer, ...] = ()
        self._made_at: float | None = None
        self._lock = asyncio.Lock()

    async def ice_servers(self) -> tuple[IceServer, ...]:
        async with self._lock:
            fresh = self._made_at is not None and self._clock() - self._made_at < self._ttl_s / 2
            if fresh:
                return self._servers
            try:
                payload = await self._ask()
                servers = parse_ice(payload)
                if not servers:
                    raise ValueError("no TURN server in the answer")
            except Exception as exc:  # no relay this time: the home network still works
                log.warning("turn.unavailable", detail=str(exc)[:120])
                return ()  # never hand out credentials that may have expired
            self._servers, self._made_at = servers, self._clock()
            log.info("turn.credentials", servers=len(servers), ttl_s=self._ttl_s)
            return servers

    async def _ask(self) -> Any:
        headers = {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}
        body = {"ttl": self._ttl_s}
        if self._post is not None:
            return await self._post(self._url, headers, body)
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            answer = await client.post(self._url, headers=headers, json=body)
            answer.raise_for_status()
            return answer.json()
