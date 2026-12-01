"""Who is calling: an account from the Cloudflare Access login, or this Mac itself.

Through the tunnel every request carries Cloudflare's signed login token
(`Cf-Access-Jwt-Assertion`). It is checked against the team's public keys and the app's AUD tag,
and its email is the account. A request with no Cloudflare header comes from this Mac's own
browser (the app only listens on 127.0.0.1) and acts as the owner.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import structlog

from tutor.config import Settings
from tutor.errors import Forbidden
from tutor.learner.models import Profile

log = structlog.get_logger(__name__)
JWT_HEADER = "cf-access-jwt-assertion"
CF_HEADERS = (JWT_HEADER, "cf-access-authenticated-user-email", "cf-connecting-ip", "cf-ray")
LOGOUT_URL = "/cdn-cgi/access/logout"


@dataclass(frozen=True, slots=True)
class Account:
    email: str | None  # None: this Mac, with no owner email configured
    local: bool  # opened on this Mac itself, not through Cloudflare

    @property
    def key(self) -> str:
        """One live lesson at a time per key."""
        return self.email or "local"


def is_admin(account: Account, admin_emails: tuple[str, ...]) -> bool:
    email = (account.email or "").lower()
    return bool(email) and email in {e.strip().lower() for e in admin_emails}


def owns(account: Account, profile: Profile, owner_email: str | None) -> bool:
    """A profile belongs to the account that made it; one made before accounts existed belongs
    to the owner. This Mac's own page, with no owner configured, sees every profile."""
    if account.local and account.email is None:
        return True
    holder = (profile.owner_email or owner_email or "").lower()
    return bool(holder) and holder == (account.email or "").lower()


class AccessVerifier:
    """Checks Cloudflare Access login tokens (RS256, the team's keys, cached)."""

    def __init__(self, team_domain: str, aud: str) -> None:
        import jwt

        self._issuer = f"https://{team_domain}"
        self._aud = aud
        self._keys = jwt.PyJWKClient(f"{self._issuer}/cdn-cgi/access/certs", lifespan=3600)

    def _email(self, token: str) -> str:
        import jwt

        key = self._keys.get_signing_key_from_jwt(token).key
        claims: dict[str, Any] = jwt.decode(
            token, key, algorithms=["RS256"], audience=self._aud, issuer=self._issuer
        )
        email = str(claims.get("email") or "").strip().lower()
        if not email:
            raise ValueError("no email in the login token")
        return email

    async def email(self, token: str) -> str:
        return await asyncio.to_thread(self._email, token)


async def resolve(
    headers: Mapping[str, str], settings: Settings, verifier: AccessVerifier | None
) -> Account:
    """The account behind a request or WebSocket handshake; Forbidden when it cannot be told."""
    owner = (settings.owner_email or "").strip().lower() or None
    if not any(h in headers for h in CF_HEADERS):
        return Account(owner, local=True)
    token = headers.get(JWT_HEADER)
    if verifier is None or not token:
        raise Forbidden("a Cloudflare request without a login that can be checked")
    try:
        return Account(await verifier.email(token), local=False)
    except Exception as exc:  # expired, wrong audience, bad signature, keys unreachable
        log.warning("auth.bad_login", detail=str(exc)[:120])
        raise Forbidden("bad Cloudflare login") from exc
