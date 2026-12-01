"""Everything stored about one learner, as plain JSON (Cài đặt › Xuất dữ liệu)."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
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
        state = {k: _plain(v) for k, v in asdict(game.state).items()}
        data["game"] = {
            "state": state,
            "badges": [asdict(b) for b in game.badges],
            "ledger": [asdict(r) for r in game.ledger],
        }
    if service.competency is not None:
        skills = await service.competency.states(profile_id)
        data["competency"] = {
            name: {k: _plain(v) for k, v in asdict(state).items()} for name, state in skills.items()
        }
    if service.courses is not None:
        past = await service.courses.history(profile_id)
        data["courses"] = [
            {
                **{k: _plain(v) for k, v in asdict(s.course).items()},
                "statement": asdict(s.statement) if s.statement else None,
                "settled_at": s.settled_at,
            }
            for s in past
        ]
        data["wallet"] = {
            "balance": await service.courses.balance(profile_id),
            "events": [asdict(e) for e in await service.courses.wallet_events(profile_id)],
        }
    return data


def _plain(value: Any) -> Any:
    """Dates as text, so the export is plain JSON."""
    return value.isoformat() if isinstance(value, date) else value
