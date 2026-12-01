"""The learner's dragon: one stage per CEFR band, the one word the app uses for how far a learner
is (the codes stay as a small tag). Web mirror: web/src/ui/dragon.ts."""

from __future__ import annotations

STAGES: dict[str, str] = {
    "A1": "Hatchling",
    "A2": "Fledgling",
    "B1": "Flyer",
    "B2": "Soarer",
    "C1": "Legend",
    "C2": "Legend",  # past C1 the dragon is grown
}
_ORDER = ("A1", "A2", "B1", "B2", "C1")


def stage_name(level: str | int | None) -> str:
    """ "Fledgling" for "A2" or for band 1; unknown is the hatchling."""
    if isinstance(level, int):
        level = _ORDER[max(0, min(len(_ORDER) - 1, level))]
    return STAGES.get(level or "", STAGES["A1"])
