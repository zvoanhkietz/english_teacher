"""The app's own count of a mission, told to Emma on every turn (pure): the rounds of a mission
played in rounds, the turns and the share of the talking of a conversation mission.

Emma counted the rounds in her head. She said "that's eight questions" when six were marked,
the learner stopped, sure of having passed, and the lesson did not count (2026-12-05). The
line built here goes into the <ctx> of each turn (llm/message_builder.py): how many rounds
the app has, and whether the score passes, by the same sums the mission is judged with
(learner/challenges.py). The grader may still change a round after the lesson, so the score
is the score "so far".

A conversation mission asks for turns and for a share of the talking. Emma knew only the
turns: "you've had six turns", the learner stopped, and the mission had not passed, at 34% of
the talking where 35% passes (2026-12-05). `Talk` counts both as the report will.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from tutor.learner.challenges import ROUND_MAX, SPARE_ROUNDS, Round, counted, result
from tutor.learner.criteria import (
    HIGHEST_BAND,
    TALK_TURN_WORDS,
    Criteria,
    short_answers,
    talk_missing,
)
from tutor.learner.metrics import talk_share


def _score(rounds: tuple[Round, ...], asked: int) -> int:
    judged = result(counted(rounds, asked), asked)
    return judged.score if judged is not None else 0


def _one_more(rounds: tuple[Round, ...], right: bool) -> tuple[Round, ...]:
    """The rounds with one more, fully right or fully wrong, of the kind played so far."""
    last = rounds[-1] if rounds else Round("", "", ROUND_MAX)
    if last.percent is not None:  # shadowing: a round is a share, not points
        return (*rounds, replace(last, percent=100 if right else 0, solved=right))
    return (*rounds, replace(last, points=last.max_points if right else 0, solved=right))


def _after_last(rounds: tuple[Round, ...], asked: int, pass_score: int, spare: bool) -> str:
    """What the one round still to play decides. `spare`: it is the last round there is, so
    a mission it does not save has not passed (before that, spare rounds may still save it)."""
    if_right = _score(_one_more(rounds, True), asked) >= pass_score
    if_wrong = _score(_one_more(rounds, False), asked) >= pass_score
    missed = "not passed" if spare else "not passed yet"
    if if_right and if_wrong:
        return "After it the goal is reached either way."
    if if_right:
        return f"After it: the goal is reached if it is right, {missed} if it is wrong."
    return f"After it the mission has {missed} either way."


def rounds_line(rounds: tuple[Round, ...], asked: int, pass_score: int | None) -> str | None:
    """What Emma is told of the rounds: how many of the `asked` are marked, and with a
    `pass_score` (an everyday mission, not an exam) whether the score passes. None for a
    lesson that is not played in rounds."""
    if asked <= 0:
        return None
    done = len(rounds)
    if done < asked:
        line = f"{done} of {asked} rounds marked; {asked - done} more to play"
        if asked - done == 1 and pass_score is not None:
            line += ". " + _after_last(rounds, asked, pass_score, spare=False)
        return line
    line = f"all {asked} rounds marked"
    if pass_score is None:
        return line
    score = _score(rounds, asked)
    line += f"; score so far {score}, {pass_score} passes"
    if score >= pass_score:
        return line + ": the goal is reached"
    spare = asked + SPARE_ROUNDS - done
    if spare <= 0:
        return line + ": not passed, and no round is left to replace one"
    if spare > 1:
        return line + f": not passed yet; up to {spare} more rounds may replace the worst ones"
    line += ": not passed yet; up to 1 more round may replace the worst one. "
    return line + _after_last(rounds, asked, pass_score, spare=True)


# what Emma still says before a lesson ends (the question whether to go on, or the warning that
# it has not passed, and her goodbye): about this many words, counted as said already
CLOSING_WORDS = 30


@dataclass(frozen=True, slots=True)
class Talk:
    """The talking of the running lesson, counted the way its report will count it
    (learner/metrics.py from the turns the recorder keeps, learner/service.py)."""

    turns: int = 0  # learner turns
    seconds: float = 0.0  # the learner's speaking time
    words: int = 0  # the learner's words
    vi_turns: int = 0  # learner turns in Vietnamese
    teacher_words: int = 0
    # the newest learner turn (seconds, words, Vietnamese), until Emma has answered it: a
    # learner who goes on talking takes it back and it comes again, whole
    last: tuple[float, int, bool] | None = None

    def heard(self, text: str, seconds: float, lang: str) -> Talk:
        """One learner turn."""
        if not text.strip():
            return self
        words, vietnamese = len(text.split()), lang == "vi"
        return replace(
            self,
            turns=self.turns + 1,
            seconds=self.seconds + seconds,
            words=self.words + words,
            vi_turns=self.vi_turns + vietnamese,
            last=(seconds, words, vietnamese),
        )

    def taken_back(self) -> Talk:
        """The learner kept talking: the turn just heard is not a turn of its own."""
        if self.last is None:
            return self
        seconds, words, vietnamese = self.last
        return replace(
            self,
            turns=self.turns - 1,
            seconds=self.seconds - seconds,
            words=self.words - words,
            vi_turns=self.vi_turns - vietnamese,
            last=None,
        )

    def answered(self, *said: str) -> Talk:
        """What Emma said in one turn (her English, her Vietnamese)."""
        words = sum(len(part.split()) for part in said)
        if words == 0:
            return self
        return replace(self, teacher_words=self.teacher_words + words, last=None)

    @property
    def share(self) -> float:
        """The learner's share of the talking as it will stand if the lesson closes now: Emma
        still asks whether to go on and says goodbye, and those words count as hers. Without
        them a share shown as just enough was short in the report."""
        return talk_share(self.seconds, self.teacher_words + CLOSING_WORDS) or 0.0

    @property
    def mean_words(self) -> float:
        return round(self.words / self.turns, 1) if self.turns else 0.0


def talk_line(talk: Talk, asked: Criteria | None, band: int) -> str | None:
    """What Emma is told of a conversation mission: whether its numbers are reached, what is
    missing, and the learner's turns and share of the talking against what the mission asks
    at its `band` (learner/criteria.py judges the same numbers after the lesson). None for a
    lesson that asks for no turns."""
    if asked is None or asked.turns <= 0:
        return None
    have, need = round(talk.share * 100), round(asked.talk_share * 100)
    count = (
        f"{talk.turns} of {asked.turns} learner turns; with your goodbye counted, {have}% of"
        f" the talking is the learner's, {need}% passes"
    )
    if talk.vi_turns > asked.max_vi_turns:
        return (
            f"this try can no longer pass: {talk.vi_turns} learner turns in Vietnamese, at most"
            f" {asked.max_vi_turns} pass ({count})"
        )
    short = []
    if talk.turns < asked.turns:
        left = asked.turns - talk.turns
        short.append(f"{left} more learner turn{'s' if left > 1 else ''} to go")
    if talk.share < asked.talk_share:
        short.append(f"the learner talks too little ({have}% of the talking, {need}% passes)")
    if talk.turns >= asked.turns and short_answers(talk.mean_words, band):
        words = TALK_TURN_WORDS[max(0, min(HIGHEST_BAND, band))]
        short.append(
            f"their answers are too short ({talk.mean_words:g} words on average, {words} pass)"
        )
    if short:
        return f"not passed yet: {'; '.join(short)}. So far: {count}"
    return f"the numbers are reached ({count}); how well they talked is judged after the lesson"


def talk_missing_vi(talk: Talk, asked: Criteria, band: int) -> str:
    """What the conversation still lacks, for the learner, in the words of the verdict
    (learner/criteria.py); "" once its numbers are reached."""
    missing = talk_missing(asked, talk.turns, talk.share, talk.vi_turns)
    if talk.turns >= asked.turns:
        missing = [*missing, *short_answers(talk.mean_words, band)]
    return "; ".join(missing)
