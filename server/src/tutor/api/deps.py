"""Who may call the REST API: this app's own page (Host check + per-run token), and then only
for the profiles of the caller's account (api/accounts.py)."""

from __future__ import annotations

import re
import secrets
from typing import cast

import structlog
from fastapi import Request

from tutor.api.accounts import Account, is_admin, owns, resolve
from tutor.config import ALLOWED_HOSTS, Settings
from tutor.errors import Forbidden, NotFoundError
from tutor.learner.service import LearnerService

log = structlog.get_logger(__name__)
TOKEN_HEADER = "x-tutor-token"
# what an admin may do with a profile of another account: look, never change (support view)
READ_METHODS = frozenset({"GET", "HEAD"})
ID_SHAPE = re.compile(r"[A-Za-z0-9_-]{1,64}")  # as the routes' Id


def same_token(given: str, expected: str) -> bool:
    """Constant-time comparison (as bytes: compare_digest rejects non-ASCII strings)."""
    return secrets.compare_digest(given.encode(), expected.encode())


async def require_local(request: Request) -> None:
    host = (request.headers.get("host") or "").split(":")[0]
    token = request.headers.get(TOKEN_HEADER) or ""
    expected = str(request.app.state.token)
    if host not in ALLOWED_HOSTS or not same_token(token, expected):
        raise Forbidden("bad host or token")
    settings: Settings = request.app.state.settings
    account = await resolve(request.headers, settings, request.app.state.verifier)
    request.state.account = account
    await _check_owner(request, account, settings)


async def _check_owner(request: Request, account: Account, settings: Settings) -> None:
    """A profile or lesson of another account answers as if it did not exist; except to an
    admin who only reads it (to help that learner), which is written to the log."""
    service = learner_service(request)
    # an id of the wrong shape is left to the route's own validation (422)
    ids = {k: str(v) for k, v in request.path_params.items() if ID_SHAPE.fullmatch(str(v))}
    profile_id = ids.get("profile_id")
    lesson_id = ids.get("lesson_id")
    if lesson_id is not None:
        lesson = await service.lessons.find_by_id(str(lesson_id))
        profile_id = lesson.profile_id if lesson else None
        if profile_id is None:
            raise NotFoundError(f"lesson {str(lesson_id)[:12]}")
    if profile_id is None:
        return
    profile = await service.profiles.find_by_id(str(profile_id))
    if profile is not None and owns(account, profile, settings.owner_email):
        return
    if profile is not None and support_view(request, account, settings):
        log.info(
            "admin.support_view",
            admin=account.email,
            profile=profile.id,
            method=request.method,
            path=request.url.path,
        )
        return
    raise NotFoundError(f"profile {str(profile_id)[:12]}")


def support_view(request: Request, account: Account, settings: Settings) -> bool:
    """An admin reading a profile that is not theirs. Any change (a lesson, a mission, a
    setting, money) stays with the profile's own account."""
    return request.method in READ_METHODS and is_admin(account, settings.admin_emails)


def account_of(request: Request) -> Account:
    return cast(Account, request.state.account)


def learner_service(request: Request) -> LearnerService:
    return cast(LearnerService, request.app.state.learner)
