"""Everything stored about one learner, as plain JSON (Cài đặt › Xuất dữ liệu)."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tutor.learner.service import LearnerService

EXPORT_VERSION = 1
PAGE = 50
MAX_FACTS = 1000
MAX_LEDGER = 10_000


async def export_profile(service: LearnerService, profile_id: str, at: str) -> dict[str, Any]:
    profile = await service.get_profile(profile_id)
    lessons: list[dict[str, Any]] = []
    page = 1
    while True:
        batch, total = await service.lessons.find_by_profile(profile_id, page, PAGE)
        for lesson in batch:
            detail = await service.lesson_detail(lesson.id)
            lessons.append(
                {
                    **asdict(lesson),
                    "turns": [asdict(t) for t in detail.turns],
                    "mistakes": [asdict(m) for m in detail.mistakes],
                    "mission": asdict(detail.mission) if detail.mission else None,
                }
            )
        if page * PAGE >= total:
            break
        page += 1
    data: dict[str, Any] = {
        "version": EXPORT_VERSION,
        "exported_at": at,
        "profile": asdict(profile),
        "facts": list(await service.lessons.find_facts(profile_id, MAX_FACTS)),
        "lessons": lessons,
    }
    if service.roadmap is not None:
        view = await service.roadmap.roadmap(profile)
        data["roadmap"] = {
            v.skill.id: {"mastery": v.mastery, "ratings": v.ratings}
            for lv in view.levels
            for v in lv.skills
            if v.ratings
        }
    if service.game is not None:
        game = await service.game.view(profile_id, ledger=MAX_LEDGER)
        state = asdict(game.state)
        state["last_active"] = (
            game.state.last_active.isoformat() if game.state.last_active else None
        )
        data["game"] = {
            "state": state,
            "badges": [asdict(b) for b in game.badges],
            "ledger": [asdict(r) for r in game.ledger],
        }
    return data
