"""How the profile's CEFR level follows the lesson reports (pure).

One lesson is not enough to move a level: two lessons in a row must agree, sure enough, and the
level moves at most one step at a time. A new profile takes the first confident estimate.
"""

from __future__ import annotations

from tutor.learner.report import CEFR_ORDER

FIRST_ESTIMATE_CONFIDENCE = 0.5
MOVE_CONFIDENCE = 0.6
AGREEING_LESSONS = 2

Proposal = tuple[str, float]  # (cefr, confidence)


def apply_level(
    current: str | None, current_confidence: float, proposals: tuple[Proposal, ...]
) -> tuple[str | None, float]:
    """`proposals` are the newest lesson reports first. Returns the new (cefr, confidence)."""
    if not proposals:
        return current, current_confidence
    newest, newest_conf = proposals[0]
    if current is None or current not in CEFR_ORDER:
        if newest_conf >= FIRST_ESTIMATE_CONFIDENCE:
            return newest, newest_conf
        return current, current_confidence
    recent = proposals[:AGREEING_LESSONS]
    agree = (
        len(recent) == AGREEING_LESSONS
        and all(c == newest and conf >= MOVE_CONFIDENCE for c, conf in recent)
        and newest in CEFR_ORDER
    )
    if newest == current:
        return current, max(current_confidence, newest_conf)
    if not agree:
        return current, current_confidence
    here, there = CEFR_ORDER.index(current), CEFR_ORDER.index(newest)
    step = 1 if there > here else -1
    return CEFR_ORDER[here + step], newest_conf
