"""Badges with tiers, one tier for each land of the roadmap: A1 the fields, A2 the small town,
B1 the wooded hills, B2 the mountain pass, C1 the sky. Goals rise from land to land.

A family measures one thing over the learner's whole history (pure, see `badge_facts`): days
in a row, missions of a kind passed, the best pronunciation score... Each tier is its own badge,
earned once, and pays XP once. Some tier ids are the old single badges (streak_7, lessons_10,
talk_1h, listening_90...), so what was earned before still counts.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from tutor.learner.effort import QUALIFIED_MIN_SECONDS, QUALIFIED_MIN_TURNS
from tutor.learner.models import normalize

TIER_LANDS = ("A1", "A2", "B1", "B2", "C1")
LAND_NAMES = ("Cánh đồng", "Thị trấn", "Đồi rừng", "Đèo núi", "Bầu trời")
TIER_XP = (20, 40, 70, 110, 160)
SINGLE_XP = 20  # a badge without tiers (first lesson, no hints...)
ROADMAP_XP = 50  # a whole level of the roadmap
EARLY_HOUR = 7  # a lesson started before 7:00 ...
LATE_HOUR = 22  # ... or from 22:00
PROGRESS_SPAN = 5  # "progress": a score against the one five graded lessons earlier
PASSED = frozenset({"mission_done", "mission_excellent", "checkpoint_passed", "final_passed"})
MISSION_ENDS = PASSED | {"mission_complete", "mission_failed", "mission_abandoned"}


@dataclass(frozen=True, slots=True)
class Family:
    key: str  # the fact it measures (see badge_facts)
    group: str
    title_vi: str
    goal_vi: str  # "{n}" is the tier's goal
    icon: str
    goals: tuple[int, ...]
    id_of: Callable[[int], str]

    def tier_ids(self) -> tuple[str, ...]:
        return tuple(self.id_of(g) for g in self.goals)


def _ids(prefix: str, unit: str = "") -> Callable[[int], str]:
    return lambda n: f"{prefix}_{n}{unit}"


def _family(
    key: str,
    group: str,
    title: str,
    goal: str,
    icon: str,
    goals: tuple[int, ...],
    prefix: str | None = None,
    unit: str = "",
) -> Family:
    return Family(key, group, title, goal, icon, goals, _ids(prefix or key, unit))


STEADY, MISSIONS, SKILLS, NOTEBOOK, ENGLISH = (
    "Chăm chỉ",
    "Nhiệm vụ",
    "Kỹ năng",
    "Sổ tay và cách nói",
    "Toàn tiếng Anh",
)

TYPE_FAMILIES = (
    ("vocab_guess", "Thánh đoán từ", "🔤"),
    ("story_build", "Người kể chuyện", "📖"),
    ("quick_fire", "Phản xạ nhanh", "⚡"),
    ("listen_story", "Tai thính", "👂"),
    ("role_play", "Diễn viên", "🎭"),
)
MISSION_TYPES = (
    "shadowing",
    "vocab_guess",
    "quick_fire",
    "clarify",
    "free_talk",
    "listen_story",
    "story_build",
    "role_play",
)

FAMILIES: tuple[Family, ...] = (
    _family("streak", STEADY, "Lửa bền bỉ", "Học {n} ngày liên tiếp", "🔥", (7, 14, 30, 60, 100)),
    _family("lessons", STEADY, "Chăm học", "{n} buổi học đạt chuẩn", "📚", (10, 25, 50, 100, 200)),
    _family(
        "talk",
        STEADY,
        "Giờ nói",
        "Tổng thời gian bạn nói đạt {n} giờ",
        "🎤",
        (1, 3, 10, 20, 40),
        unit="h",
    ),
    _family(
        "early",
        STEADY,
        "Chim sớm",
        "{n} buổi học bắt đầu trước 7 giờ sáng",
        "🌅",
        (1, 5, 10, 20, 30),
    ),
    _family(
        "night", STEADY, "Cú đêm", "{n} buổi học bắt đầu từ 10 giờ tối", "🦉", (1, 5, 10, 20, 30)
    ),
    _family(
        "weekend",
        STEADY,
        "Cuối tuần không nghỉ",
        "{n} cuối tuần học cả thứ Bảy lẫn Chủ nhật",
        "📅",
        (1, 2, 4, 8, 12),
    ),
    _family(
        "all_types",
        MISSIONS,
        "Đa tài",
        "Đạt {n} loại nhiệm vụ khác nhau (có 8 loại)",
        "🎯",
        (2, 3, 5, 6, 8),
    ),
    *(
        _family(f"type_{t}", MISSIONS, title, "Đạt {n} nhiệm vụ loại này", icon, (3, 5, 10, 20, 30))
        for t, title, icon in TYPE_FAMILIES
    ),
    _family(
        "excellent", MISSIONS, "Xuất sắc", "{n} nhiệm vụ đạt mức xuất sắc", "🌟", (1, 3, 5, 10, 20)
    ),
    _family(
        "comeback",
        MISSIONS,
        "Làm lại là thắng",
        "Đạt {n} nhiệm vụ từng bị trượt",
        "🔁",
        (1, 3, 5, 10, 15),
    ),
    _family(
        "no_quit",
        MISSIONS,
        "Không bỏ cuộc",
        "{n} nhiệm vụ liên tiếp không bỏ dở",
        "🧗",
        (3, 5, 10, 15, 25),
    ),
    _family(
        "listening", SKILLS, "Đôi tai vàng", "Điểm Nghe từ {n} trở lên", "🎧", (60, 70, 80, 85, 90)
    ),
    _family(
        "pron", SKILLS, "Phát âm chuẩn", "Điểm Phát âm từ {n} trở lên", "👄", (60, 70, 80, 85, 90)
    ),
    _family(
        "grammar",
        SKILLS,
        "Ngữ pháp vững",
        "Điểm Ngữ pháp từ {n} trở lên",
        "✍️",
        (60, 70, 80, 85, 90),
    ),
    _family(
        "fluency",
        SKILLS,
        "Nói trôi chảy",
        "Điểm Lưu loát từ {n} trở lên",
        "🌊",
        (60, 70, 80, 85, 90),
    ),
    _family(
        "vocab",
        SKILLS,
        "Kho từ phong phú",
        "Điểm Từ vựng từ {n} trở lên",
        "💬",
        (60, 70, 80, 85, 90),
    ),
    _family(
        "progress",
        SKILLS,
        "Tiến bộ vượt bậc",
        "Điểm tổng cao hơn 5 buổi trước đó {n} điểm",
        "🚀",
        (3, 5, 10, 15, 20),
    ),
    _family("words", NOTEBOOK, "Nhà sưu tầm từ", "Gặp {n} từ mới", "📒", (10, 20, 50, 100, 200)),
    _family(
        "review", NOTEBOOK, "Chăm ôn bài", "Xong {n} buổi ôn từ Sổ tay", "🔄", (1, 3, 5, 10, 20)
    ),
    _family(
        "long_turn",
        NOTEBOOK,
        "Nói dài",
        "Một lượt nói dài từ {n} từ trở lên",
        "🗣️",
        (10, 15, 30, 40, 50),
    ),
    _family(
        "long_lesson",
        NOTEBOOK,
        "Buổi nói dài",
        "Tự nói {n} phút trong một buổi",
        "⏱️",
        (2, 3, 6, 8, 10),
        unit="m",
    ),
    _family(
        "all_english",
        ENGLISH,
        "Liên tiếp Toàn Tiếng Anh",
        "{n} buổi đạt chuẩn liên tiếp không nói tiếng Việt",
        "🇬🇧",
        (5, 10, 20, 30, 50),
    ),
)
FAMILY_BY_KEY = {f.key: f for f in FAMILIES}


@dataclass(frozen=True, slots=True)
class TierBadge:
    id: str
    family: Family
    tier: int  # 0 = A1 (the fields) ... 4 = C1 (the sky)
    goal: int

    @property
    def tier_name(self) -> str:
        """ "A2 · Thị trấn" """
        return f"{TIER_LANDS[self.tier]} · {LAND_NAMES[self.tier]}"

    @property
    def title_vi(self) -> str:
        return f"{self.family.title_vi} · {TIER_LANDS[self.tier]} {LAND_NAMES[self.tier]}"

    @property
    def description_vi(self) -> str:
        return self.family.goal_vi.format(n=self.goal)

    @property
    def xp(self) -> int:
        return TIER_XP[self.tier]


TIER_BADGES: dict[str, TierBadge] = {
    f.id_of(goal): TierBadge(f.id_of(goal), f, i, goal)
    for f in FAMILIES
    for i, goal in enumerate(f.goals)
}


@dataclass(frozen=True, slots=True)
class LessonFacts:
    """One finished lesson, as the badges see it (a row of SqliteGameRepository.badge_history)."""

    started_at: str
    duration_s: float
    learner_turns: int
    learner_seconds: float
    vi_turns: int | None = None
    longest_turn: int | None = None
    overall: float | None = None
    listening: float | None = None
    parts: tuple[tuple[str, float], ...] = ()  # pronunciation, accuracy, fluency, range
    new_words: str | None = None  # the report's new_words (JSON)
    mission_id: str | None = None
    mission_type: str | None = None
    mission_source: str | None = None
    mission_tries: int = 0
    reasons: tuple[str, ...] = ()  # the lesson's XP lines

    @property
    def qualified(self) -> bool:
        return (
            self.duration_s >= QUALIFIED_MIN_SECONDS and self.learner_turns >= QUALIFIED_MIN_TURNS
        )

    @property
    def passed(self) -> bool:
        return any(r in PASSED for r in self.reasons)

    @property
    def abandoned(self) -> bool:
        return "mission_abandoned" in self.reasons

    def part(self, name: str) -> float | None:
        return dict(self.parts).get(name)


def _local(iso: str) -> datetime:
    return datetime.fromisoformat(iso).astimezone()


def _longest_run(flags: Iterable[bool]) -> int:
    best = run = 0
    for ok in flags:
        run = run + 1 if ok else 0
        best = max(best, run)
    return best


def _weekends(days: set[date]) -> int:
    return sum(1 for d in days if d.weekday() == 5 and d + timedelta(days=1) in days)


def _best(values: Iterable[float | None]) -> float:
    return max((v for v in values if v is not None), default=0.0)


def _words(lessons: Sequence[LessonFacts]) -> int:
    seen: set[str] = set()
    for lesson in lessons:
        try:
            words = json.loads(lesson.new_words or "[]")
        except ValueError:
            continue
        for w in words if isinstance(words, list) else ():
            if isinstance(w, dict) and (key := normalize(str(w.get("en", "")))):
                seen.add(key)
    return len(seen)


def _progress(scores: Sequence[float]) -> float:
    rises = (scores[i] - scores[i - PROGRESS_SPAN] for i in range(PROGRESS_SPAN, len(scores)))
    return max(rises, default=0.0)


def badge_facts(
    lessons: Sequence[LessonFacts], best_streak: int, qualified: int, seconds: float
) -> dict[str, float]:
    """Each family's measure, from the learner's lessons (oldest first)."""
    counted = [x for x in lessons if x.qualified]
    graded = [x for x in counted if x.overall is not None]
    missions = [x for x in lessons if x.mission_type and any(r in MISSION_ENDS for r in x.reasons)]
    passed = [x for x in missions if x.passed]
    facts: dict[str, float] = {
        "streak": best_streak,
        "lessons": qualified,
        "talk": seconds / 3600,
        "early": sum(1 for x in counted if _local(x.started_at).hour < EARLY_HOUR),
        "night": sum(1 for x in counted if _local(x.started_at).hour >= LATE_HOUR),
        "weekend": _weekends({_local(x.started_at).date() for x in counted}),
        "all_types": len({x.mission_type for x in passed} & set(MISSION_TYPES)),
        "excellent": sum(1 for x in missions if "mission_excellent" in x.reasons),
        "comeback": len({x.mission_id for x in passed if x.mission_tries > 0}),
        "no_quit": _longest_run(not x.abandoned for x in missions),
        "listening": _best(x.listening for x in graded),
        "pron": _best(x.part("pronunciation") for x in graded),
        "grammar": _best(x.part("accuracy") for x in graded),
        "fluency": _best(x.part("fluency") for x in graded),
        "vocab": _best(x.part("range") for x in graded),
        "progress": _progress([x.overall for x in graded if x.overall is not None]),
        "words": _words(lessons),
        "review": sum(1 for x in passed if x.mission_source == "review"),
        "long_turn": _best(x.longest_turn for x in lessons),
        "long_lesson": _best(x.learner_seconds for x in lessons) / 60,
        "all_english": _longest_run(x.vi_turns == 0 for x in counted),
    }
    for mission_type, _, _ in TYPE_FAMILIES:
        facts[f"type_{mission_type}"] = sum(1 for x in passed if x.mission_type == mission_type)
    return facts


def tiers_reached(facts: dict[str, float]) -> tuple[str, ...]:
    """Every tier badge the facts are enough for, in the catalog's order."""
    return tuple(f.id_of(goal) for f in FAMILIES for goal in f.goals if facts.get(f.key, 0) >= goal)
