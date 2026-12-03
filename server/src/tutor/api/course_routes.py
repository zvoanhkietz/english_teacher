"""Wallet and course endpoints."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from tutor.api.course_schemas import (
    CourseIn,
    CourseOut,
    ExtendIn,
    FreeTalkOut,
    Goal,
    QuoteOut,
    WalletEventOut,
    WalletOut,
)
from tutor.api.deps import account_of, require_local
from tutor.api.router import Id, Service
from tutor.api.schemas import MissionOut, ok
from tutor.errors import NotFoundError, ValidationFailed
from tutor.learner import tuition as tu

router = APIRouter(prefix="/api", dependencies=[Depends(require_local)])
MAX_EVENTS = 50


@router.get("/profiles/{profile_id}/wallet")
async def wallet(
    profile_id: Id,
    service: Service,
    limit: Annotated[int, Query(ge=1, le=MAX_EVENTS)] = 20,
    before: Annotated[int | None, Query(ge=1)] = None,
) -> dict[str, Any]:
    """The balance and its ledger, newest first; `before` (an event id) loads older ones."""
    await service.get_profile(profile_id)
    courses = service.require_courses()
    events = await courses.wallet_events(profile_id, limit + 1, before)
    out = WalletOut(
        balance=await courses.balance(profile_id),
        events=tuple(WalletEventOut.of(e) for e in events[:limit]),
        more=len(events) > limit,
    )
    return ok(out)


@router.get("/profiles/{profile_id}/course/quote")
async def quote(
    profile_id: Id,
    service: Service,
    goal: Goal,
    months: Annotated[int, Query(ge=1, le=12)],
    days: Annotated[int, Query(ge=3, le=7)] = 5,
) -> dict[str, Any]:
    """What a course would cost, before paying for it."""
    profile = await service.get_profile(profile_id)
    return ok(QuoteOut.of(await service.require_courses().quote(profile, goal, months, days)))


@router.get("/profiles/{profile_id}/course")
async def course(profile_id: Id, service: Service) -> dict[str, Any]:
    """The running course, and every course before it with its statement."""
    profile = await service.get_profile(profile_id)
    courses = service.require_courses()
    now = await courses.view(profile)
    past = [s for s in await courses.history(profile_id) if s.statement is not None]
    data = {
        "current": CourseOut.running(now).model_dump(by_alias=True) if now else None,
        "history": [CourseOut.settled(s).model_dump(by_alias=True) for s in past],
    }
    return {"success": True, "data": data, "error": None, "meta": None}


@router.post("/profiles/{profile_id}/course", status_code=201)
async def start_course(profile_id: Id, body: CourseIn, service: Service) -> dict[str, Any]:
    profile = await service.get_profile(profile_id)
    courses = service.require_courses()
    await courses.start(profile, body.goal_cefr, body.months, body.days_per_week)
    view = await courses.view(await service.get_profile(profile_id))
    assert view is not None
    return ok(CourseOut.running(view))


@router.post("/profiles/{profile_id}/course/extend")
async def extend_course(profile_id: Id, body: ExtendIn, service: Service) -> dict[str, Any]:
    """Give the course more time: `days`, or a new last day `until` (at most a month more)."""
    from datetime import timedelta

    profile = await service.get_profile(profile_id)
    courses = service.require_courses()
    current = await courses.view(profile)
    if current is None:
        raise ValidationFailed("no course is running")
    if (body.days is None) == (body.until is None):
        raise ValidationFailed("give days or until")
    end = current.course.ends_on
    until = body.until or end + timedelta(days=body.days or 0)
    await courses.extend(profile, until)
    view = await courses.view(profile)
    assert view is not None
    return ok(CourseOut.running(view))


@router.post("/profiles/{profile_id}/course/exam", status_code=201)
async def course_exam(profile_id: Id, service: Service) -> dict[str, Any]:
    """Open the final exam as a mission to start a lesson with."""
    profile = await service.get_profile(profile_id)
    return ok(MissionOut.of(await service.require_courses().open_exam(profile)))


@router.post("/profiles/{profile_id}/course/abandon")
async def abandon_course(profile_id: Id, service: Service) -> dict[str, Any]:
    """Give the course up: it is settled now and nothing is refunded."""
    profile = await service.get_profile(profile_id)
    return ok(CourseOut.settled(await service.require_courses().abandon(profile)))


@router.post("/profiles/{profile_id}/free-talk/extra", status_code=201)
async def buy_free_talk(profile_id: Id, service: Service) -> dict[str, Any]:
    """Buy more free talk for today from the wallet (learner/free_talk.py)."""
    profile = await service.get_profile(profile_id)
    return ok(FreeTalkOut.of(await service.require_access().buy_free_talk(profile)))


@router.get("/stats/ai-cost")
async def ai_cost(
    request: Request, service: Service, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> dict[str, Any]:
    """What Claude really cost per lesson lately, next to the AI fee each lesson pays. Only
    for the owner (this Mac, or the owner's login): it covers every account."""
    from datetime import timedelta

    account = account_of(request)
    owner = (request.app.state.settings.owner_email or "").lower()
    if not account.local and account.email != owner:
        raise NotFoundError("stats")

    since = (service.clock() - timedelta(days=days)).isoformat()
    lessons, usd = await service.lessons.ai_cost_since(since)
    per_lesson = usd / lessons if lessons else 0.0
    data = {
        "days": days,
        "lessons": lessons,
        "costUsd": round(usd, 4),
        "perLessonUsd": round(per_lesson, 4),
        "perLessonCredit": round(per_lesson * tu.USD_VND / tu.CREDIT_VND, 2),
        "aiFeeCredit": tu.AI_FEE,
    }
    return {"success": True, "data": data, "error": None, "meta": None}
