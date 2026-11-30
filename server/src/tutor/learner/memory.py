"""What the teacher is told about the learner at the start of a lesson (pure).

The text goes into the first turn's <ctx> as `learner_profile`. It is app data, never
instructions; `render_ctx` escapes it. Every part is clipped so one long field cannot crowd
out the rest.
"""

from __future__ import annotations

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
) -> str:
    head = [f"name: {clip(profile.name, 40)}", profile.kind]
    if profile.occupation.strip():
        head.append(clip(profile.occupation, _FIELD_CHARS))
    if profile.cefr:
        head.append(f"level: {profile.cefr}")
    lines = [" | ".join(head)]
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
