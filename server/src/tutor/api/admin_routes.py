"""The admin page (only the admin accounts) and the learners' lesson ratings."""

from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from tutor.api.accounts import is_admin
from tutor.api.admin_costs import ai_costs
from tutor.api.deps import account_of, require_local
from tutor.api.router import Id, Service
from tutor.errors import NotFoundError
from tutor.learner.feedback_service import LOW_STARS, STAR_LABELS, FeedbackService, Overview
from tutor.learner.service import LearnerService

router = APIRouter(prefix="/api", dependencies=[Depends(require_local)])
Days = Annotated[int, Query(ge=1, le=365)]


class _Api(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)


class RatingIn(_Api):
    stars: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class StatusIn(_Api):
    status: Literal["new", "doing", "done", "ignored"]


def require_admin(request: Request) -> None:
    """Other accounts see no admin page at all (as if it did not exist)."""
    if not is_admin(account_of(request), request.app.state.settings.admin_emails):
        raise NotFoundError("admin")


def _feedback(service: LearnerService) -> FeedbackService:
    if service.feedback is None:
        raise NotFoundError("feedback")
    return service.feedback


def envelope(data: Any) -> dict[str, Any]:
    return {"success": True, "data": data, "error": None, "meta": None}


# ---------- ratings (every learner) ----------
@router.get("/rating-scale")
async def rating_scale() -> dict[str, Any]:
    return envelope([{"stars": n, "label": label} for n, label in STAR_LABELS.items()])


@router.post("/lessons/{lesson_id}/rating")
async def rate_lesson(lesson_id: Id, body: RatingIn, service: Service) -> dict[str, Any]:
    """How the learner felt about the lesson; two stars or less is analysed in the background."""
    feedback = _feedback(service)
    row = await feedback.rate(lesson_id, body.stars, body.comment)
    if row.stars <= LOW_STARS:
        service.spawn(feedback.explain_low(lesson_id), f"why-{lesson_id[:8]}")
    return envelope({"stars": row.stars, "label": STAR_LABELS[row.stars], "comment": row.comment})


# ---------- admin ----------
admin = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


def _overview_out(v: Overview) -> dict[str, Any]:
    return {
        "days": v.days,
        "ratings": {
            "count": len(v.ratings),
            "average": v.average,
            "stars": {str(k): c for k, c in v.stars.items()},
            "low": [
                {
                    "lessonId": r.lesson_id,
                    "profileName": r.profile_name,
                    "stars": r.stars,
                    "comment": r.comment,
                    "reasonVi": r.reason_vi,
                    "at": r.lesson_started_at,
                }
                for r in v.ratings
                if r.stars <= LOW_STARS
            ],
        },
        "groups": [
            {
                "kind": g.kind,
                "area": g.area,
                "count": g.count,
                "learners": g.learners,
                "open": g.open,
                "latestVi": g.latest.text_vi,
                "itemIds": list(g.ids),
                "statuses": dict(g.statuses),
                "recurred": g.recurred,
                "suggested": g.suggested,
            }
            for g in v.groups
        ],
        "items": [_item(i, i.id in v.recurred) for i in v.items[:200]],
    }


def _item(i: Any, came_back: bool = False) -> dict[str, Any]:
    d = asdict(i)
    return {
        "id": d["id"],
        "lessonId": d["lesson_id"],
        "profileName": d["profile_name"],
        "kind": d["kind"],
        "area": d["area"],
        "textVi": d["text_vi"],
        "quote": d["quote"],
        "source": d["source"],
        "status": d["status"],
        "at": d["created_at"],
        "resolvedAt": d["resolved_at"],
        "resolvedBy": d["resolved_by"],
        "resolvedNote": d["resolved_note"],
        "suggestedBy": d["suggested_by"],
        "suggestedWhy": d["suggested_why"],
        "recurred": came_back,
    }


async def _learners(
    service: LearnerService, v: Overview, days: int, live: dict[str, str]
) -> list[dict[str, Any]]:
    """One card per learner: how much they practised, how they felt, where they struggle, and
    whether they are in a lesson with Emma right now (`liveSince`)."""
    since = (service.clock() - timedelta(days=days)).isoformat()
    out = []
    for p in await service.profiles.find_all():
        lessons = await service.lessons.find_since(p.id, since)
        stars = [r.stars for r in v.ratings if r.profile_id == p.id]
        notes = [i for i in v.items if i.profile_id == p.id and i.kind == "issue"]
        weakest = None
        if service.competency is not None:
            known = [s for s in (await service.competency.view(p.id)).skills if s.measured]
            weak = min(known, key=lambda s: s.points, default=None)
            weakest = {"skill": weak.skill, "band": weak.band} if weak else None
        everything, total = await service.lessons.find_by_profile(p.id, 1, 1)
        out.append(
            {
                "profileId": p.id,
                "name": p.name,
                "account": p.owner_email,
                "kind": p.kind,
                "cefr": p.cefr,
                "createdAt": p.created_at,
                "totalLessons": total,
                "lastLessonAt": everything[0].started_at if everything else None,
                "lessons": len(lessons),
                "minutes": round(sum(x.duration_s for x in lessons) / 60),
                "averageStars": round(sum(stars) / len(stars), 1) if stars else None,
                "issues": [i.text_vi for i in notes[:3]],
                "weakest": weakest,
                "liveSince": live.get(p.id),
            }
        )
    return sorted(out, key=lambda x: (-len(x["issues"]), -x["lessons"]))


def _live_now(request: Request) -> dict[str, str]:
    live = getattr(request.app.state, "live", None)
    return live.learning_now() if live is not None else {}


@admin.get("/overview")
async def overview(request: Request, service: Service, days: Days = 30) -> dict[str, Any]:
    view = await _feedback(service).overview(days)
    data = _overview_out(view)
    data["learners"] = await _learners(service, view, days, _live_now(request))
    data["digest"] = await _feedback(service).latest_digest()
    data["aiUsage"] = await ai_costs(service, days)
    data["commitBase"] = _feedback(service).commit_base
    return envelope(data)


@admin.get("/live")
async def live_now(request: Request) -> dict[str, Any]:
    """Who is in a lesson with Emma right now: profile id -> since when. Cheap: polled."""
    return envelope({"live": _live_now(request)})


@admin.patch("/feedback/{item_id}")
async def set_status(
    item_id: Annotated[int, Path(ge=1)], body: StatusIn, service: Service
) -> dict[str, Any]:
    await _feedback(service).set_status(item_id, body.status)
    return envelope(None)


class StatusesIn(_Api):
    ids: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=200)
    status: Literal["new", "doing", "done", "ignored"]


@admin.patch("/feedback")
async def set_statuses(body: StatusesIn, service: Service) -> dict[str, Any]:
    """Every note of a group at once."""
    changed = await _feedback(service).set_statuses(tuple(body.ids), body.status)
    return envelope({"changed": changed})


@admin.patch("/digest/actions/{index}")
async def set_action_status(
    index: Annotated[int, Path(ge=0, le=99)], body: StatusIn, service: Service
) -> dict[str, Any]:
    """Where one action of the latest digest stands."""
    return envelope(await _feedback(service).set_action_status(index, body.status))


class SuggestionIn(_Api):
    accept: bool


@admin.post("/feedback/{item_id}/suggestion")
async def answer_suggestion(
    item_id: Annotated[int, Path(ge=1)], body: SuggestionIn, service: Service
) -> dict[str, Any]:
    """Confirm (the note is done, by that commit) or dismiss what Claude suggested."""
    await _feedback(service).answer_suggestion(item_id, body.accept)
    return envelope(None)


@admin.post("/digest")
async def digest(service: Service, days: Days = 7) -> dict[str, Any]:
    """Ask Claude once for a ranked list of what to fix or build next."""
    return envelope(await _feedback(service).digest(days))


router.include_router(admin)
