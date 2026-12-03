"""What Claude says about one lesson (`AiReport`). Claude's output is untrusted: every string is
clipped, every list is cut to size and a malformed skill estimate is dropped here, instead of
failing the whole report."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

Cefr = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
CEFR_ORDER: tuple[str, ...] = ("A1", "A2", "B1", "B2", "C1", "C2")


def _clip(limit: int) -> BeforeValidator:
    def run(value: Any) -> Any:
        return " ".join(value.split())[:limit] if isinstance(value, str) else value

    return BeforeValidator(run)


def _first(limit: int) -> BeforeValidator:
    return BeforeValidator(lambda value: value[:limit] if isinstance(value, list) else value)


Short = Annotated[str, _clip(200)]
Rating = Annotated[int, Field(ge=1, le=5)]


class _Report(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")


class AiMistake(_Report):
    kind: Annotated[str, _clip(20)] = "grammar"
    said: Short = ""
    better: Short
    why_vi: Short = ""


class NewWord(_Report):
    en: Annotated[str, _clip(60)]
    vi: Annotated[str, _clip(120)] = ""


class SkillRating(_Report):
    skill_id: Annotated[str, _clip(60)]
    rating: Rating


MissionType = Literal[
    "free_talk",
    "role_play",
    "listen_story",
    "shadowing",
    "vocab_guess",
    "quick_fire",
    "story_build",
    "clarify",
]


class TopicIdea(_Report):
    type: MissionType = "free_talk"
    skill_id: Annotated[str, _clip(60)] = ""
    title_en: Annotated[str, _clip(80)]
    title_vi: Annotated[str, _clip(80)]
    brief_en: Annotated[str, _clip(300)] = ""
    why_vi: Annotated[str, _clip(160)] = ""
    source: Literal["roadmap", "review", "interest"] = "interest"


FeedbackKind = Literal["issue", "problem", "improve", "enhance"]


class AppFeedback(_Report):
    """Something the app's owner should know from this lesson (never a grade of the learner)."""

    kind: FeedbackKind
    area: Annotated[str, _clip(40)] = (
        ""  # e.g. listening, speed, hints, mission, speech_recognition
    )
    text_vi: Annotated[str, _clip(240)]
    quote: Annotated[str, _clip(200)] = ""  # a short line from the transcript that shows it


def _usable_notes(value: Any) -> Any:
    """Keep the well-formed notes; a bad one never fails the whole grade."""
    if not isinstance(value, list):
        return []
    kinds = {"issue", "problem", "improve", "enhance"}
    return [
        n
        for n in value
        if isinstance(n, dict) and n.get("kind") in kinds and str(n.get("text_vi") or "").strip()
    ]


EstimatedSkill = Literal["listening", "fluency", "grammar", "vocabulary", "interaction"]
ESTIMATED_SKILLS: tuple[str, ...] = ("listening", "fluency", "grammar", "vocabulary", "interaction")
# where inside the band: just reached it, solidly there, close to the next one
WITHIN: dict[str, float] = {"low": 0.17, "mid": 0.5, "high": 0.83}
# the old relative ratings 1..5, still found in reports graded before the competency scale
LEGACY_RATINGS = ("range", "accuracy", "fluency", "interaction", "coherence", "comprehension")


class SkillEstimate(_Report):
    """Where the learner really is in one skill, from one lesson (absolute, not relative)."""

    skill: EstimatedSkill
    level: Cefr
    within: Literal["low", "mid", "high"] = "mid"
    confidence: Annotated[float, Field(ge=0, le=1)] = 0.5
    evidence_vi: Annotated[str, _clip(160)] = ""

    @property
    def value(self) -> float:
        """On the ability scale of learner/competency.py: band index + place in the band."""
        return CEFR_ORDER.index(self.level) + WITHIN[self.within]


def _usable_estimates(value: Any) -> Any:
    """Keep the first well-formed estimate of each skill; drop the rest instead of failing."""
    if not isinstance(value, list):
        return value
    kept: dict[str, Any] = {}
    for item in value:
        skill = item.get("skill") if isinstance(item, dict) else getattr(item, "skill", None)
        level = item.get("level") if isinstance(item, dict) else getattr(item, "level", None)
        if skill in ESTIMATED_SKILLS and level in CEFR_ORDER and skill not in kept:
            kept[skill] = item
    return list(kept.values())


RoundVerdict = Literal["right", "partly", "wrong"]


class RoundCheck(_Report):
    """The grader's own verdict on one round Emma scored live (1 = the first round listed)."""

    round: Annotated[int, Field(ge=1, le=50)]
    verdict: RoundVerdict
    why_vi: Annotated[str, _clip(160)] = ""


def _usable_checks(value: Any) -> Any:
    """Keep the first well-formed verdict of each round; a bad one never fails the grade."""
    if not isinstance(value, list):
        return []
    kept: dict[int, Any] = {}
    for item in value:
        if not isinstance(item, dict):
            continue
        number, verdict = item.get("round"), item.get("verdict")
        if (
            isinstance(number, int)
            and 1 <= number <= 50
            and verdict in ("right", "partly", "wrong")
        ):
            kept.setdefault(number, item)
    return list(kept.values())


MAX_TOPICS = 3
MAX_APP_NOTES = 2


class AiReport(_Report):
    """What Claude says about one lesson: an absolute estimate per skill, and words for the
    learner. (Pronunciation is never estimated here: Claude cannot hear it.)"""

    estimates: Annotated[list[SkillEstimate], BeforeValidator(_usable_estimates)] = Field(
        default_factory=list
    )
    # legacy: ratings relative to the learner's level; read from old reports, never asked for
    range: Rating | None = None
    accuracy: Rating | None = None
    fluency: Rating | None = None
    interaction: Rating | None = None
    coherence: Rating | None = None
    comprehension: Rating | None = None
    cefr: Cefr
    confidence: Annotated[float, Field(ge=0, le=1)] = 0.5
    summary_vi: Annotated[str, _clip(600)]
    strengths_vi: Annotated[list[Short], _first(3)] = Field(default_factory=list)
    focus_vi: Annotated[list[Short], _first(3)] = Field(default_factory=list)
    mistakes: Annotated[list[AiMistake], _first(8)] = Field(default_factory=list)
    new_words: Annotated[list[NewWord], _first(8)] = Field(default_factory=list)
    facts: Annotated[list[Annotated[str, _clip(160)]], _first(5)] = Field(default_factory=list)
    recap_en: Annotated[str, _clip(300)] = ""
    mission_done: bool | None = None
    # the grader's verdict on each challenge round Emma scored live: it decides the points
    round_checks: Annotated[list[RoundCheck], BeforeValidator(_usable_checks)] = Field(
        default_factory=list
    )
    skill_ratings: Annotated[list[SkillRating], _first(8)] = Field(default_factory=list)
    # one idea per source (roadmap, review, interest): more were asked for until 2026-12-03 and
    # were a fifth of what a grading wrote, most of them never used
    next_topics: Annotated[list[TopicIdea], _first(MAX_TOPICS)] = Field(default_factory=list)
    app_feedback: Annotated[
        list[AppFeedback], BeforeValidator(_usable_notes), _first(MAX_APP_NOTES)
    ] = Field(default_factory=list)
    cost_usd: float = 0.0  # what this grading cost (set by the app, never asked of Claude)
    # its tokens: input, output, cache read, cache write (set by the app, like the cost)
    tokens: tuple[int, int, int, int] = (0, 0, 0, 0)


def json_schema() -> dict[str, Any]:
    """AiReport's JSON schema with every `$ref` inlined (structured output wants one object)."""
    schema = AiReport.model_json_schema()
    defs = schema.pop("$defs", {})

    def inline(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return inline(defs[node["$ref"].split("/")[-1]])
            return {k: inline(v) for k, v in node.items() if k != "title"}
        if isinstance(node, list):
            return [inline(v) for v in node]
        return node

    out = dict(inline(schema))
    hidden = {*LEGACY_RATINGS, "cost_usd", "tokens"}
    out["properties"] = {k: v for k, v in out["properties"].items() if k not in hidden}
    out["required"] = [*(k for k in out.get("required", []) if k != "estimates"), "estimates"]
    return out
