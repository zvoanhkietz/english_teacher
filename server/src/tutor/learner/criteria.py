"""What a mission asks of the learner, by the band of the skill it trains (pure).

The same kind of mission gets harder as the learner gets better: longer sentences to repeat,
longer and faster stories, fewer hints, a higher score to pass. The XP it pays does not grow
with it (learner/effort.py), so effort is harder to earn the better you are.

`judge` decides whether a finished mission was passed. It is the one place that decides it:
the roadmap, the XP and the report all read its result.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from tutor.learner.challenges import SCORED

HIGHEST_BAND = 3  # B2: beyond it the B2 demands stay (C1 and C2 learners are rare here)
EXCELLENT_MARGIN = 20  # this far above the pass mark is an excellent result
COMPLETE_MARGIN = 20  # played in full and this close below the pass mark: completed, not passed
FULL_LISTENING_FROM_BAND = 1  # from A2 a listening mission pays in full only with chat closed


@dataclass(frozen=True, slots=True)
class Criteria:
    """One row of the table: a kind of mission at one band."""

    rounds: int  # rounds to play (scored challenges)
    pass_score: int  # challenge score 0..100 needed to pass
    sentence_words: int = 0  # shadowing: longest model sentence
    story_words: int = 0  # listen_story: length of the story
    slow: bool = False  # listen_story: Emma speaks slowly
    need_right: int = 0  # listen_story: right answers needed (out of `rounds`)
    fast_ms: int = 0  # quick_fire: an answer this fast scores in full
    max_hints: int = 0  # vocab_guess: hints before the word is given away
    part_words: int = 0  # story_build: words for a part to score in full
    turns: int = 0  # conversation: learner turns needed
    talk_share: float = 0.0  # conversation: share of the talking that must be the learner's
    max_vi_turns: int = 0  # conversation: Vietnamese turns allowed


def _rows(*rows: Criteria) -> tuple[Criteria, ...]:
    return rows


# one row per band: A1, A2, B1, B2
TABLE: dict[str, tuple[Criteria, ...]] = {
    "shadowing": _rows(
        Criteria(6, 60, sentence_words=5),
        Criteria(6, 65, sentence_words=8),
        Criteria(8, 70, sentence_words=12),
        Criteria(8, 75, sentence_words=16),
    ),
    "listen_story": _rows(
        Criteria(3, 66, story_words=40, slow=True, need_right=2),
        Criteria(4, 75, story_words=70, slow=True, need_right=3),
        Criteria(5, 80, story_words=110, need_right=4),
        Criteria(5, 80, story_words=160, need_right=4),
    ),
    "quick_fire": _rows(
        Criteria(6, 60, fast_ms=4000),
        Criteria(8, 65, fast_ms=3000),
        Criteria(10, 70, fast_ms=3000),
        Criteria(10, 75, fast_ms=2500),
    ),
    "vocab_guess": _rows(
        Criteria(6, 60, max_hints=5),
        Criteria(6, 65, max_hints=4),
        Criteria(8, 70, max_hints=3),
        Criteria(8, 75, max_hints=3),
    ),
    "story_build": _rows(
        Criteria(4, 60, part_words=8),
        Criteria(4, 65, part_words=12),
        Criteria(5, 70, part_words=18),
        Criteria(5, 75, part_words=25),
    ),
    "clarify": _rows(Criteria(4, 60), Criteria(5, 65), Criteria(6, 70), Criteria(6, 75)),
    # A1 30%, A2 35% (decided 2026-12-05): at 35% and 40%, half the A1 and over a third of the
    # A2 conversations of real learners fell short, mostly because Emma's turns are long
    "free_talk": _rows(
        Criteria(0, 0, turns=6, talk_share=0.30, max_vi_turns=2),
        Criteria(0, 0, turns=8, talk_share=0.35, max_vi_turns=1),
        Criteria(0, 0, turns=10, talk_share=0.45),
        Criteria(0, 0, turns=12, talk_share=0.50),
    ),
}
TABLE["role_play"] = TABLE["free_talk"]


def criteria_for(mission_type: str | None, band: int) -> Criteria:
    rows = TABLE.get(mission_type or "", TABLE["free_talk"])
    return rows[max(0, min(HIGHEST_BAND, band))]


def is_scored(mission_type: str | None) -> bool:
    return mission_type in SCORED


@dataclass(frozen=True, slots=True)
class MissionFacts:
    """What happened in the lesson, as far as passing the mission goes."""

    challenge_score: int | None = None
    challenge_rounds: int = 0
    learner_turns: int = 0
    talk_share: float | None = None
    vi_turns: int = 0
    overall: int | None = None  # the lesson's score
    goal_reached: bool | None = None  # the grader's verdict on the mission's goal
    saw_text_share: float | None = None
    duration_s: float = 0.0
    graded: bool = False  # Claude graded the lesson (its quality checks apply)
    interaction: float | None = None  # Claude's interaction estimate (ability scale)
    mean_turn_words: float | None = None
    rounds_played: int = 0  # every round of the lesson (the score counts the ones asked for)


@dataclass(frozen=True, slots=True)
class MissionResult:
    passed: bool
    score: int  # what was achieved
    threshold: int  # what was needed
    excellent: bool = False
    abandoned: bool = False  # stopped before it could be judged
    reduced: bool = False  # a listening mission done with the transcript open: half the XP
    why_vi: str = ""  # one line for the learner
    void: bool = False  # Emma did not get through the rounds: not a try, nothing won or lost
    complete: bool = False  # done in full, just short of the pass mark: part of the XP, no loss


DROPPED_WHY = "Mất kết nối giữa buổi: buổi này không tính, bạn làm lại được"


def void_if_dropped(result: MissionResult, dropped: bool) -> MissionResult:
    """A lesson whose device dropped and never came back (session/parking.py) is not a try,
    unless it was passed before the drop: nothing is lost for what the network did. It is
    also "abandoned": the course (no exam attempt), the roadmap (can be taken again) and the
    practice days (not one) already read that as "not really tried"; void keeps the XP whole."""
    if not dropped or result.passed:
        return result
    return replace(result, void=True, abandoned=True, complete=False, why_vi=DROPPED_WHY)


# a conversation mission is passed by talking WELL, not only enough: longer turns from A2 up, and
# interaction at the band the mission was pitched at (Claude's estimate)
TALK_TURN_WORDS = (3, 5, 7, 10)  # A1, A2, B1, B2: words per turn on average

ABANDONED_ROUNDS_SHARE = 0.5  # fewer than half the rounds played: it was not really tried
ABANDONED_TURNS_SHARE = 0.5


def judge(
    mission_type: str | None,
    band: int,
    facts: MissionFacts,
    asked: Criteria | None = None,
    practice: bool = True,
) -> MissionResult:
    """Was the mission passed? `asked` replaces the table's row (an exam brings its own).
    `practice`: an everyday mission, which may also end "completed" or "not counted"; an exam
    is passed or it is not."""
    c = asked or criteria_for(mission_type, band)
    if is_scored(mission_type):
        return _judge_scored(mission_type or "", band, c, facts, practice)
    return _judge_talk(c, facts, band, practice)


def _counted_note(c: Criteria, f: MissionFacts) -> str:
    """Said when more rounds were played than the mission asked for."""
    if f.rounds_played <= c.rounds:
        return ""
    return f", tính {c.rounds} vòng tốt nhất trong {min(f.rounds_played, c.rounds + 2)} vòng đầu"


def _judge_scored(
    kind: str, band: int, c: Criteria, f: MissionFacts, practice: bool = True
) -> MissionResult:
    score = f.challenge_score or 0
    if practice and f.challenge_rounds < c.rounds <= f.learner_turns:
        # the learner answered as often as the mission has rounds: the rounds were Emma's to run
        why = (
            f"Emma mới hỏi {f.challenge_rounds}/{c.rounds} vòng: buổi này không tính, "
            "bạn làm lại được"
        )
        return MissionResult(False, score, c.pass_score, void=True, why_vi=why)
    if f.challenge_rounds < c.rounds * ABANDONED_ROUNDS_SHARE:
        why = f"Mới chơi {f.challenge_rounds}/{c.rounds} vòng"
        return MissionResult(False, score, c.pass_score, abandoned=True, why_vi=why)
    enough = f.challenge_rounds >= c.rounds
    passed = enough and score >= c.pass_score
    complete = practice and enough and not passed and score >= c.pass_score - COMPLETE_MARGIN
    if not enough:
        why = f"Chơi {f.challenge_rounds}/{c.rounds} vòng: chưa đủ số vòng"
    elif passed:
        why = f"Đạt {score} điểm (cần {c.pass_score})"
    elif complete:
        why = f"Hoàn thành: {score} điểm, cần {c.pass_score} để đạt"
    else:
        why = f"Được {score} điểm, cần {c.pass_score}"
    why += _counted_note(c, f) if enough else ""
    read = (
        kind == "listen_story"
        and band >= FULL_LISTENING_FROM_BAND
        and (f.saw_text_share is None or f.saw_text_share > 0)
    )
    return MissionResult(
        passed,
        score,
        c.pass_score,
        excellent=passed and score >= c.pass_score + EXCELLENT_MARGIN,
        reduced=passed and read,
        why_vi=why + (", nhưng có mở khung chat" if passed and read else ""),
        complete=complete,
    )


def talk_missing(c: Criteria, turns: int, share: float, vi_turns: int) -> list[str]:
    """What a conversation lacks in its numbers, for the learner. The verdict after the lesson
    and the count shown while it runs (learner/mission_progress.py) both say it in these
    words."""
    missing = []
    if turns < c.turns:
        missing.append(f"nói {turns}/{c.turns} lượt")
    if share < c.talk_share:
        missing.append(
            f"bạn nói {round(share * 100)}% thời gian (cần {round(c.talk_share * 100)}%)"
        )
    if vi_turns > c.max_vi_turns:
        missing.append(f"{vi_turns} lượt tiếng Việt (tối đa {c.max_vi_turns})")
    return missing


def short_answers(mean_turn_words: float | None, band: int) -> list[str]:
    """Answers shorter on average than the band asks, for the learner (or nothing)."""
    need_words = TALK_TURN_WORDS[max(0, min(HIGHEST_BAND, band))]
    if (mean_turn_words or 0.0) >= need_words:
        return []
    return [f"câu trả lời trung bình {mean_turn_words or 0:g} từ (cần {need_words})"]


def _talk_quality(f: MissionFacts, band: int) -> list[str]:
    """What a conversation lacked besides its length (only once Claude has graded it)."""
    if not f.graded:
        return []
    missing = short_answers(f.mean_turn_words, band)
    if f.interaction is None:
        missing.append("chưa đủ để chấm khả năng tương tác")
    elif f.interaction < band:
        missing.append("tương tác chưa tới trình độ của nhiệm vụ")
    if f.goal_reached is not True:
        missing.append("chưa đạt mục tiêu của nhiệm vụ")
    return missing


def _judge_talk(
    c: Criteria, f: MissionFacts, band: int = 0, practice: bool = True
) -> MissionResult:
    if f.learner_turns < c.turns * ABANDONED_TURNS_SHARE:
        why = f"Mới nói {f.learner_turns}/{c.turns} lượt"
        return MissionResult(False, f.overall or 0, 0, abandoned=True, why_vi=why)
    missing = talk_missing(c, f.learner_turns, f.talk_share or 0.0, f.vi_turns)
    carried = not missing  # they talked enough, in English: what is left is how well
    if f.graded:
        missing.extend(_talk_quality(f, band))
    elif f.goal_reached is False:
        missing.append("chưa đạt mục tiêu của nhiệm vụ")
    passed = not missing
    complete = practice and carried and not passed
    score = f.overall or 0
    threshold = round(c.talk_share * 100)
    if passed:
        why = "Đạt mọi yêu cầu"
    else:
        why = ("Hoàn thành, chưa đạt: " if complete else "Chưa đạt: ") + "; ".join(missing)
    return MissionResult(passed, score, threshold, why_vi=why, complete=complete)


# What a beginner's mission asks on top of its numbers. A1 learners met open questions ("What
# time do you wake up?") and stories of five numbers and could answer neither; the level rules
# of the prompt did not reach the missions (admin notes of 2026-12-04/05).
BEGINNER_BAND = 0
BEGINNER_HOW: dict[str, str] = {
    "listen_story": (
        " Beginner: the story has at most two numbers (a time, a price, an age), each in a"
        " short sentence of its own, and no dates. Each question gives two answers to choose"
        ' from ("Is the bag red or blue?").'
    ),
    "quick_fire": (
        ' Beginner: no open questions ("What...?", "What time...?", "Where...?"). The first two'
        ' are answered with yes or no ("Do you like cats?"); every one after them gives two'
        ' answers to choose from ("Is it hot or cold today?"). Choosing one of the two, or a'
        ' yes or no that fits, is a right answer: correct="yes".'
    ),
    "shadowing": (
        " Beginner: every sentence stays that short, the last ones too: never join the"
        " sentences into one long sentence at the end."
    ),
}

# How every lesson of an A1 learner is talked, a chat included: in a free chat a beginner still
# met "What do you eat for breakfast?" and questions about writing code (admin notes #94, #98).
BEGINNER_LEVEL = "A1"
# Steps of question, easiest first; down after a miss, up after two good answers: lessons of
# 2026-12-05 showed both sides. Children and weak listeners missed "black or white?" choices
# (answered "Yes, I do"), while an A1 adult who spoke whole sentences was kept on yes/no
# questions and asked to be pushed ("Emma can correct me during talking session?").
BEGINNER_TALK = (
    "a beginner. Ask in steps, easiest first: 1 a short sentence for them to say after you;"
    ' 2 yes or no ("Do you like cats?"); 3 two answers to choose from ("Cats or dogs?");'
    ' 4 "What/Who/Where...?" answered in one or two words ("What colour is it?");'
    ' 5 "Tell me one thing about...". Never "Why...?" or "How...?". Start at step 2, or at'
    " step 3 when skills says their listening is high A1 or above. After a question they did"
    ' not answer (silence, Vietnamese, "again?", or "yes" to a choice): the next one a step'
    " lower, shorter and in other words, never the same again. After two good answers in a"
    " row: one step higher, up to 5; a learner who copes must not stay on easy questions."
    " Talk about home, family, food and their day, not about the tasks of their job: they do"
    " not have those words yet."
)


def beginner_talk(level: str | None) -> str | None:
    """What Emma is told about talking to a learner of this CEFR `level` in the first <ctx>
    of a lesson (None: nothing beyond the level rules of her prompt)."""
    return BEGINNER_TALK if (level or "").upper() == BEGINNER_LEVEL else None


def describe_for_teacher(mission_type: str | None, band: int) -> str:
    """This mission at this band, for Emma (English): its numbers, and for a beginner how
    easy its questions are."""
    numbers = _numbers_for_teacher(mission_type, band)
    return numbers + (BEGINNER_HOW.get(mission_type or "", "") if band <= BEGINNER_BAND else "")


def _numbers_for_teacher(mission_type: str | None, band: int) -> str:
    c = criteria_for(mission_type, band)
    if mission_type == "shadowing":
        return f"{c.rounds} sentences, each at most {c.sentence_words} words."
    if mission_type == "listen_story":
        pace = "slowly" if c.slow else "at normal speed"
        return (
            f"The story is about {c.story_words} words, told {pace}; then exactly "
            f"{c.rounds} comprehension questions."
        )
    if mission_type == "quick_fire":
        return f"{c.rounds} questions."
    if mission_type == "vocab_guess":
        return f"{c.rounds} words; at most {c.max_hints} hints a word, then tell it."
    if mission_type == "story_build":
        return f"{c.rounds} parts; a good part is {c.part_words} words or more."
    if mission_type == "clarify":
        return f"{c.rounds} rounds."
    return f"Keep it going for at least {c.turns} learner turns and let them do the talking."


def describe_for_learner(mission_type: str | None, band: int, asked: Criteria | None = None) -> str:
    """What it takes to pass, for the learner (Vietnamese)."""
    c = asked or criteria_for(mission_type, band)
    if is_scored(mission_type):
        base = f"Chơi đủ {c.rounds} vòng và đạt từ {c.pass_score} điểm."
        if mission_type == "listen_story":
            base = f"Trả lời đúng ít nhất {c.need_right}/{c.rounds} câu hỏi."
            if band >= FULL_LISTENING_FROM_BAND:
                base += " Đóng khung chat suốt bài để được đủ XP."
        return base
    vi = (
        "không nói tiếng Việt"
        if c.max_vi_turns == 0
        else f"tối đa {c.max_vi_turns} lượt tiếng Việt"
    )
    words = TALK_TURN_WORDS[max(0, min(HIGHEST_BAND, band))]
    return (
        f"Nói ít nhất {c.turns} lượt, bạn nói từ {round(c.talk_share * 100)}% thời gian, {vi}; "
        f"mỗi câu trung bình từ {words} từ, và giám khảo AI thấy bạn đạt mục tiêu của nhiệm vụ."
    )
