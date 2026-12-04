"""Badges: single ones (first lesson, no hints...) and the tiered families of badge_tiers.py,
each earned once per profile and paying XP once (pure)."""

from __future__ import annotations

from dataclasses import dataclass

from tutor.learner.badge_tiers import (
    FAMILIES,
    ROADMAP_XP,
    SINGLE_XP,
    TIER_BADGES,
    TierBadge,
)
from tutor.learner.dragon import stage_name

LEVEL_TITLES = {5: "Người nói tự tin", 10: "Người kể chuyện", 20: "Cao thủ hội thoại"}


@dataclass(frozen=True, slots=True)
class Badge:
    id: str
    title_vi: str
    description_vi: str
    icon: str
    xp: int = SINGLE_XP  # paid once, when earned
    family: str | None = None  # a tiered badge: its family (badge_tiers.FAMILIES) ...
    tier: int | None = None  # ... its land (0 = A1 ... 4 = C1) ...
    tier_name: str | None = None
    goal: int | None = None  # ... and what that tier asks for
    group: str | None = None


def of_tier(t: TierBadge) -> Badge:
    f = t.family
    return Badge(
        t.id,
        t.title_vi,
        t.description_vi,
        f.icon,
        t.xp,
        f.key,
        t.tier,
        t.tier_name,
        t.goal,
        f.group,
    )


_FIXED = (
    Badge("first_lesson", "Buổi học đầu tiên", "Hoàn thành buổi học đầu tiên với Emma", "🌱"),
    Badge("streak_3", "Chuỗi 3 ngày", "Học 3 ngày liên tiếp", "🔥"),
    Badge("no_hint", "Tự lực", "Một buổi đạt chuẩn không bấm gợi ý", "💪"),
    Badge("no_vietnamese", "Toàn tiếng Anh", "Một buổi đạt chuẩn không nói tiếng Việt", "🇬🇧"),
    Badge("cefr_up", "Lên trình độ", "Trình độ chung (CEFR) của bạn tăng thêm một mức", "📈"),
    *(
        Badge(
            f"roadmap_{lv}",
            f"Xong lộ trình {lv}",
            f"Xong 6/8 kỹ năng {lv} trên lộ trình",
            "🗺️",
            ROADMAP_XP,
        )
        for lv in ("A1", "A2", "B1", "B2")
    ),
)
FIXED_BADGES: dict[str, Badge] = {b.id: b for b in _FIXED}


def level_badge(level: int) -> Badge:
    title = LEVEL_TITLES.get(level)
    name = f"Lv {level} (thang cũ)" + (f" · {title}" if title else "")
    return Badge(f"level_{level}", name, f"Mốc Lv {level} của thang XP cũ", "⭐", 0)


REALMS = ("A2", "B1", "B2", "C1")


REALM_EMOJI = {"A2": "🐣", "B1": "🐲", "B2": "🐉", "C1": "👑"}


def realm_badge(band: str) -> Badge:
    stage = stage_name(band)
    return Badge(
        f"realm_{band}", stage, f"Rồng của bạn lớn thành {stage} ({band})", REALM_EMOJI[band], 0
    )  # the breakthrough that grows the dragon pays already


def badge(badge_id: str) -> Badge | None:
    if badge_id.startswith("level_") and badge_id[6:].isdigit():  # earned before the bars
        return level_badge(int(badge_id[6:]))
    if badge_id.startswith("realm_") and badge_id[6:] in REALMS:
        return realm_badge(badge_id[6:])
    if badge_id in TIER_BADGES:
        return of_tier(TIER_BADGES[badge_id])
    return FIXED_BADGES.get(badge_id)


def catalog(_level: int = 1) -> tuple[Badge, ...]:
    """Every badge to show: the single ones, every tier of every family, one for each band."""
    tiers = (of_tier(TIER_BADGES[i]) for f in FAMILIES for i in f.tier_ids())
    return (*_FIXED, *tiers, *(realm_badge(b) for b in REALMS))


@dataclass(frozen=True, slots=True)
class ProfileStats:
    lessons: int  # qualified lessons, this one included
    learner_seconds: float
    streak: int
    roadmap_done: tuple[str, ...]  # roadmap levels with 6/8 skills mastered


@dataclass(frozen=True, slots=True)
class LessonResult:
    qualified: bool
    hints: int
    vi_turns: int
    cefr_up: bool
    realms_reached: tuple[str, ...]  # bands broken into with this lesson ("B1")


def earned_badges(
    stats: ProfileStats,
    lesson: LessonResult,
    already: frozenset[str],
    tiers: tuple[str, ...] = (),
) -> tuple[str, ...]:
    """The badges this lesson brings that the learner has not got yet. `tiers`: the tier
    badges the learner's history is enough for (badge_tiers.tiers_reached)."""
    ids = [f"realm_{b}" for b in lesson.realms_reached]
    if stats.lessons >= 1:
        ids.append("first_lesson")
    if stats.streak >= 3:
        ids.append("streak_3")
    if lesson.qualified and lesson.hints == 0:
        ids.append("no_hint")
    if lesson.qualified and lesson.vi_turns == 0:
        ids.append("no_vietnamese")
    if lesson.cefr_up:
        ids.append("cefr_up")
    ids += [f"roadmap_{lv}" for lv in stats.roadmap_done]
    ids += tiers
    fresh: list[str] = []
    for badge_id in ids:
        if badge_id not in already and badge_id not in fresh:
            fresh.append(badge_id)
    return tuple(fresh)
