"""Which sentence Emma asked the learner to say, read from her own words (pure).

She models a corrected sentence and asks for it in many natural ways ("Say it like this: …",
"Try this: …", "Can you say "…" for me?"). The app measures the learner's sounds against that
sentence, so it must know it without Emma having to tag it (in 36 lessons she never did).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from tutor.learner.models import PronAttempt

MAX_PRACTICE_WORDS = 20  # longer than this is a story, not a sentence to repeat
_QUOTED = r"[\"“]([^\"”]{2,200})[\"”]"
# "Say it like this: …", "Try this: …", "Just try saying: …", "Repeat after me: …"
_CUE_COLON = re.compile(
    r"\b(?:say|saying|repeat|try|like this|one more time|once more|again|sentence)\b"
    r"[^.!?:\"“]{0,30}:\s*",
    re.IGNORECASE,
)
# "Can you say "My name is Helen" for me?", "next time say "I turned the light on,""
_CUE_QUOTED = re.compile(r"\b(?:say|saying|repeat|try)\b[^.!?:\"“]{0,25}" + _QUOTED, re.IGNORECASE)
_LEADING_QUOTE = re.compile(r"^" + _QUOTED)
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"”']?\s+")
# she asks for the same sentence once more, without saying it again
_AGAIN = re.compile(
    r"\b(?:one more time|once more|try again|say (?:it|that)|(?:two|three|a few) (?:more )?times"
    r"|again)\b",
    re.IGNORECASE,
)
_WORD = re.compile(r"[\w']+", re.UNICODE)


def asked_sentence(teacher_english: str) -> str:
    """The sentence she asked them to say in this turn ('' if she asked for none)."""
    found: list[tuple[int, str]] = []
    for cue in _CUE_COLON.finditer(teacher_english):
        rest = teacher_english[cue.end() :].lstrip()
        quoted = _LEADING_QUOTE.match(rest)
        text = quoted.group(1) if quoted else _SENTENCE_END.split(rest, maxsplit=1)[0]
        found.append((cue.start(), text))
    found += [(m.start(), m.group(1)) for m in _CUE_QUOTED.finditer(teacher_english)]
    for _, text in sorted(found, reverse=True):  # the last one she asked for
        clean = text.strip().strip("\"“”'").rstrip(",;:").strip()
        if 0 < len(_WORD.findall(clean)) <= MAX_PRACTICE_WORDS:
            return clean
    return ""


def asks_again(teacher_english: str) -> bool:
    """ "Great! One more time." keeps the sentence she asked for before."""
    return bool(_AGAIN.search(teacher_english))


def times_said(model: str, heard: str) -> int:
    """How many times in a row the learner said the sentence (1..3): "say it two or three
    times" is one recording, and its sounds are compared with the sentence that many times."""
    target = {w.lower() for w in _WORD.findall(model)}
    if not target:
        return 1
    said = [w.lower() for w in _WORD.findall(heard)]
    # how often each of its words was heard; a word or two may be misheard in one of the tries
    counts = sorted(said.count(w) for w in target)
    return max(1, min(3, counts[len(counts) // 4]))


# ---------- what a lesson's practice showed ----------
MAX_WEAK_SHOWN = 3


@dataclass(frozen=True, slots=True)
class Practised:
    """One sentence the learner was asked to say, over all their tries in the lesson."""

    text: str
    tries: int
    first: int  # how clearly it was said the first time (%)
    last: int  # and the last time: what they reached after Emma's help
    weak: tuple[str, ...] = ()  # sounds still off in the last try, e.g. "θ→t"


def _key(text: str) -> str:
    return " ".join(w.lower() for w in _WORD.findall(text))


def practised(attempts: tuple[PronAttempt, ...]) -> tuple[Practised, ...]:
    """The measured tries of a lesson, one line per sentence, in the order first asked."""
    groups: dict[str, list[PronAttempt]] = {}
    for attempt in attempts:
        groups.setdefault(_key(attempt.text), []).append(attempt)
    return tuple(
        Practised(tries[0].text, len(tries), tries[0].percent, tries[-1].percent, tries[-1].weak)
        for key, tries in groups.items()
        if key
    )


def mean_percent(sentences: tuple[Practised, ...], *, first: bool = False) -> float | None:
    """How clearly the practised sentences were said, on average: at the end (what counts),
    or on the first try."""
    if not sentences:
        return None
    return sum(s.first if first else s.last for s in sentences) / len(sentences)


def weak_sounds(sentences: tuple[Practised, ...]) -> tuple[str, ...]:
    """The sounds most often still off at the end of the practice."""
    counts = Counter(sound for s in sentences for sound in s.weak)
    return tuple(sound for sound, _ in counts.most_common(MAX_WEAK_SHOWN))
