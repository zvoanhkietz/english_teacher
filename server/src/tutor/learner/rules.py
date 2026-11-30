"""What a learner is told before a challenge: how to play and how XP works (Vietnamese).

Built from the same constants the game and the challenges use, so the screen never disagrees
with the ledger.
"""

from __future__ import annotations

from dataclasses import dataclass

from tutor.learner import challenges as ch
from tutor.learner import game as g

HOW_TO: dict[str, tuple[str, ...]] = {
    "free_talk": ("Trò chuyện tự nhiên theo chủ đề.", "Nói càng nhiều, càng dài càng tốt."),
    "role_play": ("Emma nói vai của hai bên rồi bắt đầu.", "Giữ vai đến khi xong tình huống."),
    "listen_story": (
        "Emma kể một câu chuyện ngắn: nghe hết rồi mới trả lời.",
        f"Trả lời 3 câu hỏi, mỗi câu đúng {ch.QUESTION_POINTS} điểm.",
    ),
    "shadowing": (
        "Emma nói một câu, bạn nói lại y hệt.",
        "Máy chấm % từ bạn nói đúng và rõ; điểm là trung bình các câu.",
    ),
    "vocab_guess": (
        "Emma đọc định nghĩa, bạn đoán từ tiếng Anh.",
        "Đúng ngay: 10 điểm. Mỗi gợi ý trừ dần: 8, 6, 4, 3, 2.",
        f"Sau {ch.VOCAB_MAX_HINTS} gợi ý chưa ra: Emma nói đáp án, được {ch.VOCAB_REVEALED} điểm.",
    ),
    "story_build": (
        "Emma tả một cảnh, bạn kể tiếp chuyện gì xảy ra.",
        "Mỗi đoạn: từ 15 từ 10 điểm, từ 8 từ 7 điểm, từ 4 từ 4 điểm.",
        "Kể lạc khỏi câu chuyện: chỉ được một nửa số điểm.",
    ),
    "clarify": (
        "Emma cố ý nói mập mờ, bạn hỏi lại cho rõ.",
        "Hỏi đúng chỗ chưa rõ: 10 điểm; hỏi chưa đúng chỗ: 4; không hỏi: 0.",
    ),
    "quick_fire": (
        "Emma hỏi nhanh từng câu ngắn, bạn trả lời ngay.",
        f"Đúng trong {ch.QUICK_FAST_MS // 1000} giây: 10 điểm; "
        f"trong {ch.QUICK_OK_MS // 1000} giây: 7; chậm hơn: 4.",
    ),
}


@dataclass(frozen=True, slots=True)
class XpRule:
    text: str
    delta: str  # "+20", "−3", "+điểm÷4"


def xp_rules(kind: str, level: int = 1) -> tuple[XpRule, ...]:
    scored = kind in ch.SCORED
    rules = [
        XpRule(
            f"Hoàn thành buổi (≥ 3 phút và {g.QUALIFIED_MIN_TURNS} lượt nói"
            + (f", hoặc ≥ {g.CHALLENGE_MIN_ROUNDS} vòng)" if scored else ")"),
            f"+{g.XP_LESSON_DONE}",
        ),
        XpRule(f"Mỗi {g.SPOKEN_SECONDS_PER_XP} giây bạn nói (tối đa {g.SPOKEN_XP_CAP} XP)", "+1"),
        XpRule("Điểm buổi học", f"+điểm÷{g.SCORE_DIVISOR}"),
    ]
    if scored:
        rules.append(XpRule("Điểm thử thách", f"+điểm÷{g.CHALLENGE_DIVISOR}"))
        passed = f"Đạt thử thách (≥ {ch.MIN_ROUNDS} vòng, ≥ {ch.PASS_SCORE} điểm)"
        rules.append(XpRule(passed, f"+{g.XP_MISSION_DONE}"))
        rules.append(XpRule("Chưa đạt thử thách", f"−{-g.XP_MISSION_FAILED}"))
    elif kind != "free":
        rules.append(XpRule("Đạt nhiệm vụ", f"+{g.XP_MISSION_DONE}"))
        rules.append(XpRule("Chưa đạt nhiệm vụ", f"−{-g.XP_MISSION_FAILED}"))
    rules.append(XpRule("Buổi đầu tiên trong ngày", f"+{g.XP_FIRST_OF_DAY}"))
    if kind != "vocab_guess":
        rules.append(XpRule(f"Mỗi lần bấm Gợi ý (tối đa {-g.HINT_CAP})", f"−{-g.XP_HINT}"))
    rules += [
        XpRule(f"Mỗi lượt nói tiếng Việt (tối đa {-g.VI_TURN_CAP})", f"−{-g.XP_VI_TURN}"),
        XpRule(f"Mỗi lỗi cũ lặp lại (tối đa {-g.OLD_MISTAKE_CAP})", f"−{-g.XP_OLD_MISTAKE}"),
        XpRule("Bỏ dở buổi (chưa đạt chuẩn)", f"−{-g.XP_ABANDONED}"),
        XpRule("Mỗi ngày không học (tối đa 3 ngày)", f"−{-g.missed_day_xp(level)}"),
    ]
    return tuple(rules)


def how_to(kind: str) -> tuple[str, ...]:
    return HOW_TO.get(kind, HOW_TO["free_talk"])
