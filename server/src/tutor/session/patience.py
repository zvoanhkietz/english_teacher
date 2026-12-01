"""How long to wait for a learner who has gone quiet mid-turn (pure).

Learners pause to find a word far longer than native speakers. The wait grows with the pauses
this learner actually makes inside their own turns, and a sentence that is clearly unfinished
gets a short listening cue ("Go on.") before Emma answers it.
"""

from __future__ import annotations

from tutor.session.state import SessionState, TurnRules

PAUSES_KEPT = 12
MIN_PAUSES = 3  # fewer than this: too little to tell how this learner pauses
MAX_PAUSE_S = 8.0  # a longer gap is not a pause inside a sentence
CUES = ("Go on.", "Take your time.", "I'm listening.")

# Hesitation sounds (English and Vietnamese): ending on one, the learner is still thinking.
FILLERS = frozenset(
    ("um", "umm", "uh", "uhh", "uhm", "er", "erm", "hmm", "mm", "ừ", "ờ", "à", "ừm", "ơ", "ừa")
)


def with_pause(pauses: tuple[float, ...], gap_s: float) -> tuple[float, ...]:
    """Remember one silence inside the learner's turn (ignored when it is not a real pause)."""
    if not 0.0 <= gap_s <= MAX_PAUSE_S:
        return pauses
    return (*pauses, round(gap_s, 2))[-PAUSES_KEPT:]


def usual_pause(pauses: tuple[float, ...]) -> float | None:
    """The learner's long-ish pause: 3 in 4 of their pauses are shorter."""
    if len(pauses) < MIN_PAUSES:
        return None
    ordered = sorted(pauses)
    return ordered[min(len(ordered) - 1, (len(ordered) * 3) // 4)]


def patience(rules: TurnRules, pauses: tuple[float, ...], base_s: float) -> float:
    """Wait at least `base_s`; longer for a learner who usually pauses longer (capped)."""
    usual = usual_pause(pauses)
    if usual is None:
        return base_s
    return round(max(base_s, min(rules.max_wait_s, usual + rules.patience_margin_s)), 2)


def ends_on_filler(text: str) -> bool:
    words = text.strip().rstrip(".,!?…").split()
    return bool(words) and words[-1].strip(",;:-—'\"").lower() in FILLERS


def wants_cue(state: SessionState, unfinished: bool) -> bool:
    """Still quiet after the wait: "Go on." instead of an answer to half a sentence?"""
    if state.cued or state.short_answers:
        return False
    low = state.score is not None and state.score < state.rules.cue_below_score
    return unfinished or low


def cue_text(turn_id: int) -> str:
    return CUES[turn_id % len(CUES)]
