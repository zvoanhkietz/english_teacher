"""From one graded lesson to evidence about the six skills (pure).

Each piece of evidence is a value on the ability scale and a weight: how far it can be trusted.
The weight is what makes the scale strict: the same performance counts for less when the source
is less sure, when the learner had help, when they read instead of listening, or when there was
too little speech to judge.

    weight = source x conditions x sample

Anchors of the curves (words per minute, % of clear sounds -> ability) are first estimates;
scripts/spikes/calibrate_competency.py compares them with the grader on stored lessons.

Grammar has no measured evidence of its own. The number of mistakes noticed per 100 words
(LessonMetrics.errors_per_100) looks like one, but it only counts what was noticed: speech
recognition tidies a learner's grammar up and Emma corrects sparingly, so "no mistakes noticed"
would read as near-perfect grammar. The grader is told the number instead and judges with it.
"""

from __future__ import annotations

from dataclasses import dataclass

from tutor.learner.challenges import Round
from tutor.learner.challenges import result as challenge_result
from tutor.learner.competency import MAX_ABILITY, Evidence, clamp, level_value
from tutor.learner.metrics import LessonMetrics
from tutor.learner.report import AiReport
from tutor.learner.scoring import curve

# how far each source can be trusted
SOURCE_EXAM = 1.0
SOURCE_CHALLENGE = 0.8  # rounds scored by the app itself
SOURCE_AI_MISSION = 0.6  # the grader's estimate in a lesson with a mission
SOURCE_MEASURED = 0.5  # numbers measured on this Mac
SOURCE_AI_FREE = 0.4  # the grader's estimate in free talk
SOURCE_LEGACY = 0.3  # lessons graded before the competency scale
SOURCE_PLACEMENT = 0.8  # the placement test: a first guess from one lesson, not an exam
# an estimate the grader was unsure of starts lower, up to half a band: better to climb than to
# be placed too high on a first guess
PLACEMENT_UNSURE_COST = 0.5
# a placement estimate less sure than this is left out (it placed by nothing but doubt)
PLACEMENT_SURE = 0.4

HELP_FACTOR = 0.85  # each hint or Vietnamese turn
HELP_FLOOR = 0.4
READING_COST = 0.7  # listening with the transcript open is worth 30%
FULL_SAMPLE_WORDS = 120  # fewer learner words than this: proportionally less weight
FULL_ROUNDS = 4
FULL_PRON_ATTEMPTS = 4

# the skill each kind of mission gives challenge evidence for
MISSION_SKILL = {
    "free_talk": "interaction",
    "role_play": "interaction",
    "listen_story": "listening",
    "shadowing": "pronunciation",
    "vocab_guess": "vocabulary",
    "quick_fire": "grammar",
    "story_build": "fluency",
    "clarify": "interaction",
}
SPEAKING_SKILLS = frozenset({"fluency", "grammar", "vocabulary", "interaction"})

PASS_SCORE = 60  # a challenge scored this is the middle of the band it was pitched at
SCORE_SPAN = 1.25  # 100 points: half a band above the middle; 0 points: three quarters below
# (learner words per minute, ability)
WPM_CURVE = ((40.0, 0.3), (70.0, 1.0), (95.0, 2.0), (115.0, 3.0), (135.0, 4.0), (155.0, 5.0))
# (words per minute while speaking, pauses left out; ability)
ARTICULATION_CURVE = (
    *((60.0, 0.3), (90.0, 1.0), (115.0, 2.0)),
    *((135.0, 3.0), (155.0, 4.0), (175.0, 5.0)),
)
# (words between two pauses, ability)
RUN_CURVE = ((1.5, 0.3), (3.0, 1.0), (5.0, 2.0), (7.5, 3.0), (10.0, 4.0), (14.0, 5.0))
# (MTLD, ability) and (share of different words outside the ~3,000 most common, ability)
MTLD_CURVE = ((15.0, 0.3), (28.0, 1.0), (42.0, 2.0), (58.0, 3.0), (75.0, 4.0), (95.0, 5.0))
RARE_CURVE = ((0.0, 0.3), (0.04, 1.0), (0.09, 2.0), (0.15, 3.0), (0.22, 4.0), (0.3, 5.0))
# (% of sounds said clearly in practice sentences, ability)
PRON_CURVE = ((40.0, 0.3), (60.0, 1.0), (75.0, 2.0), (85.0, 3.0), (92.0, 4.0), (97.0, 5.0))
_WITHIN_VI = {"low": "mới vào", "mid": "giữa chừng", "high": "sắp xong"}


@dataclass(frozen=True, slots=True)
class EvidenceInput:
    metrics: LessonMetrics
    ai: AiReport | None = None
    rounds: tuple[Round, ...] = ()
    mission_type: str | None = None
    band: int = 1  # the band the mission was pitched at
    pron_percents: tuple[int, ...] = ()  # one per measured practice sentence
    pron_weak: tuple[str, ...] = ()  # the sounds most often off, e.g. "θ→t"
    exam: bool = False
    placement: bool = False  # the placement test: one lesson's guess, trusted like a challenge

    @property
    def saw_text_share(self) -> float:
        """Share of the learner's turns answered with the transcript on screen. Not recorded
        (old lessons, old clients) counts as always: reading is assumed until shown otherwise."""
        share = self.metrics.saw_text_share
        return 1.0 if share is None else share


def help_factor(metrics: LessonMetrics, count_hints: bool = True) -> float:
    helped = metrics.vi_turns + (metrics.hints if count_hints else 0)
    return max(HELP_FLOOR, HELP_FACTOR**helped)


def sample_factor(words: int) -> float:
    return clamp(words / FULL_SAMPLE_WORDS, 0.0, 1.0)


def listening_factor(saw_text_share: float) -> float:
    return 1.0 - READING_COST * clamp(saw_text_share, 0.0, 1.0)


def _conditions(skill: str, data: EvidenceInput, count_hints: bool = True) -> float:
    factor = help_factor(data.metrics, count_hints)
    if skill == "listening":
        return factor * listening_factor(data.saw_text_share)
    if skill in SPEAKING_SKILLS:
        return factor * sample_factor(data.metrics.words)
    return factor


def _from_grader(data: EvidenceInput) -> list[Evidence]:
    if data.ai is None:
        return []
    source, trust = ("exam", SOURCE_EXAM) if data.exam else ("ai_free", SOURCE_AI_FREE)
    if not data.exam and data.mission_type:
        source, trust = "ai_mission", SOURCE_AI_MISSION
    if data.placement:
        trust = SOURCE_PLACEMENT
    out = []
    for e in data.ai.estimates:
        if data.placement and e.confidence < PLACEMENT_SURE:
            continue  # too unsure to place anyone by (it was pulled to zero: 2026-12-05)
        weight = trust * (0.5 + 0.5 * e.confidence) * _conditions(e.skill, data)
        value = e.value - (1 - e.confidence) * PLACEMENT_UNSURE_COST if data.placement else e.value
        detail = e.evidence_vi or f"Ước lượng {e.level} ({_WITHIN_VI[e.within]})"
        out.append(Evidence(e.skill, round(max(0.0, value), 3), round(weight, 3), source, detail))
    return out


def _from_challenge(data: EvidenceInput) -> list[Evidence]:
    skill = MISSION_SKILL.get(data.mission_type or "")
    scored = challenge_result(data.rounds)
    # shadowing rounds are judged by the measured sounds instead (below)
    if scored is None or skill is None or skill == "pronunciation":
        return []
    value = data.band + 0.5 + (scored.score - PASS_SCORE) / 100 * SCORE_SPAN
    in_game_hints = data.mission_type == "vocab_guess"  # hints already cost points there
    trust = SOURCE_EXAM if data.exam else SOURCE_CHALLENGE
    weight = (
        trust
        * clamp(scored.rounds / FULL_ROUNDS, 0.0, 1.0)
        * help_factor(data.metrics, count_hints=not in_game_hints)
        * (listening_factor(data.saw_text_share) if skill == "listening" else 1.0)
    )
    detail = f"Thử thách {scored.score} điểm ({scored.rounds} vòng)"
    source = "exam" if data.exam else "challenge"
    return [Evidence(skill, clamp(value, 0.0, MAX_ABILITY), round(weight, 3), source, detail)]


def _from_sounds(data: EvidenceInput) -> list[Evidence]:
    if not data.pron_percents:
        return []
    mean = sum(data.pron_percents) / len(data.pron_percents)
    trust = SOURCE_EXAM if data.exam else SOURCE_MEASURED
    weight = trust * clamp(len(data.pron_percents) / FULL_PRON_ATTEMPTS, 0.0, 1.0)
    detail = f"Âm rõ {round(mean)}% qua {len(data.pron_percents)} câu luyện đọc"
    if data.pron_weak:
        detail += "; hay lệch: " + ", ".join(data.pron_weak[:3])
    source = "exam" if data.exam else "measured"
    return [Evidence("pronunciation", curve(mean, PRON_CURVE), round(weight, 3), source, detail)]


def _from_speech(data: EvidenceInput) -> list[Evidence]:
    """Fluency: speed while speaking and how long they keep going between pauses. Lessons
    recorded before word timing was kept have only words per minute."""
    m = data.metrics
    if m.words == 0:
        return []
    weight = round(SOURCE_MEASURED * _conditions("fluency", data), 3)
    if m.articulation_wpm is not None and m.mean_run_words is not None:
        speed = curve(m.articulation_wpm, ARTICULATION_CURVE)
        runs = curve(m.mean_run_words, RUN_CURVE)
        detail = f"{round(m.articulation_wpm)} từ/phút khi nói, mỗi mạch {m.mean_run_words:g} từ"
        return [Evidence("fluency", round((speed + runs) / 2, 3), weight, "measured", detail)]
    if m.wpm is None:
        return []
    detail = f"{round(m.wpm)} từ/phút"
    return [Evidence("fluency", curve(m.wpm, WPM_CURVE), weight, "measured", detail)]


def _from_words(data: EvidenceInput) -> list[Evidence]:
    """Vocabulary: how varied their words were and how many lie outside the most common."""
    m = data.metrics
    values, notes = [], []
    if m.mtld is not None:
        values.append(curve(m.mtld, MTLD_CURVE))
        notes.append(f"độ đa dạng từ {m.mtld:g}")
    if m.rare_share is not None and m.words >= FULL_SAMPLE_WORDS / 2:
        values.append(curve(m.rare_share, RARE_CURVE))
        notes.append(f"{round(m.rare_share * 100)}% từ ít gặp")
    if not values:
        return []
    weight = round(SOURCE_MEASURED * _conditions("vocabulary", data), 3)
    value = round(sum(values) / len(values), 3)
    return [Evidence("vocabulary", value, weight, "measured", ", ".join(notes))]


def lesson_evidence(data: EvidenceInput) -> tuple[Evidence, ...]:
    """Everything one lesson says about the six skills; evidence of no weight is left out."""
    found = [
        *_from_grader(data),
        *_from_challenge(data),
        *_from_sounds(data),
        *_from_speech(data),
        *_from_words(data),
    ]
    return tuple(e for e in found if e.weight > 0)


# the old relative ratings (1..5, 3 = what the level asks) and the skill each one spoke about
LEGACY_SKILL = {
    "comprehension": "listening",
    "fluency": "fluency",
    "accuracy": "grammar",
    "range": "vocabulary",
    "interaction": "interaction",
}
LEGACY_STEP = 0.33  # one rating point is a third of a band


def legacy_evidence(ai: AiReport, level: str | None) -> tuple[Evidence, ...]:
    """Evidence from a report graded before the competency scale: each relative rating is
    placed around the middle of the level the lesson was graded at. Trusted least of all."""
    middle = level_value(level or ai.cefr, 0.5)
    out = []
    for name, skill in LEGACY_SKILL.items():
        rating = getattr(ai, name)
        if rating is None:
            continue
        value = clamp(middle + (rating - 3) * LEGACY_STEP, 0.0, MAX_ABILITY)
        out.append(
            Evidence(skill, round(value, 3), SOURCE_LEGACY, "legacy", f"Buổi cũ: {rating}/5")
        )
    return tuple(out)
