"""Pronunciation scoring (pure, numpy): how well each sound of a known sentence was said.

A phoneme recogniser (CTC) says, for every 20 ms of audio, how likely each sound is. The sounds
the sentence should contain are laid over the audio (forced alignment), and each sound scores the
share of probability that went to it, or to a sound that counts as the same, in its own frames.

Two choices keep it fair to a learner with an accent:
- only English sounds compete. The recogniser knows hundreds of sounds from many languages and
  often picks a foreign neighbour for an accented vowel ("i" for "iː"); with those removed, the
  probability falls to the nearest English sound.
- sounds a native speaker also swaps freely count as the same (`SAME`): the flap in "water" is
  a /t/ or a /d/, the vowels of "cot" and "caught" merge, "happy" ends in a short or long i.

Detectors like this miss errors and raise false alarms (they are trained on native speech), so
a result is a hint for another try, never a verdict. Measured on this Mac: correct speech from
two voices scored every sound above 0.5; swapped sounds (sh→s, r→l, th→t, a dropped final
consonant, live→leave) scored below 0.05; th→s and dh→z were missed.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

FloatArray = np.ndarray[tuple[int, ...], np.dtype[np.float64]]

# Every sound espeak's American English uses (and the recogniser knows), in a fixed order.
EN_PHONES: tuple[str, ...] = (
    *("aɪ", "aɪə", "aɪɚ", "aʊ", "b", "d", "dʒ", "eɪ", "f", "h", "i", "iə", "iː", "j", "k"),
    *("l", "m", "n", "n̩", "oʊ", "p", "r", "s", "t", "tʃ", "uː", "v", "w", "z", "æ", "ð"),
    *("ŋ", "ɐ", "ɑː", "ɑːɹ", "ɔ", "ɔɪ", "ɔː", "ɔːɹ", "ə", "əl", "ɚ", "ɛ", "ɛɹ", "ɜː", "ɡ"),
    *("ɪ", "ɪɹ", "ɹ", "ɾ", "ʃ", "ʊ", "ʊɹ", "ʌ", "ʒ", "ʔ", "θ", "ᵻ"),
)

# Sounds that count as the same when judging a learner.
SAME: tuple[frozenset[str], ...] = (
    frozenset({"ɾ", "t", "d"}),  # the flap of "water", "better"
    frozenset({"ə", "ʌ", "ɐ", "ᵻ"}),  # weak vowels
    frozenset({"ɪ", "ᵻ", "i"}),  # short i, and the end of "happy"
    frozenset({"iː", "i"}),
    frozenset({"ɚ", "ɜː", "ɹ"}),  # r-coloured vowels
    frozenset({"ɑː", "ɔː", "ɔ"}),  # cot / caught
    frozenset({"l", "əl"}),
    frozenset({"n", "n̩"}),
    frozenset({"t", "ʔ"}),  # the stop in "button", "what"
    frozenset({"ɹ", "r"}),
)

GOOD = 0.5  # a sound at or above this was clearly said
WEAK = 0.15  # between: unsure; below: another sound, or none, was heard
DROPPED_BLANK = 0.5  # this much "no sound" in its frames: the sound was left out
BLANK = 0  # column of "no sound" in the English view


@dataclass(frozen=True, slots=True)
class PhoneScore:
    ipa: str
    score: float  # 0..1
    # what was most likely there instead: the same sound when it was good, "" when left out
    heard: str

    @property
    def credit(self) -> float:
        return 1.0 if self.score >= GOOD else 0.5 if self.score >= WEAK else 0.0


@dataclass(frozen=True, slots=True)
class WordScore:
    word: str
    phones: tuple[PhoneScore, ...]

    @property
    def score(self) -> float:
        if not self.phones:
            return 1.0
        return sum(p.credit for p in self.phones) / len(self.phones)


@dataclass(frozen=True, slots=True)
class PronResult:
    text: str
    words: tuple[WordScore, ...]

    @property
    def percent(self) -> int:
        phones = [p for w in self.words for p in w.phones]
        if not phones:
            return 0
        return round(100 * sum(p.credit for p in phones) / len(phones))


def same_as(phone: str) -> frozenset[str]:
    """`phone` and every sound that counts as the same."""
    out = {phone}
    for group in SAME:
        if phone in group:
            out |= group
    return frozenset(out)


def english_view(logprobs: FloatArray, columns: Sequence[int]) -> FloatArray:
    """Keep the recogniser's `columns` (blank first, then EN_PHONES) and renormalise each frame."""
    kept = np.asarray(logprobs, dtype=np.float64)[:, list(columns)]
    return np.asarray(kept - np.logaddexp.reduce(kept, axis=1, keepdims=True))


def forced_align(view: FloatArray, targets: Sequence[int]) -> tuple[tuple[int, ...], ...]:
    """The frames of each target sound on the best path through `view` (CTC Viterbi).

    `targets` are columns of the view. Returns one tuple of frame numbers per target; all empty
    when the audio is too short to hold every sound.
    """
    frames, count = view.shape[0], len(targets)
    # the same sound twice in a row needs a frame of silence between the two
    doubled = sum(1 for a, b in itertools.pairwise(targets) if a == b)
    if count == 0 or frames < count + doubled:
        return tuple(() for _ in targets)
    states = [BLANK]
    for target in targets:
        states += [target, BLANK]
    states_arr = np.asarray(states)
    n = len(states)
    # a sound may be entered straight from the sound before it, unless it is the same sound
    can_skip = np.zeros(n, dtype=bool)
    can_skip[2:] = (states_arr[2:] != BLANK) & (states_arr[2:] != states_arr[:-2])
    never = -1e18
    best = np.full(n, never)
    best[0], best[1] = view[0, states[0]], view[0, states[1]]
    came_from = np.zeros((frames, n), dtype=np.int8)
    for t in range(1, frames):
        step = np.concatenate(([never], best[:-1]))
        skip = np.where(can_skip, np.concatenate(([never, never], best[:-2])), never)
        options = np.stack((best, step, skip))
        choice = options.argmax(axis=0)
        came_from[t] = choice
        best = options[choice, np.arange(n)] + view[t, states_arr]
    state = n - 1 if best[n - 1] >= best[n - 2] else n - 2
    held: list[list[int]] = [[] for _ in targets]
    for t in range(frames - 1, -1, -1):
        if state % 2 == 1:
            held[state // 2].append(t)
        state -= int(came_from[t, state])
    return tuple(tuple(reversed(h)) for h in held)


def score_phones(view: FloatArray, phones: Sequence[str]) -> tuple[PhoneScore, ...]:
    """Score each of `phones` (names from EN_PHONES, in spoken order) against `view`."""
    column = {name: i + 1 for i, name in enumerate(EN_PHONES)}
    spans = forced_align(view, [column[p] for p in phones])
    out: list[PhoneScore] = []
    for i, (phone, span) in enumerate(zip(phones, spans, strict=True)):
        if not span:
            out.append(PhoneScore(phone, 0.0, ""))
            continue
        post = np.exp(view[list(span)])
        accepted = [column[p] for p in same_as(phone)]
        score = float(post[:, accepted].sum(axis=1).mean())
        if score >= GOOD:
            out.append(PhoneScore(phone, round(score, 3), phone))
            continue
        sounds = post.mean(axis=0)
        heard = EN_PHONES[int(sounds[1:].argmax())]
        neighbours = {phones[j] for j in (i - 1, i + 1) if 0 <= j < len(phones)}
        # nothing there, or only the tail of the sound next to it: the sound was left out
        left_out = sounds[BLANK] >= DROPPED_BLANK or (heard in neighbours and score < WEAK)
        out.append(PhoneScore(phone, round(score, 3), "" if left_out else heard))
    return tuple(out)


def assemble(
    text: str, words: Sequence[tuple[str, Sequence[str]]], scores: Sequence[PhoneScore]
) -> PronResult:
    """Group the flat `scores` back into the `words` they belong to."""
    out: list[WordScore] = []
    at = 0
    for word, phones in words:
        out.append(WordScore(word, tuple(scores[at : at + len(phones)])))
        at += len(phones)
    return PronResult(text, tuple(out))
