"""Badges: fixed definitions, each earned once per profile (pure)."""

from __future__ import annotations

from dataclasses import dataclass

from tutor.learner.dragon import stage_name

LEVEL_TITLES = {5: "Người nói tự tin", 10: "Người kể chuyện", 20: "Cao thủ hội thoại"}
LISTENING_BADGE_SCORE = 90


@dataclass(frozen=True, slots=True)
class Badge:
    id: str
    title_vi: str
    description_vi: str
    icon: str


_FIXED = (
    Badge("first_lesson", "Buổi học đầu tiên", "Hoàn thành buổi học đầu tiên với Emma", "🌱"),
    Badge("streak_3", "Chuỗi 3 ngày", "Học 3 ngày liên tiếp", "🔥"),
    Badge("streak_7", "Chuỗi 7 ngày", "Học 7 ngày liên tiếp", "🔥"),
    Badge("streak_30", "Chuỗi 30 ngày", "Học 30 ngày liên tiếp", "🏆"),
    Badge("lessons_10", "10 buổi học", "Hoàn thành 10 buổi học đạt chuẩn", "📚"),
    Badge("lessons_50", "50 buổi học", "Hoàn thành 50 buổi học đạt chuẩn", "🎓"),
    Badge("talk_1h", "1 giờ nói", "Tổng thời gian bạn nói đạt 1 giờ", "🗣️"),
    Badge("talk_10h", "10 giờ nói", "Tổng thời gian bạn nói đạt 10 giờ", "🎤"),
    Badge("no_hint", "Tự lực", "Một buổi đạt chuẩn không bấm gợi ý", "💪"),
    Badge("no_vietnamese", "Toàn tiếng Anh", "Một buổi đạt chuẩn không nói tiếng Việt", "🇬🇧"),
    Badge("listening_90", "Đôi tai vàng", "Điểm Nghe từ 90 trở lên", "🎧"),
    Badge("cefr_up", "Lên trình độ", "Trình độ chung (CEFR) của bạn tăng thêm một mức", "📈"),
    *(
        Badge(f"roadmap_{lv}", f"Xong lộ trình {lv}", f"Xong 6/8 kỹ năng {lv} trên lộ trình", "🗺️")
        for lv in ("A1", "A2", "B1", "B2")
    ),
)
FIXED_BADGES: dict[str, Badge] = {b.id: b for b in _FIXED}


def level_badge(level: int) -> Badge:
    title = LEVEL_TITLES.get(level)
    name = f"Lv {level} (thang cũ)" + (f" · {title}" if title else "")
    return Badge(f"level_{level}", name, f"Mốc Lv {level} của thang XP cũ", "⭐")


REALMS = ("A2", "B1", "B2", "C1")


REALM_EMOJI = {"A2": "🐣", "B1": "🐲", "B2": "🐉", "C1": "👑"}


def realm_badge(band: str) -> Badge:
    stage = stage_name(band)
    return Badge(
        f"realm_{band}", stage, f"Rồng của bạn lớn thành {stage} ({band})", REALM_EMOJI[band]
    )


def badge(badge_id: str) -> Badge | None:
    if badge_id.startswith("level_") and badge_id[6:].isdigit():  # earned before the bars
        return level_badge(int(badge_id[6:]))
    if badge_id.startswith("realm_") and badge_id[6:] in REALMS:
        return realm_badge(badge_id[6:])
    return FIXED_BADGES.get(badge_id)


def catalog(_level: int = 1) -> tuple[Badge, ...]:
    """Every badge to show: the fixed ones and one for each band broken into."""
    return (*_FIXED, *(realm_badge(b) for b in REALMS))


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
    listening: int | None
    cefr_up: bool
    realms_reached: tuple[str, ...]  # bands broken into with this lesson ("B1")


def earned_badges(
    stats: ProfileStats, lesson: LessonResult, already: frozenset[str]
) -> tuple[str, ...]:
    ids = [f"realm_{b}" for b in lesson.realms_reached]
    if stats.lessons >= 1:
        ids.append("first_lesson")
    ids += [f"streak_{n}" for n in (3, 7, 30) if stats.streak >= n]
    ids += [f"lessons_{n}" for n in (10, 50) if stats.lessons >= n]
    ids += [f"talk_{h}h" for h in (1, 10) if stats.learner_seconds >= h * 3600]
    if lesson.qualified and lesson.hints == 0:
        ids.append("no_hint")
    if lesson.qualified and lesson.vi_turns == 0:
        ids.append("no_vietnamese")
    if lesson.listening is not None and lesson.listening >= LISTENING_BADGE_SCORE:
        ids.append("listening_90")
    if lesson.cefr_up:
        ids.append("cefr_up")
    ids += [f"roadmap_{lv}" for lv in stats.roadmap_done]
    fresh: list[str] = []
    for badge_id in ids:
        if badge_id not in already and badge_id not in fresh:
            fresh.append(badge_id)
    return tuple(fresh)
