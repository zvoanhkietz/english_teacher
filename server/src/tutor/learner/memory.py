"""What the teacher is told about the learner at the start of a lesson (pure).

The text goes into the first turn's <ctx> as `learner_profile`. It is app data, never
instructions; `render_ctx` escapes it. Every part is clipped so one long field cannot crowd
out the rest.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date

from tutor.learner import competency as cp
from tutor.learner.models import Profile, RecurringMistake

MAX_PROFILE_CHARS = 1200
MAX_RECAPS = 2
MAX_RECURRING = 5
MAX_FACTS = 8
_FIELD_CHARS = 80
_RECAP_CHARS = 260
_FACT_CHARS = 100


def clip(text: str, limit: int) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def build_profile_text(
    profile: Profile,
    recaps: tuple[str, ...] = (),
    recurring: tuple[RecurringMistake, ...] = (),
    facts: tuple[str, ...] = (),
    max_chars: int = MAX_PROFILE_CHARS,
    progress: str = "",
    skills: str = "",
) -> str:
    head = [f"name: {clip(profile.name, 40)}", profile.kind]
    if profile.occupation.strip():
        head.append(clip(profile.occupation, _FIELD_CHARS))
    if profile.cefr:
        head.append(f"level: {profile.cefr}")
    lines = [" | ".join(head)]
    if skills:
        lines.append(f"skills: {skills}")
    if profile.interests.strip():
        lines.append(f"interests: {clip(profile.interests, _FIELD_CHARS * 2)}")
    if facts:
        known = "; ".join(clip(f, _FACT_CHARS) for f in facts[:MAX_FACTS])
        lines.append(f"remembers: {known}")
    if recaps:
        told = " / ".join(clip(r, _RECAP_CHARS) for r in recaps[:MAX_RECAPS])
        lines.append(f"last lessons (newest first): {told}")
    else:
        lines.append("first lesson with you: get to know them")
    if recurring:
        again = "; ".join(
            f"'{clip(m.said, 60)}' -> '{clip(m.better, 60)}'" for m in recurring[:MAX_RECURRING]
        )
        lines.append(f"often says: {again}")
    if progress:
        lines.append(f"progress in the app: {progress}")
    return clip_lines(lines, max_chars)


# what decides how she talks to them first, then the rest
SKILL_ORDER: tuple[str, ...] = (
    *("listening", "interaction", "fluency"),
    *("grammar", "vocabulary", "pronunciation"),
)


def skills_line(states: Mapping[str, cp.SkillState], today: date) -> str:
    """Each measured skill as low/mid/high inside its CEFR level, e.g. "listening low A1"
    (empty while none is measured): within one level learners differ a lot (2026-12-05: A1
    listening from 0.14 to 0.95)."""
    parts = []
    for skill in SKILL_ORDER:
        state = states.get(skill)
        if state is None or not cp.is_measured(state):
            continue
        value = cp.decayed(state, today)
        parts.append(f"{skill} {_place(value)} {cp.band(value)}")
    return ", ".join(parts)


def _place(value: float) -> str:
    within = value - cp.band_index(value)
    return "low" if within < 1 / 3 else "mid" if within < 2 / 3 else "high"


def clip_lines(lines: list[str], max_chars: int) -> str:
    """Keep whole lines from the top (most important first) within the budget."""
    kept: list[str] = []
    used = 0
    for line in lines:
        cost = len(line) + (1 if kept else 0)
        if used + cost > max_chars:
            break
        kept.append(line)
        used += cost
    return "\n".join(kept) if kept else lines[0][:max_chars]


# What a note about the learner must never keep (llm/prompts.py MEMORY and SAFETY): the prompt
# says so, yet on the real model "Minh is Buddhist and goes to the pagoda" was noted 3 times in 3
# (2026-12-05). Their faith, health, politics, money troubles, family quarrels and anything
# about being hurt are theirs to bring up again, not hers. Word starts, in English (notes are).
_SENSITIVE = re.compile(
    r"\b("
    r"buddhis|christian|catholic|protestant|muslim|islam|hindu|religio|pagoda|temple|church|"
    r"mosque|pray|faith|god\b|"
    r"ill\b|illness|sick|disease|cancer|hospital|medicine|medication|depress|anxiety|diabet|"
    r"surgery|pregnan|disab|therap|"
    r"politic|communist|election|government|protest|"
    r"debt|loan|bankrupt|broke\b|"
    r"divorc|quarrel|argue|fight|abuse|beat|hits?\b|bull(y|ied)|"
    r"suicid|self-harm|hurt|die\b|kill"
    r")",
    re.IGNORECASE,
)


def is_sensitive_note(text: str) -> bool:
    """Whether a note touches what is never kept about a learner."""
    return _SENSITIVE.search(text) is not None
