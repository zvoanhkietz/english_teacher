"""Competency (pure): what the learner can do, as six skills on one absolute scale.

Competency and effort are two books that never mix (effort: learner/effort.py). Nothing here
can be bought with time: a skill moves only when something was measured, in either direction.

- scale: `ability` 0.0..6.0. The whole part is the CEFR band (0 = A1 .. 5 = C2), the fraction
  how far through it. Shown as points, `round(ability * 100)`: "Nghe 235 · B1".
- evidence: every measurement is (skill, value on that scale, weight 0..1). One measurement
  moves a skill by 0.3 x weight of the distance; 0.45 while it is below its own old peak,
  because relearning is faster than learning.
- a band is not crossed by drifting: until the band's exam is passed (`secured_band`), a skill
  stops at x.99. A learner who was never placed is placed by the evidence itself once there is
  enough of it.
- not practised for more than a week, a skill sinks toward one band lower, with a half-life
  that grows with how often it was measured (21..111 days). Decay is computed when read.
- the overall level is a weighted mean of the measured skills, held back by the weakest one.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date

from tutor.learner.report import CEFR_ORDER

SKILLS: tuple[str, ...] = (
    *("listening", "fluency", "grammar"),
    *("pronunciation", "vocabulary", "interaction"),
)
# speaking and listening first: together the six weigh 1.0
WEIGHTS: Mapping[str, float] = {
    "listening": 0.20,
    "fluency": 0.20,
    "interaction": 0.15,
    "grammar": 0.15,
    "vocabulary": 0.15,
    "pronunciation": 0.15,
}

MAX_ABILITY = 6.0
BAND_TOP = 0.99  # how far into a band a skill may go before that band's exam is passed
GAIN = 0.3  # share of the distance one measurement of weight 1 moves a skill
RELEARN_GAIN = 0.45  # below its old peak a skill comes back faster
CONFIDENCE_STEP = 0.25  # a measurement of weight 1 closes this share of the remaining doubt
MEASURED_AT = 0.5  # confidence from which a skill has a number (about three good measurements)

GRACE_DAYS = 7  # a week without practice costs nothing
HALF_LIFE_BASE_DAYS = 21
HALF_LIFE_DAYS_PER_EVIDENCE = 3
HALF_LIFE_EVIDENCE_CAP = 30  # 21 + 3 * 30 = 111 days at most
MAX_DECAY = 1.0  # a skill never sinks more than one band below where it was last measured
DECLINING_BY = 0.02  # a skill this far below its measured value is shown as sinking

OVERALL_SPREAD = 1.0  # the overall level is at most this far above the weakest skill


@dataclass(frozen=True, slots=True)
class SkillState:
    ability: float = 0.0  # as last measured (decay is applied on reading)
    peak: float = 0.0
    confidence: float = 0.0
    evidence_count: int = 0
    last_evidence_on: date | None = None
    secured_band: int | None = None  # the band they are certified in; None: not placed yet


@dataclass(frozen=True, slots=True)
class Evidence:
    skill: str
    value: float  # on the ability scale
    weight: float  # 0..1: how much this measurement can be trusted
    source: str  # exam | challenge | ai_mission | ai_free | measured | legacy
    detail: str = ""  # what was measured, for the learner ("96 từ/phút")


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def band_index(ability: float) -> int:
    return int(clamp(ability, 0.0, MAX_ABILITY - 0.001))


def band(ability: float) -> str:
    return CEFR_ORDER[band_index(ability)]


def points(ability: float) -> int:
    return round(clamp(ability, 0.0, MAX_ABILITY) * 100)


def level_value(cefr: str, within: float = 0.5) -> float:
    """A CEFR letter and a place inside the band (0..1) as a value on the ability scale."""
    index = CEFR_ORDER.index(cefr) if cefr in CEFR_ORDER else 0
    return index + clamp(within, 0.0, 1.0)


def is_measured(state: SkillState) -> bool:
    return state.confidence >= MEASURED_AT


def half_life_days(evidence_count: int) -> float:
    counted = min(max(0, evidence_count), HALF_LIFE_EVIDENCE_CAP)
    return HALF_LIFE_BASE_DAYS + HALF_LIFE_DAYS_PER_EVIDENCE * counted


def decayed(state: SkillState, today: date) -> float:
    """The skill today: unchanged for a week after its last measurement, then sinking."""
    if state.last_evidence_on is None:
        return state.ability
    idle = (today - state.last_evidence_on).days - GRACE_DAYS
    if idle <= 0:
        return state.ability
    floor = max(0.0, state.ability - MAX_DECAY)
    kept = float(0.5 ** (idle / half_life_days(state.evidence_count)))
    return floor + (state.ability - floor) * kept


def is_declining(state: SkillState, today: date) -> bool:
    return is_measured(state) and state.ability - decayed(state, today) >= DECLINING_BY


def ceiling(state: SkillState) -> float:
    """How high this skill may go before its next exam."""
    if state.secured_band is None:
        return MAX_ABILITY
    return min(MAX_ABILITY, state.secured_band + BAND_TOP)


def at_gate(state: SkillState, today: date) -> bool:
    """Close enough to the top of its band that only the exam can take it further."""
    if state.secured_band is None or state.secured_band >= len(CEFR_ORDER) - 1:
        return False
    return is_measured(state) and decayed(state, today) >= ceiling(state) - 0.1


def apply_evidence(
    state: SkillState, evidence: Evidence, today: date, prior: float | None = None
) -> SkillState:
    """The skill after one more measurement (decay up to today is settled first).

    `prior` is where a skill never measured before is believed to be (the level the profile
    already has): the first measurement then moves it from there like any other, instead of
    being taken at face value.
    """
    weight = clamp(evidence.weight, 0.0, 1.0)
    value = clamp(evidence.value, 0.0, MAX_ABILITY)
    if weight == 0.0:
        return state
    now = decayed(state, today)
    if state.evidence_count > 0:
        gain = (RELEARN_GAIN if now < state.peak else GAIN) * weight
        ability = now + gain * (value - now)
    elif prior is not None:
        ability = prior + GAIN * weight * (value - prior)
    else:
        ability = value  # somewhere to start; it has no number until there is enough evidence
    ability = clamp(ability, 0.0, ceiling(state))
    confidence = 1 - (1 - state.confidence) * (1 - CONFIDENCE_STEP * weight)
    secured = state.secured_band
    if secured is None and confidence >= MEASURED_AT:
        secured = band_index(ability)  # placed by the evidence itself
        ability = min(ability, secured + BAND_TOP)
    return SkillState(
        ability=round(ability, 4),
        peak=round(max(state.peak, ability), 4),
        confidence=round(confidence, 4),
        evidence_count=state.evidence_count + 1,
        last_evidence_on=today,
        secured_band=secured,
    )


def apply_all(
    states: Mapping[str, SkillState], evidence: tuple[Evidence, ...], today: date
) -> dict[str, SkillState]:
    """Every skill after a lesson's evidence, in order. Unknown skills are ignored."""
    out = dict(states)
    for item in evidence:
        if item.skill in SKILLS:
            out[item.skill] = apply_evidence(out.get(item.skill, SkillState()), item, today)
    return out


def promote(state: SkillState) -> SkillState:
    """The band's exam was passed: the next band is open."""
    current = state.secured_band if state.secured_band is not None else band_index(state.ability)
    secured = min(len(CEFR_ORDER) - 1, current + 1)
    return replace(state, secured_band=secured)


def open_band(state: SkillState, band: int) -> SkillState:
    """The exam for `band` was passed: the skill may now grow through it. Doing this twice
    changes nothing, so an exam counted again never opens a second band."""
    if state.secured_band is not None and state.secured_band >= band:
        return state
    return replace(state, secured_band=min(len(CEFR_ORDER) - 1, band))


def place(state: SkillState, placed_band: int) -> SkillState:
    """A placement test set the band: the skill starts there, however little was measured."""
    secured = int(clamp(placed_band, 0, len(CEFR_ORDER) - 1))
    ability = clamp(state.ability, float(secured), secured + BAND_TOP)
    return replace(state, secured_band=secured, ability=ability, peak=max(state.peak, ability))


def settle(state: SkillState) -> SkillState:
    """A placement test measured this skill: its band is fixed where it stands and its number
    is shown from now on."""
    placed = place(state, band_index(state.ability))
    return replace(placed, confidence=max(placed.confidence, MEASURED_AT))


def overall(
    states: Mapping[str, SkillState], today: date, provisional: bool = False
) -> float | None:
    """The overall level from the skills that have a number; None when none has one yet.
    `provisional` also counts skills still being measured (a first guess, never shown as fact)."""
    measured = {
        s: decayed(st, today)
        for s, st in states.items()
        if s in SKILLS and (is_measured(st) or (provisional and st.evidence_count > 0))
    }
    if not measured:
        return None
    total = sum(WEIGHTS[s] for s in measured)
    mean = sum(value * WEIGHTS[s] for s, value in measured.items()) / total
    return round(min(mean, min(measured.values()) + OVERALL_SPREAD), 4)
