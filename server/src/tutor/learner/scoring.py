"""Lesson scores, 0..100 (pure). Speaking counts 60%, listening 40%.

The score of a lesson is feedback on that lesson, relative to the learner's own level: 60 means
"what your level asks", 100 a whole band above it, 20 a whole band below. (What the learner can
do in absolute terms is the competency scale, learner/competency.py.) Half of each score comes
from what this Mac measured, half from Claude's estimates. Without a report from Claude the
measured parts alone make the score, marked `partial`.

A lesson only scores what it shows: how much the learner spoke caps the score (twenty seconds in
five minutes cannot be a good lesson, however clear those seconds were), how much of the time
they spoke is a part of speaking, and listening with the words on screen counts as reading.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import pairwise
from typing import Any

from tutor.learner.metrics import LessonMetrics
from tutor.learner.report import CEFR_ORDER, AiReport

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
    # the sentences Emma asked for, sound by sound, at the last try of each: fixing a sound
    # after her correction is what raises it (only in lessons with such practice)
    "pronunciation": 0.20,
    "volume": 0.15,  # how much of the talking the learner did
}
# listening parts and their weights
LISTENING_PARTS = {"comprehension": 0.5, "reaction": 0.25, "independence": 0.25}

# piecewise-linear curves: (measured value, score)
WPM_CURVE = ((20.0, 0.0), (40.0, 20.0), (80.0, 60.0), (110.0, 85.0), (140.0, 100.0))
TURN_WORDS_CURVE = ((1.0, 5.0), (2.0, 20.0), (6.0, 60.0), (12.0, 90.0), (18.0, 100.0))
CLARITY_CURVE = ((0.3, 0.0), (0.5, 20.0), (0.7, 60.0), (0.85, 85.0), (0.95, 100.0))
SHADOW_CURVE = ((0.3, 0.0), (0.6, 50.0), (0.85, 85.0), (1.0, 100.0))
# share of a practised sentence's sounds that were right (85%: "said clearly")
PRON_SCORE_CURVE = ((40.0, 0.0), (60.0, 35.0), (75.0, 60.0), (85.0, 85.0), (95.0, 100.0))
LATENCY_CURVE = ((1000.0, 100.0), (2500.0, 80.0), (5000.0, 50.0), (10000.0, 10.0))
# the learner's share of all the speaking (theirs and Emma's)
TALK_SHARE_CURVE = ((0.05, 0.0), (0.15, 30.0), (0.3, 60.0), (0.45, 85.0), (0.6, 100.0))
# the most a lesson can score for this many seconds of the learner's own speech
SPEECH_CAP_CURVE = (
    (0.0, 0.0),
    (15.0, 20.0),
    (30.0, 35.0),
    (60.0, 60.0),
    (120.0, 90.0),
    (180.0, 100.0),
)
# listening done with the words on screen is reading: it scores like this, whatever was understood
READING_SCORE = 30.0
READ_NOTE_FROM = 0.5  # the report says so from this share of the turns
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
    cap: int | None = None  # the most this lesson could score, for how little was said
    notes: tuple[str, ...] = ()  # why the score is lower than its parts (Vietnamese)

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
    if m.pron_percent is not None:
        parts["pronunciation"] = curve(m.pron_percent, PRON_SCORE_CURVE)
    if m.median_latency_ms is not None:
        parts["reaction"] = curve(m.median_latency_ms, LATENCY_CURVE)
    if m.talk_share is not None and m.learner_turns > 0:
        parts["volume"] = curve(m.talk_share, TALK_SHARE_CURVE)
    if m.learner_turns > 0:
        lost = HINT_COST * m.hints + VI_TURN_COST * m.vi_turns + REPEAT_COST * m.repeat_requests
        per = lost * INDEPENDENCE_PER_TURNS / max(INDEPENDENCE_PER_TURNS, m.learner_turns)
        parts["independence"] = max(0.0, 100.0 - per)
    return parts


# the name of each estimated skill among the parts of a lesson's score
ESTIMATE_PART = {
    "listening": "comprehension",
    "fluency": "fluency",
    "grammar": "accuracy",
    "vocabulary": "range",
    "interaction": "interaction",
}
AT_LEVEL_SCORE = 60.0  # the middle of the learner's own band
SCORE_PER_BAND = 40.0  # one band above it is 100, one below is 20


def relative_score(value: float, level_before: str | None, fallback: str) -> float:
    """An absolute estimate (ability scale) as a lesson score relative to the learner's level."""
    level = level_before if level_before in CEFR_ORDER else fallback
    middle = CEFR_ORDER.index(level) + 0.5
    return min(100.0, max(0.0, AT_LEVEL_SCORE + SCORE_PER_BAND * (value - middle)))


def ai_parts(ai: AiReport, level_before: str | None = None) -> dict[str, float]:
    if ai.estimates:
        return {
            ESTIMATE_PART[e.skill]: relative_score(e.value, level_before, ai.cefr)
            for e in ai.estimates
        }
    # a report from before the competency scale: ratings 1..5 relative to the level
    legacy = {name: getattr(ai, name) for name in ESTIMATE_PART.values()}
    legacy["coherence"] = ai.coherence
    return {name: rating_score(r) for name, r in legacy.items() if r is not None}


def _weighted(parts: dict[str, float], weights: dict[str, float]) -> float | None:
    present = {k: w for k, w in weights.items() if k in parts}
    total = sum(present.values())
    if total == 0:
        return None
    return sum(parts[k] * w for k, w in present.items()) / total


def score_lesson(
    metrics: LessonMetrics, ai: AiReport | None, level_before: str | None = None
) -> LessonScores:
    parts = measured_parts(metrics)
    if ai is not None:
        for name, value in ai_parts(ai, level_before).items():
            # fluency is measured and rated: both count equally
            parts[name] = (parts[name] + value) / 2 if name in parts else value
    speaking = _weighted(parts, SPEAKING_PARTS) or 0.0
    listening = _weighted(parts, LISTENING_PARTS)
    if listening is None:
        listening = speaking
    notes: list[str] = []
    read = metrics.saw_text_share or 0.0
    if read > 0:
        listening = listening * (1 - read) + READING_SCORE * read
        if read >= READ_NOTE_FROM:
            notes.append(
                f"Bạn mở khung chat ở {round(read * 100)}% số lượt: phần Nghe được tính như đọc."
            )
    cap = round(curve(metrics.learner_seconds, SPEECH_CAP_CURVE))
    overall = SPEAKING_WEIGHT * speaking + LISTENING_WEIGHT * listening
    capped = round(overall) > cap  # said only when it lowers the score
    if capped:
        overall, speaking = cap, min(speaking, cap)
        notes.append(
            f"Bạn mới nói {round(metrics.learner_seconds)} giây: buổi này tối đa {cap} điểm."
        )
    return LessonScores(
        overall=round(overall),
        speaking=round(speaking),
        listening=round(listening),
        parts={k: round(v) for k, v in sorted(parts.items())},
        partial=ai is None,
        cap=cap if capped else None,
        notes=tuple(notes),
    )
