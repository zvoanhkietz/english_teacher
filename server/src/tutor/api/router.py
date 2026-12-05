"""REST API for learner profiles and lesson history. Stateless; the WebSocket runs lessons."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse

from tutor.api.accounts import LOGOUT_URL, is_admin, owns
from tutor.api.deps import account_of, learner_service, require_local
from tutor.api.schemas import (
    MAX_PAGE_SIZE,
    AbilityOut,
    CompetencyOut,
    ExamIn,
    ExamsOut,
    GameOut,
    GameSummaryOut,
    HomeOut,
    LedgerOut,
    LessonDetailOut,
    LessonOut,
    MissionOut,
    NotebookOut,
    PracticeIn,
    ProfileIn,
    ProfileOut,
    ProfilePatch,
    RoadmapOut,
    RulesOut,
    TrendPointOut,
    XpRuleOut,
    ok,
)
from tutor.errors import Forbidden, ValidationFailed
from tutor.learner.export import export_profile
from tutor.learner.ipa import ipa_of
from tutor.learner.service import LearnerService

Service = Annotated[LearnerService, Depends(learner_service)]
Id = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]

router = APIRouter(prefix="/api", dependencies=[Depends(require_local)])


@router.get("/me")
async def me(request: Request) -> dict[str, Any]:
    """The account using the app: its Cloudflare login email, or this Mac itself."""
    account = account_of(request)
    data = {
        "email": account.email,
        "local": account.local,
        "logoutUrl": None if account.local else LOGOUT_URL,
        "isAdmin": is_admin(account, request.app.state.settings.admin_emails),
    }
    return {"success": True, "data": data, "error": None, "meta": None}


@router.get("/profiles")
async def list_profiles(request: Request, service: Service) -> dict[str, Any]:
    owner = request.app.state.settings.owner_email
    mine = [p for p in await service.list_profiles() if owns(account_of(request), p, owner)]
    return ok(tuple(ProfileOut.of(p) for p in mine), {"total": len(mine)})


@router.post("/profiles", status_code=201)
async def create_profile(request: Request, body: ProfileIn, service: Service) -> dict[str, Any]:
    account = account_of(request)
    trial = body.start_cefr is not None or body.skip_placement
    if trial and not is_admin(account, request.app.state.settings.admin_emails):
        raise Forbidden("only an admin sets a starting level or skips the placement test")
    if body.skip_placement and body.start_cefr is None:
        raise ValidationFailed("skipping the placement test needs a starting level")
    profile = await service.create_profile(
        body.name,
        body.kind,
        body.occupation,
        body.interests,
        body.daily_goal_min,
        body.keep_audio,
        body.goal_cefr,
        body.goal_months,
        body.commit_days,
        None if account.local else account.email,
    )
    if body.start_cefr is not None:
        profile = await service.start_at(profile, body.start_cefr, placed=body.skip_placement)
    return ok(ProfileOut.of(profile))


@router.patch("/profiles/{profile_id}")
async def update_profile(profile_id: Id, body: ProfilePatch, service: Service) -> dict[str, Any]:
    sent = body.model_dump(exclude_unset=True)
    # null means "not given", except for the goal, which can be cleared
    changes = {k: v for k, v in sent.items() if v is not None or k == "goal_cefr"}
    return ok(ProfileOut.of(await service.update_profile(profile_id, **changes)))


@router.delete("/profiles/{profile_id}")
async def delete_profile(profile_id: Id, service: Service) -> dict[str, Any]:
    await service.delete_profile(profile_id)
    return ok(None)


@router.get("/profiles/{profile_id}/home")
async def home(profile_id: Id, service: Service) -> dict[str, Any]:
    return ok(HomeOut.of(await service.home(profile_id)))


@router.get("/profiles/{profile_id}/lessons")
async def lessons(
    profile_id: Id,
    service: Service,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 20,
) -> dict[str, Any]:
    items, total = await service.lessons_page(profile_id, page, limit)
    marks = await service.lesson_marks(items)
    meta = {"total": total, "page": page, "limit": limit}
    return ok(tuple(LessonOut.of(x, marks.get(x.id)) for x in items), meta)


@router.get("/lessons/{lesson_id}")
async def lesson_detail(lesson_id: Id, service: Service) -> dict[str, Any]:
    return ok(LessonDetailOut.of(await service.lesson_detail(lesson_id)))


@router.post("/lessons/{lesson_id}/evaluate")
async def evaluate(lesson_id: Id, service: Service) -> dict[str, Any]:
    return ok(LessonDetailOut.of(await service.regrade(lesson_id)))


@router.get("/profiles/{profile_id}/trend")
async def trend(profile_id: Id, service: Service) -> dict[str, Any]:
    return ok(tuple(TrendPointOut.of(x) for x in await service.trend(profile_id)))


@router.get("/profiles/{profile_id}/competency")
async def competency(profile_id: Id, service: Service) -> dict[str, Any]:
    await service.get_profile(profile_id)
    return ok(CompetencyOut.of(await service.require_competency().view(profile_id)))


@router.get("/profiles/{profile_id}/roadmap")
async def roadmap(profile_id: Id, service: Service) -> dict[str, Any]:
    profile = await service.get_profile(profile_id)
    return ok(RoadmapOut.of(await service.require_roadmap().roadmap(profile)))


@router.post("/profiles/{profile_id}/missions", status_code=201)
async def practice(profile_id: Id, body: PracticeIn, service: Service) -> dict[str, Any]:
    profile = await service.get_profile(profile_id)
    if body.review is not None:
        return ok(MissionOut.of(await service.review_mission(profile_id, body.review)))
    if body.skill_id is None:
        raise ValidationFailed("skillId or review is required")
    mission = await service.require_roadmap().practice(profile, body.skill_id, body.type)
    return ok(MissionOut.of(mission))


@router.post("/profiles/{profile_id}/missions/{mission_id}/skip")
async def skip_mission(profile_id: Id, mission_id: Id, service: Service) -> dict[str, Any]:
    await service.get_profile(profile_id)
    await service.require_roadmap().skip(profile_id, mission_id)
    return ok(None)


@router.get("/profiles/{profile_id}/game")
async def game(
    profile_id: Id,
    service: Service,
    limit: Annotated[int, Query(ge=0, le=MAX_PAGE_SIZE)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> dict[str, Any]:
    """The game, with `limit` ledger lines after skipping the `offset` newest ("Xem thêm")."""
    await service.get_profile(profile_id)
    view = await service.require_game().view(profile_id, ledger=limit, offset=offset)
    return ok(GameOut.of(view))


@router.post("/profiles/{profile_id}/checkin")
async def checkin(profile_id: Id, service: Service) -> dict[str, Any]:
    """Opening the app: days without a lesson cost XP (each day once). Returns what changed."""
    await service.get_profile(profile_id)
    game_service = service.require_game()
    applied = await game_service.checkin(profile_id)
    at = service.clock().isoformat()
    state = (await game_service.view(profile_id, ledger=0)).state
    skills = (await service.competency.view(profile_id)).skills if service.competency else ()
    sinking = [AbilityOut.of(s).model_dump(by_alias=True) for s in skills if s.declining]
    data = {
        "changes": [LedgerOut.applied_now(a, at).model_dump(by_alias=True) for a in applied],
        "game": GameSummaryOut.of(state).model_dump(by_alias=True),
        "declining": sinking,  # skills that are sinking for lack of practice
    }
    return {"success": True, "data": data, "error": None, "meta": None}


@router.get("/profiles/{profile_id}/export")
async def export(profile_id: Id, service: Service) -> JSONResponse:
    """Download everything stored about this learner (a file, not the usual envelope)."""
    at = service.clock()
    data = await export_profile(service, profile_id, at.isoformat())
    name = f"emma-{profile_id[:8]}-{at:%Y%m%d}.json"
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/profiles/{profile_id}/rules")
async def rules(
    profile_id: Id,
    service: Service,
    type: Annotated[str, Query(min_length=1, max_length=20, pattern=r"^[a-z_]+$")] = "free_talk",
    mission: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
) -> dict[str, Any]:
    """What the learner reads before starting. `mission`: the rules of that mission (an exam
    has its own); else `type`, where "free" is talking without a mission."""
    from tutor.learner import challenges
    from tutor.learner.effort import KIND_XP, mission_kind
    from tutor.learner.missions import EXAM_KINDS
    from tutor.learner.rules import NOTE, exam_how_to, exam_xp_rules, how_to, xp_rules

    profile = await service.get_profile(profile_id)
    road = service.require_roadmap()
    picked = await road.find(profile_id, mission) if mission else None
    free = picked is None and type == "free"
    kind = picked.type if picked else "free_talk" if free else type
    size = mission_kind(kind, picked.kind if picked else None)
    exam = size in EXAM_KINDS
    if picked is not None and exam:
        lines = exam_how_to(size, kind, picked.band or 0)
        prizes = exam_xp_rules(size)
    else:
        band = await road.band_of(profile, kind)
        lines = ("Trò chuyện tự nhiên với Emma.",) if free else how_to(kind, band)
        prizes = xp_rules(kind, 0 if free else KIND_XP[size])
    out = RulesOut(
        type=kind if picked else type,
        scored=kind in challenges.SCORED and not free,
        exam=exam,
        how_to=lines,
        xp=tuple(XpRuleOut(text=r.text, delta=r.delta) for r in prizes),
        note=NOTE,
    )
    return ok(out)


@router.get("/profiles/{profile_id}/exams")
async def exams(profile_id: Id, service: Service) -> dict[str, Any]:
    profile = await service.get_profile(profile_id)
    return ok(ExamsOut.of(await service.require_exams().view(profile)))


@router.post("/profiles/{profile_id}/exams", status_code=201)
async def open_exam(profile_id: Id, body: ExamIn, service: Service) -> dict[str, Any]:
    """Open an exam as a mission to start a lesson with: the placement test or the
    breakthrough into the next band."""
    profile = await service.get_profile(profile_id)
    return ok(MissionOut.of(await service.require_exams().open(profile, body.kind)))


@router.post("/profiles/{profile_id}/missions/{mission_id}/restore")
async def restore_mission(profile_id: Id, mission_id: Id, service: Service) -> dict[str, Any]:
    await service.get_profile(profile_id)
    await service.require_roadmap().restore(profile_id, mission_id)
    return ok(None)


@router.get("/profiles/{profile_id}/notebook")
async def notebook(
    profile_id: Id,
    service: Service,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
) -> dict[str, Any]:
    """The first `limit` mistakes and words (most frequent first), with how many there are:
    "Xem thêm" asks again with a bigger limit."""
    book = await service.notebook(profile_id)
    return ok(await asyncio.to_thread(NotebookOut.of, book, limit, ipa_of))
