"""Dictionary-style IPA for the notebook's flash cards, American English.

misaki (Kokoro's own G2P, already installed) writes the sounds. Two things are changed so the
result reads like a learner's dictionary:
- a few of misaki's private letters become plain IPA ("I" -> "aɪ", "ʤ" -> "dʒ", "ɹ" -> "r");
- each stress mark moves from before the vowel to the start of its syllable.
So "pɹˈIsᵻz" becomes "ˈpraɪsɪz". A phrase misaki cannot read gives "", never a guess.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from functools import lru_cache

log = logging.getLogger(__name__)

STRESS = "ˈˌ"
UNKNOWN = "❓"
MAX_IPA_TEXT = 60

# misaki's own letters -> the IPA a dictionary prints
LETTERS = {
    "A": "eɪ",
    "I": "aɪ",
    "O": "oʊ",
    "Q": "əʊ",
    "W": "aʊ",
    "Y": "ɔɪ",
    "ʤ": "dʒ",
    "ʧ": "tʃ",
    "ᵊ": "ə",
    "ᵻ": "ɪ",
    "ɐ": "ə",
    "T": "t",
    "ɾ": "t",
    "ɹ": "r",
}
VOWELS = frozenset("aeiouæɑɒɔəɛɜɪʊʌAIOQWYᵊᵻɐ")
# two consonants that may start an English syllable (misaki's letters)
ONSETS = frozenset(
    [c + "ɹ" for c in "pbtdkɡfθʃ"]
    + [c + "l" for c in "pbkɡfs"]
    + [c + "w" for c in "tdkɡsθ"]
    + [c + "j" for c in "pbfvhkɡmn"]
    + ["s" + c for c in "ptkmnf"]
)
ONSETS3 = frozenset({"spɹ", "stɹ", "skɹ", "spl", "skw", "spj", "skj"})


def _onset(consonants: str, at_word_start: bool) -> int:
    """How many of the consonants before a stressed vowel start its syllable."""
    if at_word_start:
        return len(consonants)
    if consonants[-3:] in ONSETS3:
        return 3
    if consonants[-2:] in ONSETS:
        return 2
    return min(1, len(consonants))


def _move_stress(word: str) -> str:
    out = ""
    for ch in word:
        if ch not in STRESS:
            out += ch
            continue
        tail = len(out)
        while tail > 0 and out[tail - 1] not in VOWELS and out[tail - 1] not in STRESS:
            tail -= 1
        consonants = out[tail:]
        take = _onset(consonants, tail == 0) if consonants else 0
        cut = len(out) - take
        out = out[:cut] + ch + out[cut:]
    return out


def dictionary_ipa(phonemes: str) -> str:
    """misaki's phonemes for a phrase -> dictionary IPA ("" when a word was unknown)."""
    if not phonemes.strip() or UNKNOWN in phonemes:
        return ""
    words = (_move_stress(w) for w in phonemes.split())
    return " ".join("".join(LETTERS.get(ch, ch) for ch in w) for w in words)


_lock = threading.Lock()
_g2p: Callable[[str], tuple[str, object]] | None = None


def _load() -> Callable[[str], tuple[str, object]]:
    global _g2p
    with _lock:
        if _g2p is None:
            from misaki import en  # ~3 s the first time: load it off the event loop

            _g2p = en.G2P(trf=False, british=False, fallback=None)
        return _g2p


@lru_cache(maxsize=4096)
def ipa_of(text: str) -> str:
    """The IPA of a word or phrase ("" when it cannot be read). Blocking: call in a thread."""
    clean = " ".join(text.split())[:MAX_IPA_TEXT]
    if not clean:
        return ""
    try:
        phonemes, _ = _load()(clean)
    except Exception:  # an odd phrase must not break the notebook: it just has no IPA
        log.warning("no IPA for %r", clean, exc_info=True)
        return ""
    return dictionary_ipa(phonemes or "")
