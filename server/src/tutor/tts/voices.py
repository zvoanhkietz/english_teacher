"""Pick the voice for each part of a Vietnamese explanation.

Inside <vi>, the teacher sometimes quotes English ("Many new applicants" chứ không phải ...).
The Vietnamese voice reads English with a Vietnamese accent, a bad model for a learner, so a
quoted English phrase is spoken by the English voice; the rest stays Vietnamese.
"""

from __future__ import annotations

import re

from tutor.audio.whisper_single_pass import has_vietnamese_diacritics

# "…", “…”, or '…' (a quote not inside a word, so I've / don't stay intact)
_QUOTED = re.compile(r"\"([^\"]+)\"|“([^”]+)”|(?<!\w)'(.+?)'(?!\w)")
_LATIN = re.compile(r"[A-Za-z]")


_WORD = re.compile(r"[A-Za-z]{3,}|[A-Za-z]+(?:\s+[A-Za-z]+)+")


def is_english(phrase: str) -> bool:
    """English to say with the English voice: no Vietnamese letters, and a real word (a lone
    sound like "th" or "s" is spelled out by the English voice, so the Vietnamese one says it)."""
    return bool(_WORD.search(phrase)) and not has_vietnamese_diacritics(phrase)


def split_voices(text: str) -> list[tuple[str, str]]:
    """Vietnamese text -> [(lang, part)], quoted English phrases as 'en' parts, in order."""
    parts: list[tuple[str, str]] = []
    pos = 0
    for m in _QUOTED.finditer(text):
        phrase = next(g for g in m.groups() if g is not None)
        if not is_english(phrase):
            continue
        if text[pos : m.start()].strip():
            parts.append(("vi", text[pos : m.start()]))
        parts.append(("en", phrase))
        pos = m.end()
    if text[pos:].strip():
        parts.append(("vi", text[pos:]))
    return parts or [("vi", text)]
