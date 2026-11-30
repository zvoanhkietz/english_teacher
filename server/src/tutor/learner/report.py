"""What Claude says about one lesson (`AiReport`). Claude's output is untrusted: every string is
clipped and every list is cut to size here, instead of failing the whole report."""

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


class AiReport(_Report):
    """Ratings are 1..5 on the CEFR spoken-language criteria."""

    range: Rating
    accuracy: Rating
    fluency: Rating
    interaction: Rating
    coherence: Rating
    comprehension: Rating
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
    skill_ratings: Annotated[list[SkillRating], _first(8)] = Field(default_factory=list)
    next_topics: Annotated[list[TopicIdea], _first(5)] = Field(default_factory=list)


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

    return dict(inline(schema))
