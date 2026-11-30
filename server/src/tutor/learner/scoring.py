"""Lesson scores, 0..100 (pure). Speaking counts 60%, listening 40%.

Half of each score comes from what this Mac measured, half from Claude's CEFR ratings. Without
a report from Claude the measured parts alone make the score, marked `partial`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import pairwise
from typing import Any

from tutor.learner.metrics import LessonMetrics
from tutor.learner.report import AiReport

SPEAKING_WEIGHT = 0.6
LISTENING_WEIGHT = 0.4

# speaking parts and their weights
SPEAKING_PARTS = {
    "fluency": 0.25,
    "clarity": 0.15,
    "accuracy": 0.20,
    "range": 0.15,
    "interaction": 0.15,
    "coherence": 0.10,
    "shadowing": 0.20,  # only in shadowing lessons
}
# listening parts and their weights
LISTENING_PARTS = {"comprehension": 0.5, "reaction": 0.25, "independence": 0.25}

# piecewise-linear curves: (measured value, score)
WPM_CURVE = ((20.0, 0.0), (40.0, 20.0), (80.0, 60.0), (110.0, 85.0), (140.0, 100.0))
TURN_WORDS_CURVE = ((1.0, 5.0), (2.0, 20.0), (6.0, 60.0), (12.0, 90.0), (18.0, 100.0))
CLARITY_CURVE = ((0.3, 0.0), (0.5, 20.0), (0.7, 60.0), (0.85, 85.0), (0.95, 100.0))
SHADOW_CURVE = ((0.3, 0.0), (0.6, 50.0), (0.85, 85.0), (1.0, 100.0))
LATENCY_CURVE = ((1000.0, 100.0), (2500.0, 80.0), (5000.0, 50.0), (10000.0, 10.0))
# lost independence points per hint / Vietnamese turn / "say it again", per 10 learner turns
HINT_COST = 10.0
VI_TURN_COST = 8.0
REPEAT_COST = 5.0
INDEPENDENCE_PER_TURNS = 10


@dataclass(frozen=True, slots=True)
class LessonScores:
    overall: int
    speaking: int
    listening: int
    parts: dict[str, int]
    partial: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def curve(value: float, points: tuple[tuple[float, float], ...]) -> float:
    """Straight lines between the points; flat beyond the first and last one."""
    ordered = sorted(points)
    if value <= ordered[0][0]:
        return ordered[0][1]
    for (x0, y0), (x1, y1) in pairwise(ordered):
        if value <= x1:
            return y0 + (y1 - y0) * (value - x0) / (x1 - x0)
    return ordered[-1][1]


def rating_score(rating: int) -> float:
    """Rating 1..5 (3 = what is expected at the learner's level) -> 20..100, so a learner
    doing what their level asks scores 60 and one ready for the next level 100."""
    return min(5, max(1, rating)) * 20.0


def measured_parts(m: LessonMetrics) -> dict[str, float]:
    parts: dict[str, float] = {}
    fluency = [
        curve(m.wpm, WPM_CURVE) if m.wpm is not None else None,
        curve(m.mean_turn_words, TURN_WORDS_CURVE) if m.mean_turn_words is not None else None,
    ]
    known = [f for f in fluency if f is not None]
    if known:
        parts["fluency"] = sum(known) / len(known)
    if m.clarity is not None:
        parts["clarity"] = curve(m.clarity, CLARITY_CURVE)
    if m.shadow_match is not None:
        parts["shadowing"] = curve(m.shadow_match, SHADOW_CURVE)
    if m.median_latency_ms is not None:
        parts["reaction"] = curve(m.median_latency_ms, LATENCY_CURVE)
    if m.learner_turns > 0:
        lost = HINT_COST * m.hints + VI_TURN_COST * m.vi_turns + REPEAT_COST * m.repeat_requests
        per = lost * INDEPENDENCE_PER_TURNS / max(INDEPENDENCE_PER_TURNS, m.learner_turns)
        parts["independence"] = max(0.0, 100.0 - per)
    return parts


def ai_parts(ai: AiReport) -> dict[str, float]:
    return {
        "fluency": rating_score(ai.fluency),
        "accuracy": rating_score(ai.accuracy),
        "range": rating_score(ai.range),
        "interaction": rating_score(ai.interaction),
        "coherence": rating_score(ai.coherence),
        "comprehension": rating_score(ai.comprehension),
    }


def _weighted(parts: dict[str, float], weights: dict[str, float]) -> float | None:
    present = {k: w for k, w in weights.items() if k in parts}
    total = sum(present.values())
    if total == 0:
        return None
    return sum(parts[k] * w for k, w in present.items()) / total


def score_lesson(metrics: LessonMetrics, ai: AiReport | None) -> LessonScores:
    parts = measured_parts(metrics)
    if ai is not None:
        for name, value in ai_parts(ai).items():
            # fluency is measured and rated: both count equally
            parts[name] = (parts[name] + value) / 2 if name in parts else value
    speaking = _weighted(parts, SPEAKING_PARTS) or 0.0
    listening = _weighted(parts, LISTENING_PARTS)
    if listening is None:
        listening = speaking
    overall = SPEAKING_WEIGHT * speaking + LISTENING_WEIGHT * listening
    return LessonScores(
        overall=round(overall),
        speaking=round(speaking),
        listening=round(listening),
        parts={k: round(v) for k, v in sorted(parts.items())},
        partial=ai is None,
    )
