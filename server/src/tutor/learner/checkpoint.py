"""Exams (pure): the test that opens the next band of one skill, and the placement test.

A skill stops at the top of its band (learner/competency.py `ceiling`) until its exam is
passed. The exam is the skill's own kind of drill at the demands of the NEXT band, with fixed
material and exam conditions: chat closed, no hints, no Vietnamese, no help from Emma.

The placement test is one mixed lesson for a new learner. It cannot be failed: it measures.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
from math import ceil
from statistics import median

from tutor.learner.challenges import Round
from tutor.learner.competency import SKILLS, SkillState, at_gate
from tutor.learner.criteria import HIGHEST_BAND, Criteria, MissionResult, criteria_for
from tutor.learner.dragon import stage_name
from tutor.learner.missions import EXAM_KINDS, SKILL_DRILL
from tutor.learner.report import CEFR_ORDER, AiReport
from tutor.learner.scoring import curve

CHECKPOINT, PLACEMENT, FINAL, BREAKTHROUGH = EXAM_KINDS
RETRY_DAYS = 3  # after a failed exam, the next try opens this many days later
PASS_EXTRA_ABOVE_TABLE = 10  # exams beyond B2 use the B2 demands with a higher pass mark
PLACEMENT_TURNS = 8  # learner turns that make a placement test complete
PLACEMENT_MIN_TURNS = 4  # fewer than this: it was given up
# A placement that shows too little English places no one (2026-12-05: a test drowned by the
# family talking and "I can't hear anything" placed a 7th-grader at A1 with zeros): it is not
# counted and can be taken again. At least this many learner turns in English ...
PLACEMENT_MIN_ENGLISH_TURNS = 5
# ... and the grader sure of at least this many skills (learner/evidence.py PLACEMENT_SURE)
PLACEMENT_MIN_SURE_SKILLS = 3
PLACEMENT_UNCLEAR_WHY = (
    "Chưa xếp lớp được: buổi này có quá ít câu tiếng Anh nghe rõ (có thể do tiếng ồn, người "
    "khác nói chen hoặc micro). Bạn làm lại bài xếp lớp ở chỗ yên tĩnh nhé, không bị trừ gì."
)

SKILL_VI = {
    "listening": "Nghe",
    "fluency": "Nói lưu loát",
    "grammar": "Ngữ pháp",
    "pronunciation": "Phát âm",
    "vocabulary": "Từ vựng",
    "interaction": "Tương tác",
}

# Fixed material by skill and by the band the exam opens (1 = A2 ... 4 = C1). Pools are larger
# than one exam needs, so a second try is not the same exam.
_SENTENCES = {
    1: "I get up at six every day. | My sister works in a small shop. | We went to the market "
    "yesterday. | Can you help me with this bag? | There are three books on the table. | "
    "He doesn't like cold weather. | What time does the bus leave? | I'd like a cup of tea.",
    2: "I have lived in this city for three years. | She usually takes the bus because it is "
    "cheaper. | If it rains tomorrow, we will stay at home. | Could you tell me where the "
    "station is? | I was cooking dinner when the phone rang. | They are thinking about "
    "moving to another country. | The weather was better than I expected. | I think the "
    "third one is the most interesting.",
    3: "Although the journey was long, the children didn't complain at all. | I would have "
    "called you earlier if I had known about the problem. | The report that she wrote last "
    "month has already been published. | We are supposed to finish the whole project by the "
    "end of the week. | He suggested thirty different ideas, but none of them were "
    "practical. | It's worth thinking carefully before you make such an important decision.",
    4: "Had the weather been slightly better, the ceremony would certainly have taken place "
    "outside. | What particularly surprised the researchers was how thoroughly the method "
    "had been tested. | She is thought to have turned down three other offers before "
    "accepting this one. | Regardless of the circumstances, the authorities should have "
    "informed the public earlier.",
}
_STORIES = {
    1: "A girl loses her cat in the park, asks three people, and finds it sleeping in a "
    "shop. | A boy misses the school bus and gets a ride with a neighbour.",
    2: "A traveller takes the wrong train, ends up in a small town and is helped by a baker. | "
    "A family plans a birthday surprise that almost goes wrong because of the rain.",
    3: "A new employee makes a mistake in an order, hides it at first, then tells the manager "
    "and solves it with a colleague. | Two friends disagree about selling an old family "
    "house and find a compromise.",
    4: "A town argues about closing its library to build a car park: give two opposing "
    "opinions and an unexpected result. | A scientist's result is doubted by her team until "
    "a younger colleague repeats the experiment.",
}
_GRAMMAR = {
    1: "past simple of common verbs, there is/are, can/can't, present simple questions",
    2: "present perfect with for/since, comparatives and superlatives, first conditional, "
    "past continuous",
    3: "second and third conditionals, passive voice, reported speech, relative clauses",
    4: "inversion, mixed conditionals, modal verbs in the past, passive reporting structures",
}
_WORDS = {
    1: "umbrella, kitchen, breakfast, ticket, weather, neighbour, bridge, hungry, cheap, "
    "library, pillow, wallet",
    2: "appointment, luggage, receipt, crowded, borrow, traffic, ingredient, schedule, "
    "nervous, discount, landlord, pharmacy",
    3: "deadline, compromise, reliable, postpone, shortage, convince, outcome, reluctant, "
    "refund, colleague, commute, anxious",
    4: "ambiguous, undermine, inevitable, drawback, thorough, bias, prioritise, plausible, "
    "resilient, scrutiny, trade-off, sceptical",
}
_SCENES = {
    1: "A man arrives home and finds his front door open.",
    2: "A woman on a train realises the bag next to her is not hers.",
    3: "Late at night, the office lights go out while one person is still working on "
    "something secret.",
    4: "On the day a small company should be sold, its founder receives an anonymous letter.",
}
_VAGUE = {
    1: "Let's meet there. | Bring the thing. | It's near that place. | Call him later. | "
    "I want the other one.",
    2: "Let's meet there later. | It costs about that much. | Put it with the others. | "
    "She said it's fine. | We need a few more. | Take the usual way.",
    3: "They changed it again. | Send it to the people we talked about. | It should be ready "
    "around then. | Do it the way we did last time. | He wasn't happy about the thing. | "
    "We need to sort out that issue first.",
    4: "The figures don't quite support that. | Management wants it handled differently. | "
    "There may be some consequences. | Let's revisit this at some point. | The client had "
    "certain concerns. | It depends on the other arrangement.",
}


@dataclass(frozen=True, slots=True)
class ExamTask:
    type: str  # the kind of mission it is played as
    title_en: str
    title_vi: str
    brief_en: str  # the fixed material, for Emma


@dataclass(frozen=True, slots=True)
class ExamGate:
    """Whether one skill's exam can be taken today."""

    skill: str
    target_band: int
    open: bool
    retry_on: date | None = None  # set while waiting after a failed try


def target_band(state: SkillState) -> int | None:
    """The band this skill's exam opens; None when there is no exam to take."""
    if state.secured_band is None or state.secured_band >= len(CEFR_ORDER) - 1:
        return None
    return state.secured_band + 1


def gate(skill: str, state: SkillState, today: date, last_failed: date | None) -> ExamGate | None:
    """The skill's exam, if it has reached the top of its band."""
    target = target_band(state)
    if target is None or not at_gate(state, today):
        return None
    retry = last_failed + timedelta(days=RETRY_DAYS) if last_failed else None
    if retry is not None and today < retry:
        return ExamGate(skill, target, False, retry)
    return ExamGate(skill, target, True)


def _material(skill: str, band: int) -> str:
    row = max(1, min(4, band))
    if skill == "pronunciation":
        return f"Use sentences from this pool, in any order, as they are: {_SENTENCES[row]}"
    if skill == "listening":
        return f"Tell ONE of these stories (your own words): {_STORIES[row]}"
    if skill == "grammar":
        return f"Every question must make them use one of: {_GRAMMAR[row]}."
    if skill == "vocabulary":
        return f"Take the words from this pool, in any order: {_WORDS[row]}."
    if skill == "fluency":
        return f"The opening scene is fixed: {_SCENES[row]}"
    return f"Use vague statements from this pool, in any order: {_VAGUE[row]}"


def exam_task(skill: str, band: int) -> ExamTask:
    """The exam that opens `band` (1 = A2 ... 5 = C2) of `skill`."""
    known = skill if skill in SKILLS else "fluency"
    level = CEFR_ORDER[max(0, min(len(CEFR_ORDER) - 1, band))]
    return ExamTask(
        SKILL_DRILL[known],
        f"{known.capitalize()} exam for {level}",
        f"Kiểm tra lên {level}: {SKILL_VI[known]}",
        _material(known, band),
    )


# The test climbs one step at a time and stops climbing where the learner stops coping. Told as
# one fixed script, it took an A1 child from "what's your name" straight to a 30-second story
# and a long sentence to read aloud (feedback 2026-12-02: "nhảy từ mức A1 lên câu chuyện kiểu B1").
# The test climbs to B2-C1 (2026-12-05: its top steps were about A2-B1, and a child was kept
# on the easy ones, so two children who spoke well were placed at A1)
PLACEMENT_TASK = ExamTask(
    "free_talk",
    "Placement test",
    "Bài xếp lớp",
    "A placement test of about 8 to 10 minutes, in four parts. It finds their level by "
    "climbing: every part starts easy and goes one step harder each time they manage the step "
    "before; when they fail a step twice (no answer, an answer in Vietnamese, or they say they "
    "do not understand), stop climbing in that part, say something kind and go on to the next "
    "part at its easy step. Never make them fail three times in a row. A child climbs the same "
    "way: a child who answers easily goes up too; only the topics stay a child's. "
    "1) Warm-up: two questions about them (name, age or what they like). "
    '2) Reading aloud, each sentence as <drill text="..."/> with "Say:" before it: 3-4 words '
    "(I like dogs.), then 5-7 words, then 8-11 words, then 12-16 words with a linking word "
    "(because, when, which), each only if the one before went well. "
    "3) Listening, each step only if they answered the one before: a story of two short "
    "sentences with one question whose answer is one word; then four or five sentences with "
    "two questions; then a 30-second story at normal speed with two questions about details; "
    "then a 45-second talk at natural speed with a twist or an opinion in it, and one question "
    "they can answer only by understanding why. "
    "4) Speaking, each step only if they managed the one before: two simple questions about "
    "their day; then a day they remember well, for about a minute, with two follow-ups; then "
    'their opinion on something they know, with reasons ("Is it better to ... or ...? Why?"), '
    "and one doubt of yours they must answer; then a question about something that is not real "
    'or not simple ("What would you change if ...?", "Some people say ..., what do you '
    'think?") and ask them to defend their view. '
    "Then thank them and end.",
)


FINAL_TURNS = 10  # learner turns that make a final exam complete
FINAL_POINT_PER_BAND = 50  # a skill one band above or below the goal moves its score this much
FINAL_AT_GOAL = 70  # a skill exactly at the start of the goal band scores the pass mark


def final_task(band: int) -> ExamTask:
    """The course's final exam: all six skills at the goal band, about 12 minutes."""
    level = CEFR_ORDER[max(0, min(len(CEFR_ORDER) - 1, band))]
    brief = (
        f"The final exam of a course whose goal is {level}: about 12 minutes, every part at "
        f"{level} level. 1) Two warm-up questions. 2) Reading aloud: four sentences typical of "
        f'{level}, each as <drill text="..."/> with "Say:" before it. 3) Listening: tell one '
        f"story of {level} length and speed, then three questions about it, each marked with "
        '<round kind="question" .../>. 4) Speaking: ask them to talk for about a minute on a '
        f"topic that {level} speakers handle (opinions, experiences, plans), then two follow-up "
        "questions. 5) Interaction: one short role play where they must ask for and give "
        "information. Then thank them and end."
    )
    return ExamTask("free_talk", f"Final exam ({level})", f"Thi cuối khoá {level}", brief)


FINAL_MIN_SKILLS = 4  # fewer skills measured: the exam is incomplete, not failed


FINAL_SKILL_FLOOR = 55  # no skill may lag behind this, whatever the average
EXAM_UNSURE_COST = 0.4  # bands taken off an estimate given with no confidence at all
EXAM_LISTENING_FROM = 2  # listening questions answered: they count next to Claude's estimate
_ROUND_PASS, _ROUND_SPAN = 60, 1.25  # a round score of 60 is the middle of the exam's band


def skill_scores(values: dict[str, float], band: int) -> dict[str, int]:
    """0..100 per measured skill: the start of the goal band scores 70, half a band above 95."""
    return {
        s: round(max(0.0, min(100.0, FINAL_AT_GOAL + (values[s] - band) * FINAL_POINT_PER_BAND)))
        for s in SKILLS
        if s in values
    }


def final_score(values: dict[str, float], band: int) -> int:
    """The average over the skills the exam measured."""
    per_skill = skill_scores(values, band)
    return round(sum(per_skill.values()) / len(per_skill)) if per_skill else 0


def exam_values(
    ai: AiReport | None,
    rounds: tuple[Round, ...],
    band: int,
    sounds: list[int],
    pron_curve: tuple[tuple[float, float], ...],
) -> dict[str, float]:
    """Where an exam puts each skill. An estimate Claude was unsure of counts lower; the
    listening questions (each checked after the exam) count next to its listening estimate;
    the sounds of three or more sentences read aloud are pronunciation."""
    values: dict[str, float] = (
        {e.skill: e.value - (1 - e.confidence) * EXAM_UNSURE_COST for e in ai.estimates}
        if ai is not None
        else {}
    )
    asked = [r for r in rounds if r.kind == "question"]
    if len(asked) >= EXAM_LISTENING_FROM:
        score = 100 * sum(r.points for r in asked) / sum(r.max_points for r in asked)
        heard = band + 0.5 + (score - _ROUND_PASS) / 100 * _ROUND_SPAN
        values["listening"] = (values["listening"] + heard) / 2 if "listening" in values else heard
    if len(sounds) >= 3:
        values["pronunciation"] = curve(sum(sounds) / len(sounds), pron_curve)
    return values


def judge_final(
    values: dict[str, float], band: int, learner_turns: int, pass_mark: int, excellent: int
) -> MissionResult:
    if learner_turns < FINAL_TURNS // 2:
        why = f"Mới nói {learner_turns}/{FINAL_TURNS} lượt"
        return MissionResult(False, 0, pass_mark, abandoned=True, why_vi=why)
    if len(values) < FINAL_MIN_SKILLS:
        why = f"Chưa đo đủ kỹ năng ({len(values)}/6): bài thi không được tính, thi lại được"
        return MissionResult(False, 0, pass_mark, abandoned=True, why_vi=why)
    per_skill = skill_scores(values, band)
    score = final_score(values, band)
    weakest = min(per_skill, key=lambda s: per_skill[s])
    lagging = per_skill[weakest] < FINAL_SKILL_FLOOR
    passed = score >= pass_mark and not lagging
    if passed:
        why = f"Đạt {score} điểm (cần {pass_mark})"
    elif lagging and score >= pass_mark:
        why = (
            f"Được {score} điểm, nhưng {SKILL_VI[weakest]} chỉ {per_skill[weakest]} "
            f"(mỗi kỹ năng cần từ {FINAL_SKILL_FLOOR})"
        )
    else:
        why = f"Được {score} điểm, cần {pass_mark}"
    return MissionResult(
        passed, score, pass_mark, excellent=passed and score >= excellent, why_vi=why
    )


def exam_criteria(mission_type: str, band: int) -> Criteria:
    """What the exam for `band` asks: that band's demands; past the table, a higher mark."""
    asked = criteria_for(mission_type, band)
    if band <= HIGHEST_BAND or asked.pass_score == 0:
        return asked
    score = min(95, asked.pass_score + PASS_EXTRA_ABOVE_TABLE)
    # a listening exam counts right answers: as many as the higher mark needs
    right = ceil(score * asked.rounds / 100) if asked.need_right else 0
    return replace(asked, pass_score=score, need_right=right)


def judge_placement(
    learner_turns: int, english_turns: int | None = None, sure_skills: int | None = None
) -> MissionResult:
    """A placement test measures: it is complete or it was given up, never failed. One that
    shows too little English (`english_turns`, or the grader sure of too few skills) is not
    counted at all: nothing is placed, nothing won or lost, and it can be taken again."""
    if learner_turns < PLACEMENT_MIN_TURNS:
        why = f"Mới nói {learner_turns}/{PLACEMENT_TURNS} lượt"
        return MissionResult(False, learner_turns, PLACEMENT_TURNS, abandoned=True, why_vi=why)
    unclear = (english_turns is not None and english_turns < PLACEMENT_MIN_ENGLISH_TURNS) or (
        sure_skills is not None and sure_skills < PLACEMENT_MIN_SURE_SKILLS
    )
    if unclear:
        return MissionResult(
            False, learner_turns, PLACEMENT_TURNS, void=True, why_vi=PLACEMENT_UNCLEAR_WHY
        )
    done = learner_turns >= PLACEMENT_TURNS
    why = "Đã xong bài xếp lớp" if done else f"Mới nói {learner_turns}/{PLACEMENT_TURNS} lượt"
    return MissionResult(done, learner_turns, PLACEMENT_TURNS, why_vi=why)


def void_if_read(result: MissionResult, saw_text_share: float | None) -> MissionResult:
    """An exam taken with the transcript open does not count."""
    if not result.passed or not saw_text_share:
        return result
    why = "Có mở khung chat trong bài kiểm tra: kết quả không được tính"
    return replace(result, passed=False, excellent=False, why_vi=why)


# ---------- the breakthrough: from one band into the next ----------
READY_WITHIN = 0.70  # every skill this far into the band (70 of its 100 points) opens it


@dataclass(frozen=True, slots=True)
class SkillReady:
    skill: str
    points: int  # today's value, 0..600 (None-like 0 when not measured)
    needed: int  # the points it must reach
    measured: bool

    @property
    def ready(self) -> bool:
        return self.measured and self.points >= self.needed


@dataclass(frozen=True, slots=True)
class Breakthrough:
    """Whether the exam into the next band can be taken, and what is still missing."""

    to_band: int  # the band it opens (1 = A2 ...)
    xp_full: bool
    skills: tuple[SkillReady, ...]
    retry_on: date | None  # set while a failed try is waited out
    # their recent lessons were graded a level above the bar (ahead_of): no need to fill it
    ahead: bool = False

    @property
    def skills_ready(self) -> bool:
        return all(s.ready for s in self.skills)

    @property
    def open(self) -> bool:
        return (self.xp_full or self.ahead) and self.skills_ready and self.retry_on is None


# A learner placed too low (2026-12-05: two children placed at A1 by a placement test that went
# wrong) waited for a whole XP bar before the exam that moves them up. When the grader puts
# them a level above their bar in AHEAD_LESSONS of their last AHEAD_OF lessons, the exam opens
# without the bar full (its skills must still be ready).
AHEAD_OF = 3
AHEAD_LESSONS = 2


def ahead_of(realm: int, lessons: tuple[tuple[float, ...], ...]) -> bool:
    """Whether the newest lessons' graded levels (one tuple of skill values per lesson,
    newest first) are a level above the `realm` bar often enough."""
    above = 0
    for values in lessons[:AHEAD_OF]:
        if values and median(values) >= realm + 1:
            above += 1
    return above >= AHEAD_LESSONS


def breakthrough(
    states: dict[str, SkillState],
    realm: int,
    xp_full: bool,
    today: date,
    last_failed: date | None,
    recent: tuple[tuple[float, ...], ...] = (),
) -> Breakthrough | None:
    """The breakthrough out of `realm` (None at the top band). It opens once the band's XP bar
    is full and all six skills are measured and at least 70 points into the band."""
    from tutor.learner.competency import decayed, is_measured, points

    if realm >= len(CEFR_ORDER) - 2:  # C1 is the last bar; C2 is the finish
        return None
    needed = points(realm + READY_WITHIN)
    skills = tuple(
        SkillReady(
            s,
            points(decayed(states[s], today)) if s in states else 0,
            needed,
            s in states and is_measured(states[s]),
        )
        for s in SKILLS
    )
    retry = last_failed + timedelta(days=RETRY_DAYS) if last_failed else None
    waiting = retry if retry and today < retry else None
    return Breakthrough(realm + 1, xp_full, skills, waiting, ahead_of(realm, recent))


def breakthrough_task(band: int) -> ExamTask:
    """The exam into `band`: all six skills, at that band (as the course's final exam)."""
    level = CEFR_ORDER[max(0, min(len(CEFR_ORDER) - 1, band))]
    task = final_task(band)
    title_vi = f"Thi lên {stage_name(band)} ({level})"
    return ExamTask(task.type, f"Breakthrough exam into {level}", title_vi, task.brief_en)
