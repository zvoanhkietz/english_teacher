"""The app's own count of a mission played in rounds, told to Emma on every turn (pure).

Emma counted the rounds in her head. She said "that's eight questions" when six were marked,
the learner stopped, sure of having passed, and the lesson did not count (2026-12-05). The
line built here goes into the <ctx> of each turn (llm/message_builder.py): how many rounds
the app has, and whether the score passes, by the same sums the mission is judged with
(learner/challenges.py). The grader may still change a round after the lesson, so the score
is the score "so far".
"""

from __future__ import annotations

from dataclasses import replace

from tutor.learner.challenges import ROUND_MAX, SPARE_ROUNDS, Round, counted, result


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
