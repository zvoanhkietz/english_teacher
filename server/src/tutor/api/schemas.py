"""REST request/response shapes (camelCase on the wire) and the response envelope."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from tutor.api.course_schemas import AccessOut, CourseOut
from tutor.errors import TutorError
from tutor.learner.badges import badge as find_badge
from tutor.learner.badges import catalog
from tutor.learner.checkpoint import Breakthrough
from tutor.learner.competency import points
from tutor.learner.competency_service import CompetencyView, SkillView
from tutor.learner.curriculum import skill as find_skill
from tutor.learner.effort import (
    DAILY_HALF_XP,
    FLOORS,
    KIND_XP,
    WEEKLY_QUEST_XP,
    AppliedXp,
    GameState,
    QuestView,
    bar,
    is_full,
    mission_kind,
    realm_xp,
    reserve,
    xp_needed,
)
from tutor.learner.exam_service import ExamsView
from tutor.learner.game_service import GameView
from tutor.learner.goal import GoalView
from tutor.learner.lesson_marks import LessonMark
from tutor.learner.missions import Mission, can_retry
from tutor.learner.models import Lesson, Mistake, Profile, Turn
from tutor.learner.notebook import Notebook
from tutor.learner.progress import DayProgress
from tutor.learner.report import CEFR_ORDER
from tutor.learner.roadmap import RoadmapView
from tutor.learner.service import HomeView, LessonDetail
from tutor.learner.sqlite_competency import EvidenceRow
from tutor.learner.sqlite_game import EarnedBadge, LedgerRow

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
MAX_PAGE_SIZE = 50


class _Api(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)


GoalLevel = Literal["A2", "B1", "B2", "C1"]
StartLevel = Literal["A1", "A2", "B1", "B2", "C1"]


class ProfileIn(_Api):
    name: Name
    kind: Literal["adult", "child"] = "adult"
    occupation: ShortText = ""
    interests: ShortText = ""
    daily_goal_min: int = Field(default=10, ge=5, le=60)
    keep_audio: bool = False
    goal_cefr: GoalLevel | None = None
    goal_months: int = Field(default=4, ge=1, le=12)
    commit_days: int = Field(default=5, ge=3, le=7)
    # the level the learner says they are at: no placement test (None: they take it). An admin
    # may also fix it (to try Emma at a level): every skill placed there at once
    start_cefr: StartLevel | None = None
    fixed_level: bool = False


class ProfilePatch(_Api):
    name: Name | None = None
    kind: Literal["adult", "child"] | None = None
    occupation: ShortText | None = None
    interests: ShortText | None = None
    daily_goal_min: int | None = Field(default=None, ge=5, le=60)
    keep_audio: bool | None = None
    goal_cefr: GoalLevel | None = None
    goal_months: int | None = Field(default=None, ge=1, le=12)
    commit_days: int | None = Field(default=None, ge=3, le=7)


class ProfileOut(_Api):
    id: str
    name: str
    kind: str
    occupation: str
    interests: str
    daily_goal_min: int
    cefr: str | None
    created_at: str
    keep_audio: bool
    goal_cefr: str | None
    goal_months: int
    commit_days: int

    @classmethod
    def of(cls, p: Profile) -> ProfileOut:
        return cls(
            id=p.id,
            name=p.name,
            kind=p.kind,
            occupation=p.occupation,
            interests=p.interests,
            daily_goal_min=p.daily_goal_min,
            cefr=p.cefr,
            created_at=p.created_at,
            keep_audio=p.keep_audio,
            goal_cefr=p.goal_cefr,
            goal_months=p.goal_months,
            commit_days=p.commit_days,
        )


class LessonOut(_Api):
    id: str
    profile_id: str
    started_at: str
    ended_at: str | None
    duration_s: float
    status: str
    learner_turns: int
    learner_seconds: float
    recap: str
    cefr: str | None
    overall: float | None
    speaking: float | None
    listening: float | None
    summary_vi: str | None
    focus_vi: tuple[str, ...]
    parts: dict[str, int] = {}  # what the score is made of (fluency, accuracy, ...), 0..100
    # for the history list (learner/lesson_marks.py); left out elsewhere
    mission_title_vi: str | None = None
    mission_type: str | None = None
    exam: bool = False
    xp: int | None = None
    outcome: str | None = None

    @classmethod
    def of(cls, x: Lesson, mark: LessonMark | None = None) -> LessonOut:
        ai = (x.report or {}).get("ai") or {}
        scored = ((x.report or {}).get("scores") or {}).get("parts") or {}
        m = mark or LessonMark()
        return cls(
            mission_title_vi=m.title_vi,
            mission_type=m.mission_type,
            exam=m.exam,
            xp=m.xp,
            outcome=m.outcome,
            parts={
                str(name): round(max(0.0, min(100.0, float(value))))
                for name, value in scored.items()
                if isinstance(value, int | float)
            },
            id=x.id,
            profile_id=x.profile_id,
            started_at=x.started_at,
            ended_at=x.ended_at,
            duration_s=x.duration_s,
            status=x.status,
            learner_turns=x.learner_turns,
            learner_seconds=x.learner_seconds,
            recap=x.recap,
            cefr=x.cefr,
            overall=x.overall,
            speaking=x.speaking,
            listening=x.listening,
            summary_vi=x.summary_vi,
            focus_vi=tuple(str(f) for f in ai.get("focus_vi") or ())[:3],
        )


class TurnOut(_Api):
    seq: int
    who: str
    lang: str
    text: str
    interrupted: bool

    @classmethod
    def of(cls, t: Turn) -> TurnOut:
        return cls(seq=t.seq, who=t.who, lang=t.lang, text=t.text, interrupted=t.interrupted)


class MistakeOut(_Api):
    kind: str
    said: str
    better: str
    why_vi: str

    @classmethod
    def of(cls, m: Mistake) -> MistakeOut:
        return cls(kind=m.kind, said=m.said, better=m.better, why_vi=m.why_vi)


class MissionOut(_Api):
    id: str
    type: str
    skill_id: str
    skill_title_vi: str
    title_en: str
    title_vi: str
    why_vi: str
    source: str
    status: str
    kind: str  # drill | standard | long | maintenance | placement | checkpoint
    xp: int  # what it pays when passed
    band: int | None  # the band it was pitched at; null until it starts
    due_on: str | None  # set for the three missions of a day
    slot: int | None
    target_skill: str
    tries: int = 0  # how often it was played and not passed
    can_retry: bool = False  # failed: may be tried again on its day

    @classmethod
    def of(cls, m: Mission) -> MissionOut:
        target = find_skill(m.skill_id)
        kind = m.kind or mission_kind(m.type)
        return cls(
            kind=kind,
            xp=m.xp or KIND_XP[kind],
            band=m.band,
            due_on=m.due_on,
            slot=m.slot,
            target_skill=m.target_skill,
            tries=m.tries,
            can_retry=can_retry(m),
            id=m.id,
            type=m.type,
            skill_id=m.skill_id,
            skill_title_vi=target.title_vi if target else "",
            title_en=m.title_en,
            title_vi=m.title_vi,
            why_vi=m.why_vi,
            source=m.source,
            status=m.status,
        )


class GameSummaryOut(_Api):
    level: int  # the floor of the band's bar, 1..10
    xp: int  # XP into that floor
    xp_needed: int  # one floor
    realm: str  # the band whose bar it is ("B1")
    floors: int = FLOORS
    bar: int  # XP filled into the band's bar
    bar_needed: int  # the whole bar
    full: bool  # the bar is full: the breakthrough waits on the skills
    reserve: int = 0  # XP held past a full bar (learner/effort.py RESERVE_SHARE)
    streak: int
    best_streak: int
    total_xp: int  # everything ever earned, never lowered by a level change

    @classmethod
    def of(cls, g: GameState) -> GameSummaryOut:
        return cls(
            total_xp=g.total_xp,
            level=g.level,
            xp=min(g.xp, xp_needed(g.realm)),  # the reserve is told apart, below
            xp_needed=xp_needed(g.realm),
            realm=CEFR_ORDER[g.realm or 0],
            bar=min(bar(g.level, g.xp, g.realm), realm_xp(g.realm)),
            bar_needed=realm_xp(g.realm),
            full=is_full(g),
            reserve=reserve(g),
            streak=g.streak,
            best_streak=g.best_streak,
        )


class LedgerOut(_Api):
    lesson_id: str | None
    reason: str
    detail: str
    delta: int  # what the rule asked for
    applied: int  # what really moved (a penalty stops at 0)
    level_after: int
    xp_after: int
    at: str
    mission_id: str | None = None

    @classmethod
    def of(cls, r: LedgerRow) -> LedgerOut:
        return cls(
            mission_id=r.mission_id,
            lesson_id=r.lesson_id,
            reason=r.reason,
            detail=r.detail,
            delta=r.delta_requested,
            applied=r.delta_applied,
            level_after=r.level_after,
            xp_after=r.xp_after,
            at=r.created_at,
        )

    @classmethod
    def applied_now(cls, a: AppliedXp, at: str) -> LedgerOut:
        return cls(
            lesson_id=None,
            reason=a.change.reason,
            detail=a.change.detail,
            delta=a.change.delta,
            applied=a.applied,
            level_after=a.level_after,
            xp_after=a.xp_after,
            at=at,
        )


class BadgeOut(_Api):
    id: str
    title_vi: str
    description_vi: str
    icon: str
    earned_at: str | None
    xp: int = 0  # paid once, when earned
    # a tiered badge: its family, land (0 = A1 ... 4 = C1), tier name, goal, family group
    family: str | None = None
    tier: int | None = None
    tier_name: str | None = None
    goal: int | None = None
    group: str | None = None

    @classmethod
    def of(cls, badge_id: str, earned_at: str | None) -> BadgeOut | None:
        b = find_badge(badge_id)
        if b is None:
            return None
        return cls(
            id=b.id,
            title_vi=b.title_vi,
            description_vi=b.description_vi,
            icon=b.icon,
            earned_at=earned_at,
            xp=b.xp,
            family=b.family,
            tier=b.tier,
            tier_name=b.tier_name,
            goal=b.goal,
            group=b.group,
        )

    @classmethod
    def many(cls, earned: tuple[EarnedBadge, ...]) -> tuple[BadgeOut, ...]:
        out = (cls.of(e.badge_id, e.earned_at) for e in earned)
        return tuple(b for b in out if b is not None)


class QuestOut(_Api):
    """This week's quest: each pair is (done, needed)."""

    days: tuple[int, int]
    missions: tuple[int, int]
    minutes: tuple[int, int]
    done: bool
    reward: int
    commit_days: int

    @classmethod
    def of(cls, q: QuestView, commit_days: int) -> QuestOut:
        return cls(
            days=q.days,
            missions=q.missions,
            minutes=q.minutes,
            done=q.done,
            reward=WEEKLY_QUEST_XP,
            commit_days=commit_days,
        )


class GameOut(_Api):
    summary: GameSummaryOut
    badges: tuple[BadgeOut, ...]  # every badge; earned_at is null for the ones not yet earned
    ledger: tuple[LedgerOut, ...]
    quest: QuestOut | None
    # each badge family's measure ("lessons": 23), for the progress to its next tier
    progress: dict[str, float] = Field(default_factory=dict)

    @classmethod
    def of(cls, v: GameView) -> GameOut:
        earned = {b.badge_id: b.earned_at for b in v.badges}
        shown = [b.id for b in catalog(v.state.level)]
        shown += [b for b in earned if b not in shown]
        badges = (BadgeOut.of(i, earned.get(i)) for i in shown)
        return cls(
            summary=GameSummaryOut.of(v.state),
            badges=tuple(b for b in badges if b is not None),
            ledger=tuple(LedgerOut.of(r) for r in v.ledger),
            quest=QuestOut.of(v.quest, v.commit_days) if v.quest else None,
            progress={k: round(x, 1) for k, x in v.facts.items()},
        )


class AbilityOut(_Api):
    skill: str
    points: int  # 0..600, today's value (decay included)
    band: str
    measured: bool  # False: still being measured; the number must not be shown
    declining: bool
    at_gate: bool
    lost: int
    last_evidence_on: str | None

    @classmethod
    def of(cls, v: SkillView) -> AbilityOut:
        return cls(
            skill=v.skill,
            points=v.points,
            band=v.band,
            measured=v.measured,
            declining=v.declining,
            at_gate=v.at_gate,
            lost=v.lost,
            last_evidence_on=v.last_evidence_on.isoformat() if v.last_evidence_on else None,
        )


class CompetencyOut(_Api):
    """What the learner can do: six skills and the overall level (never mixed with XP)."""

    skills: tuple[AbilityOut, ...]
    overall: int | None
    band: str | None

    @classmethod
    def of(cls, v: CompetencyView) -> CompetencyOut:
        return cls(skills=tuple(AbilityOut.of(s) for s in v.skills), overall=v.overall, band=v.band)


SkillName = Literal["listening", "fluency", "grammar", "pronunciation", "vocabulary", "interaction"]


class ExamIn(_Api):
    kind: Literal["placement", "breakthrough"] = "placement"


class SkillReadyOut(_Api):
    skill: str
    points: int
    needed: int
    measured: bool
    ready: bool


class BreakthroughOut(_Api):
    """The way into the next band: open once the XP bar is full and every skill is ready."""

    to_band: str  # "B1"
    open: bool
    xp_full: bool
    ahead: bool  # graded a level above the bar lately: open without the bar full
    skills_ready: bool
    skills: tuple[SkillReadyOut, ...]
    retry_on: str | None  # waiting after a failed try

    @classmethod
    def of(cls, b: Breakthrough) -> BreakthroughOut:
        return cls(
            to_band=CEFR_ORDER[b.to_band],
            open=b.open,
            xp_full=b.xp_full,
            ahead=b.ahead,
            skills_ready=b.skills_ready,
            skills=tuple(
                SkillReadyOut(
                    skill=s.skill,
                    points=s.points,
                    needed=s.needed,
                    measured=s.measured,
                    ready=s.ready,
                )
                for s in b.skills
            ),
            retry_on=b.retry_on.isoformat() if b.retry_on else None,
        )


class ExamsOut(_Api):
    placement: bool  # the placement test can be taken
    breakthrough: BreakthroughOut | None  # None at the top band

    @classmethod
    def of(cls, v: ExamsView) -> ExamsOut:
        way = BreakthroughOut.of(v.breakthrough) if v.breakthrough else None
        return cls(placement=v.placement_open, breakthrough=way)


class EvidenceOut(_Api):
    """What one lesson showed about one skill, and what that did to it."""

    skill: str
    source: str
    detail: str
    weight: float
    value: int  # where this evidence puts the skill, in points
    before: int
    after: int

    @classmethod
    def of(cls, r: EvidenceRow) -> EvidenceOut:
        return cls(
            skill=r.evidence.skill,
            source=r.evidence.source,
            detail=r.evidence.detail,
            weight=round(r.evidence.weight, 2),
            value=points(r.evidence.value),
            before=points(r.before),
            after=points(r.after),
        )


class TriangleOut(_Api):
    speaking: int
    listening: int
    vocabulary: int | None
    lessons: int


class DayOut(_Api):
    day: str
    minutes: int


class LevelProgressOut(_Api):
    """Where the learner is on the roadmap, for the home screen."""

    level: str
    mastered: int
    total: int


class GoalOut(_Api):
    target: str
    deadline: str
    weeks_left: int
    skills_done: int
    skills_total: int
    percent: int
    lessons_per_week: int
    on_track: bool
    achieved: bool
    overdue: bool

    @classmethod
    def of(cls, g: GoalView) -> GoalOut:
        return cls(**{**asdict(g), "deadline": g.deadline.isoformat()})


class DayProgressOut(_Api):
    day: str
    gained: int
    lost: int
    level: int | None  # overall level in points at the end of the day

    @classmethod
    def of(cls, d: DayProgress) -> DayProgressOut:
        return cls(day=d.day.isoformat(), gained=d.gained, lost=d.lost, level=d.level)


class HomeOut(_Api):
    profile: ProfileOut
    recent_lessons: tuple[LessonOut, ...]
    total_lessons: int
    suggestions: tuple[MissionOut, ...]
    game: GameSummaryOut | None
    triangle: TriangleOut | None
    activity: tuple[DayOut, ...]
    week_xp: int
    roadmap: LevelProgressOut | None
    goal: GoalOut | None
    competency: CompetencyOut | None
    quest: QuestOut | None
    exams: ExamsOut | None
    course: CourseOut | None
    balance: int | None
    progress: tuple[DayProgressOut, ...] = ()
    ledger: tuple[LedgerOut, ...] = ()
    ledger_more: bool = False
    day_xp: int = 0  # mission and practice XP won today
    day_xp_cap: int = DAILY_HALF_XP  # from here on today's missions pay nothing more
    access: AccessOut | None = None  # what the learner may do live (learner/access.py)

    @classmethod
    def of(cls, h: HomeView) -> HomeOut:
        return cls(
            progress=tuple(DayProgressOut.of(d) for d in h.progress),
            ledger=tuple(LedgerOut.of(r) for r in h.ledger),
            ledger_more=h.ledger_more,
            day_xp=h.day_xp,
            access=AccessOut.of(h.access) if h.access else None,
            quest=QuestOut.of(h.quest, h.profile.commit_days) if h.quest else None,
            exams=ExamsOut.of(h.exams) if h.exams else None,
            course=CourseOut.running(h.course) if h.course else None,
            balance=h.balance,
            profile=ProfileOut.of(h.profile),
            recent_lessons=tuple(LessonOut.of(x) for x in h.recent),
            total_lessons=h.total_lessons,
            suggestions=tuple(MissionOut.of(m) for m in h.suggestions),
            game=GameSummaryOut.of(h.game) if h.game else None,
            triangle=TriangleOut(**asdict(h.triangle)) if h.triangle else None,
            activity=tuple(DayOut(day=d.day.isoformat(), minutes=d.minutes) for d in h.activity),
            week_xp=h.week_xp,
            roadmap=_level_progress(h.level_view) if h.level_view else None,
            goal=GoalOut.of(h.goal) if h.goal else None,
            competency=CompetencyOut.of(h.competency) if h.competency else None,
        )


def _level_progress(view: RoadmapView) -> LevelProgressOut:
    level = next(lv for lv in view.levels if lv.level == view.current)
    return LevelProgressOut(level=level.level, mastered=level.mastered, total=len(level.skills))


class SkillOut(_Api):
    mission_types: tuple[str, ...]
    id: str
    strand: str
    title_vi: str
    can_do_en: str
    mastery: int
    ratings: int
    mastered: bool


class LevelOut(_Api):
    level: str
    state: str
    mastered: int
    skills: tuple[SkillOut, ...]


class RoadmapOut(_Api):
    current: str
    levels: tuple[LevelOut, ...]

    @classmethod
    def of(cls, view: RoadmapView) -> RoadmapOut:
        return cls(
            current=view.current,
            levels=tuple(
                LevelOut(
                    level=lv.level,
                    state=lv.state,
                    mastered=lv.mastered,
                    skills=tuple(
                        SkillOut(
                            mission_types=v.skill.mission_types,
                            id=v.skill.id,
                            strand=v.skill.strand,
                            title_vi=v.skill.title_vi,
                            can_do_en=v.skill.can_do_en,
                            mastery=v.mastery,
                            ratings=v.ratings,
                            mastered=v.mastered,
                        )
                        for v in lv.skills
                    ),
                )
                for lv in view.levels
            ),
        )


class PracticeIn(_Api):
    """A mission for one roadmap skill, or (review) for the notebook's words or mistakes."""

    skill_id: Annotated[str, StringConstraints(min_length=1, max_length=60)] | None = None
    type: Annotated[str, StringConstraints(max_length=20)] | None = None
    review: Literal["words", "mistakes"] | None = None


class NotebookOut(_Api):
    mistakes: tuple[dict[str, Any], ...]
    words: tuple[dict[str, Any], ...]
    mistakes_total: int = 0
    words_total: int = 0

    @classmethod
    def of(
        cls, n: Notebook, limit: int = 1_000, ipa: Callable[[str], str] = lambda _: ""
    ) -> NotebookOut:
        """`ipa` gives each word its pronunciation (blocking: call this in a thread)."""
        return cls(
            mistakes_total=len(n.mistakes),
            words_total=len(n.words),
            mistakes=tuple(
                {
                    "kind": m.kind,
                    "said": m.said,
                    "better": m.better,
                    "whyVi": m.why_vi,
                    "count": m.count,
                    "lastAt": m.last_at,
                }
                for m in n.mistakes[:limit]
            ),
            words=tuple(
                {"en": w.en, "vi": w.vi, "count": w.count, "ipa": ipa(w.en)}
                for w in n.words[:limit]
            ),
        )


class XpRuleOut(_Api):
    text: str
    delta: str


class RulesOut(_Api):
    """What the learner reads before a challenge: how to play, how XP is won and lost."""

    type: str
    scored: bool
    exam: bool = False
    how_to: tuple[str, ...]
    xp: tuple[XpRuleOut, ...]
    note: str


class PractisedOut(_Api):
    """One sentence Emma had the learner say: how clearly at the first and the last try."""

    text: str
    tries: int
    first: int
    last: int
    weak: tuple[str, ...]


class LessonDetailOut(_Api):
    lesson: LessonOut
    turns: tuple[TurnOut, ...]
    mistakes: tuple[MistakeOut, ...]
    # measured numbers and the grade, as stored (snake_case keys inside, like the report)
    metrics: dict[str, Any] | None
    report: dict[str, Any] | None
    mission: MissionOut | None
    xp: tuple[LedgerOut, ...]
    badges: tuple[BadgeOut, ...]
    evidence: tuple[EvidenceOut, ...]
    competency: CompetencyOut | None = None
    pronunciation: tuple[PractisedOut, ...] = ()

    @classmethod
    def of(cls, d: LessonDetail) -> LessonDetailOut:
        return cls(
            lesson=LessonOut.of(d.lesson),
            turns=tuple(TurnOut.of(t) for t in d.turns),
            mistakes=tuple(MistakeOut.of(m) for m in d.mistakes),
            metrics=d.lesson.metrics,
            report=d.lesson.report,
            mission=MissionOut.of(d.mission) if d.mission else None,
            xp=tuple(LedgerOut.of(r) for r in d.xp),
            badges=BadgeOut.many(d.badges),
            evidence=tuple(EvidenceOut.of(r) for r in d.evidence),
            competency=CompetencyOut.of(d.competency) if d.competency else None,
            pronunciation=tuple(
                PractisedOut(text=p.text, tries=p.tries, first=p.first, last=p.last, weak=p.weak)
                for p in d.practised
            ),
        )


class TrendPointOut(_Api):
    lesson_id: str
    started_at: str
    overall: float
    speaking: float | None
    listening: float | None

    @classmethod
    def of(cls, x: Lesson) -> TrendPointOut:
        return cls(
            lesson_id=x.id,
            started_at=x.started_at,
            overall=x.overall or 0.0,
            speaking=x.speaking,
            listening=x.listening,
        )


def ok(
    data: BaseModel | tuple[BaseModel, ...] | None, meta: dict[str, int] | None = None
) -> dict[str, Any]:
    """The one response envelope: {success, data, error, meta}."""
    if isinstance(data, tuple):
        payload: Any = [item.model_dump(by_alias=True, mode="json") for item in data]
    else:
        payload = data.model_dump(by_alias=True, mode="json") if data is not None else None
    return {"success": True, "data": payload, "error": None, "meta": meta}


def failed(exc: TutorError) -> dict[str, Any]:
    return {
        "success": False,
        "data": None,
        "error": {"code": exc.code, "messageVi": exc.message_vi},
        "meta": None,
    }
