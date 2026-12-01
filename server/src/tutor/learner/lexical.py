"""How rich the learner's vocabulary was in one lesson (pure).

Two numbers that do not depend on how long the lesson was:
- MTLD ("measure of textual lexical diversity"): how many words in a row the learner speaks, on
  average, before they have repeated themselves so much that the share of different words falls
  below 0.72. Unlike the plain share of different words it does not shrink as a text grows.
- the share of their different words that lie outside roughly the 3,000 most common words of
  English (Zipf frequency below 4.5 in the `wordfreq` lists, Apache-2.0 code, CC BY-SA data).
  Names, numbers and words the lists do not know (often mis-hearings) are left out.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

MTLD_TTR = 0.72
MIN_MTLD_WORDS = 50  # shorter texts give a meaningless number
MIN_FACTOR_WORDS = 10
COMMON_ZIPF = 4.5  # at or above: among roughly the 3,000 most common words
_WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")

Zipf = Callable[[str], float]


@dataclass(frozen=True, slots=True)
class LexicalStats:
    words: int = 0
    distinct: int = 0
    mtld: float | None = None
    rare_share: float | None = None  # of the distinct words the frequency list knows


def tokens(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _factors(words: Sequence[str]) -> float:
    """How many times the running share of different words falls to the threshold."""
    count = 0.0
    seen: set[str] = set()
    length = 0
    for word in words:
        length += 1
        seen.add(word)
        if length >= MIN_FACTOR_WORDS and len(seen) / length <= MTLD_TTR:
            count += 1
            seen, length = set(), 0
    if length:  # the unfinished stretch counts for the part of the way it got
        ttr = len(seen) / length
        count += (1 - ttr) / (1 - MTLD_TTR)
    return count


def mtld(words: Sequence[str]) -> float | None:
    if len(words) < MIN_MTLD_WORDS:
        return None
    forward, backward = _factors(words), _factors(list(reversed(words)))
    # no repetition at all: the measure has no upper end, the length of the text stands in
    values = [len(words) / f if f > 0 else float(len(words)) for f in (forward, backward)]
    return round(sum(values) / len(values), 1)


def _default_zipf(word: str) -> float:
    from wordfreq import zipf_frequency

    return float(zipf_frequency(word, "en"))


def lexical_stats(texts: Sequence[str], zipf: Zipf | None = None) -> LexicalStats:
    """`texts`: what the learner said in English, turn by turn."""
    words = [w for text in texts for w in tokens(text)]
    if not words:
        return LexicalStats()
    lookup = zipf or _default_zipf
    known = {w: z for w in set(words) if (z := lookup(w)) > 0}
    rare = sum(1 for z in known.values() if z < COMMON_ZIPF)
    share = round(rare / len(known), 3) if known else None
    return LexicalStats(len(words), len(set(words)), mtld(words), share)
