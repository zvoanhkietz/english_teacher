"""REST API for learner profiles and lesson history. Stateless; the WebSocket runs lessons."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import JSONResponse

from tutor.api.deps import learner_service, require_local
from tutor.api.schemas import (
    MAX_PAGE_SIZE,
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
from tutor.errors import ValidationFailed
from tutor.learner.export import export_profile
from tutor.learner.service import LearnerService

Service = Annotated[LearnerService, Depends(learner_service)]
Id = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]

router = APIRouter(prefix="/api", dependencies=[Depends(require_local)])


@router.get("/profiles")
async def list_profiles(service: Service) -> dict[str, Any]:
    profiles = await service.list_profiles()
    return ok(tuple(ProfileOut.of(p) for p in profiles), {"total": len(profiles)})


@router.post("/profiles", status_code=201)
async def create_profile(body: ProfileIn, service: Service) -> dict[str, Any]:
    profile = await service.create_profile(
        body.name,
        body.kind,
        body.occupation,
        body.interests,
        body.daily_goal_min,
        body.keep_audio,
        body.goal_cefr,
        body.goal_months,
    )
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
    meta = {"total": total, "page": page, "limit": limit}
    return ok(tuple(LessonOut.of(x) for x in items), meta)


@router.get("/lessons/{lesson_id}")
async def lesson_detail(lesson_id: Id, service: Service) -> dict[str, Any]:
    return ok(LessonDetailOut.of(await service.lesson_detail(lesson_id)))


@router.post("/lessons/{lesson_id}/evaluate")
async def evaluate(lesson_id: Id, service: Service) -> dict[str, Any]:
    return ok(LessonDetailOut.of(await service.regrade(lesson_id)))


@router.get("/profiles/{profile_id}/trend")
async def trend(profile_id: Id, service: Service) -> dict[str, Any]:
    return ok(tuple(TrendPointOut.of(x) for x in await service.trend(profile_id)))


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
) -> dict[str, Any]:
    await service.get_profile(profile_id)
    return ok(GameOut.of(await service.require_game().view(profile_id, ledger=limit)))


@router.post("/profiles/{profile_id}/checkin")
async def checkin(profile_id: Id, service: Service) -> dict[str, Any]:
    """Opening the app: days without a lesson cost XP (each day once). Returns what changed."""
    await service.get_profile(profile_id)
    game_service = service.require_game()
    applied = await game_service.checkin(profile_id)
    at = service.clock().isoformat()
    state = (await game_service.view(profile_id, ledger=0)).state
    data = {
        "changes": [LedgerOut.applied_now(a, at).model_dump(by_alias=True) for a in applied],
        "game": GameSummaryOut.of(state).model_dump(by_alias=True),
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
) -> dict[str, Any]:
    from tutor.learner import challenges
    from tutor.learner.rules import how_to, xp_rules

    await service.get_profile(profile_id)
    level = (await service.require_game().view(profile_id, ledger=0)).state.level
    out = RulesOut(
        type=type,
        scored=type in challenges.SCORED,
        how_to=how_to(type),
        xp=tuple(XpRuleOut(text=r.text, delta=r.delta) for r in xp_rules(type, level)),
        note="XP không xuống dưới 0 và không bao giờ tụt cấp.",
    )
    return ok(out)


@router.post("/profiles/{profile_id}/missions/{mission_id}/restore")
async def restore_mission(profile_id: Id, mission_id: Id, service: Service) -> dict[str, Any]:
    await service.get_profile(profile_id)
    await service.require_roadmap().restore(profile_id, mission_id)
    return ok(None)


@router.get("/profiles/{profile_id}/notebook")
async def notebook(profile_id: Id, service: Service) -> dict[str, Any]:
    return ok(NotebookOut.of(await service.notebook(profile_id)))
