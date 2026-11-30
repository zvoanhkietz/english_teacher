"""Who may call the REST API: only this Mac's own browser page (Host check + per-run token)."""

from __future__ import annotations

import secrets
from typing import cast

from fastapi import Request

from tutor.config import ALLOWED_HOSTS
from tutor.errors import Forbidden
from tutor.learner.service import LearnerService

TOKEN_HEADER = "x-tutor-token"


def same_token(given: str, expected: str) -> bool:
    """Constant-time comparison (as bytes: compare_digest rejects non-ASCII strings)."""
    return secrets.compare_digest(given.encode(), expected.encode())


def require_local(request: Request) -> None:
    host = (request.headers.get("host") or "").split(":")[0]
    token = request.headers.get(TOKEN_HEADER) or ""
    expected = str(request.app.state.token)
    if host not in ALLOWED_HOSTS or not same_token(token, expected):
        raise Forbidden("bad host or token")


def learner_service(request: Request) -> LearnerService:
    return cast(LearnerService, request.app.state.learner)
