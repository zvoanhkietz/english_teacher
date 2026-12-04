"""What a learner is told before a mission: how to play, what it takes to pass, and what is won
and lost (Vietnamese).

Built from the same tables the judging and the XP use (learner/criteria.py, learner/effort.py),
so the screen never disagrees with the ledger.
"""

from __future__ import annotations

from dataclasses import dataclass

from tutor.learner import challenges as ch
from tutor.learner import effort as ef
from tutor.learner import tuition as tu
from tutor.learner.checkpoint import (
    BREAKTHROUGH,
    CHECKPOINT,
    FINAL,
    PLACEMENT,
    PLACEMENT_TURNS,
    RETRY_DAYS,
    exam_criteria,
)
from tutor.learner.criteria import (
    COMPLETE_MARGIN,
    EXCELLENT_MARGIN,
    criteria_for,
    describe_for_learner,
    is_scored,
)
from tutor.learner.dragon import stage_name
from tutor.learner.report import CEFR_ORDER

PLAY: dict[str, tuple[str, ...]] = {
    "free_talk": ("Trò chuyện tự nhiên theo chủ đề.",),
    "role_play": ("Emma nói vai của hai bên rồi bắt đầu.", "Giữ vai đến khi xong tình huống."),
    "listen_story": ("Emma kể một câu chuyện: nghe hết rồi mới trả lời câu hỏi.",),
    "shadowing": (
        "Emma nói một câu, bạn nói lại y hệt.",
        "Máy nghe từng âm bạn phát ra và chấm % âm rõ; điểm là trung bình các câu.",
        "Sau mỗi câu, thẻ kết quả chỉ ra một âm nên luyện lại và cách đặt lưỡi, môi.",
    ),
    "vocab_guess": (
        "Emma đọc định nghĩa, bạn đoán từ tiếng Anh.",
        "Đúng ngay: 10 điểm. Mỗi gợi ý trừ dần: 8, 6, 4, 3, 2.",
    ),
    "story_build": (
        "Emma tả một cảnh, bạn kể tiếp chuyện gì xảy ra.",
        "Sau buổi học, giám khảo AI chấm từng đoạn: rõ, đúng mạch, ít lỗi được 10 điểm; ngắn, "
        "khó hiểu hoặc nhiều lỗi được 5; lạc chuyện hay chỉ vài từ được 1.",
    ),
    "clarify": (
        "Emma cố ý nói mập mờ, bạn hỏi lại cho rõ.",
        "Hỏi đúng chỗ chưa rõ: 10 điểm; hỏi chưa đúng chỗ: 4; không hỏi: 0.",
    ),
    "quick_fire": (
        "Emma hỏi nhanh từng câu ngắn, bạn trả lời ngay.",
        "Câu trả lời phải đúng ý và đúng ngữ pháp: đúng ý mà sai ngữ pháp chỉ được 4 điểm.",
    ),
}


@dataclass(frozen=True, slots=True)
class XpRule:
    text: str
    delta: str  # "+70", "−21"


CHECKED_NOTE = (
    "Emma chấm nhanh trong lúc chơi; sau buổi học, giám khảo AI đọc lại cả buổi và chấm lại "
    "từng vòng: kết quả cuối cùng theo giám khảo."
)


def _numbers(kind: str, band: int) -> tuple[str, ...]:
    """The lines whose numbers depend on the band."""
    c = criteria_for(kind, band)
    if kind == "shadowing":
        return (f"{c.rounds} câu, mỗi câu tối đa {c.sentence_words} từ.",)
    if kind == "listen_story":
        pace = "nói chậm" if c.slow else "tốc độ thường"
        return (f"Truyện khoảng {c.story_words} từ, {pace}; sau đó {c.rounds} câu hỏi.",)
    if kind == "vocab_guess":
        return (
            f"{c.rounds} từ. Quá {c.max_hints} gợi ý: Emma nói đáp án, "
            f"được {ch.VOCAB_REVEALED} điểm.",
        )
    if kind == "story_build":
        return (f"{c.rounds} đoạn, mỗi đoạn nên từ {c.part_words} từ trở lên.",)
    if kind == "quick_fire":
        fast = f"{c.fast_ms / 1000:g}".replace(".", ",")
        slow = f"{2 * c.fast_ms / 1000:g}".replace(".", ",")
        return (
            f"{c.rounds} câu. Đúng trong {fast} giây: 10 điểm; trong {slow} giây: 7; chậm hơn: 4.",
        )
    if kind == "clarify":
        return (f"{c.rounds} lượt.",)
    return ()


def how_to(kind: str, band: int = 1) -> tuple[str, ...]:
    """How to play and what it takes to pass, at the learner's band."""
    known = kind if kind in PLAY else "free_talk"
    checked = (CHECKED_NOTE,) if is_scored(known) and known != "shadowing" else ()
    return (
        *PLAY[known],
        *_numbers(known, band),
        *checked,
        "Để đạt: " + describe_for_learner(known, band),
    )


def xp_rules(kind: str, stake: int = 0) -> tuple[XpRule, ...]:
    """What this mission pays and costs. `stake` 0 means talking without a mission."""
    if stake <= 0:
        earn = f"Mỗi {ef.FREE_SECONDS_PER_XP} giây bạn nói (tối đa {ef.FREE_DAILY_CAP} XP mỗi ngày)"
        return (XpRule(earn, "+1"), XpRule("Nói tự do không có nhiệm vụ: không mất XP", "0"))
    rules = [XpRule("Đạt nhiệm vụ", f"+{stake}")]
    if is_scored(kind):
        better = f"Vượt ngưỡng đạt từ {EXCELLENT_MARGIN} điểm"
        rules.append(XpRule(better, f"+{round(stake * ef.EXCELLENT_FACTOR)}"))
    if kind == "listen_story":
        rules.append(XpRule("Đạt nhưng có mở khung chat", f"+{round(stake * ef.REDUCED_FACTOR)}"))
    near = (
        f"Hoàn thành, còn thiếu dưới {COMPLETE_MARGIN} điểm (một lần; làm lại để đạt)"
        if is_scored(kind)
        else "Hoàn thành: nói đủ nhưng giám khảo AI chưa thấy đạt mục tiêu (một lần)"
    )
    rules += [
        XpRule(near, f"+{round(stake * ef.COMPLETE_FACTOR)}"),
        XpRule(f"Đủ {ef.DAILY_SET_SIZE} nhiệm vụ trong ngày", f"+{ef.DAILY_SET_XP}"),
        XpRule(
            "Không đạt (chỉ lần đầu: làm lại bao nhiêu lần cũng không mất thêm)",
            f"−{round(stake * ef.FAILED_SHARE)}",
        ),
        XpRule("Bỏ dở giữa chừng (chỉ lần đầu)", f"−{round(stake * ef.ABANDONED_SHARE)}"),
        XpRule(
            f"Cùng một loại nhiệm vụ lần thứ {ef.REPEAT_FROM} trong ngày",
            f"còn {round(ef.REPEAT_FACTOR * 100)}%",
        ),
    ]
    return tuple(rules)


EXAM_RULES = (
    "Đây là bài kiểm tra: khung chat đóng suốt bài, không có gợi ý, Emma chỉ nói tiếng Anh "
    "và không giải thích.",
    "Mở khung chat giữa bài thì kết quả không được tính.",
)
PLACEMENT_HOW = (
    "Bài xếp lớp dài khoảng 8 phút, gồm bốn phần: hỏi đáp, đọc theo, nghe một câu chuyện, "
    "rồi nói về một ngày bạn nhớ rõ.",
    "Không có đạt hay trượt: bài này đo trình độ của bạn ở từng kỹ năng.",
    EXAM_RULES[0],
    f"Để hoàn thành: nói ít nhất {PLACEMENT_TURNS} lượt.",
)


def final_how(band: int) -> tuple[str, ...]:
    level = CEFR_ORDER[max(0, min(len(CEFR_ORDER) - 1, band))]
    return (
        f"Bài thi cuối khoá {level}, khoảng 12 phút: hỏi đáp, đọc theo, nghe một câu chuyện, "
        "nói về một chủ đề, và một tình huống đóng vai.",
        f"Mỗi kỹ năng được chấm theo trình độ {level}; điểm bài thi là trung bình sáu kỹ năng.",
        EXAM_RULES[0],
        EXAM_RULES[1],
        f"Để đạt: từ {tu.EXAM_PASS} điểm. Đạt thì khoá học hoàn thành và bạn được hoàn credit "
        f"(từ {tu.EXAM_EXCELLENT} điểm được hoàn đủ phần còn lại).",
        f"Không đạt: thi lại sau {tu.RETAKE_WAIT_DAYS} ngày, mất 10% học phí, chỉ một lần.",
    )


def breakthrough_how(band: int) -> tuple[str, ...]:
    level = CEFR_ORDER[max(0, min(len(CEFR_ORDER) - 1, band))]
    stage = stage_name(band)
    return (
        f"Bài thi lên {stage} ({level}), khoảng 12 phút: hỏi đáp, đọc theo, nghe một câu "
        "chuyện, nói về một chủ đề, và một tình huống đóng vai.",
        f"Mỗi kỹ năng được chấm theo trình độ {level}; điểm bài thi là trung bình sáu kỹ năng.",
        EXAM_RULES[0],
        EXAM_RULES[1],
        f"Để đạt: từ {tu.EXAM_PASS} điểm. Đạt thì rồng của bạn lớn thành {stage}: cả sáu kỹ "
        f"năng mở {level}, thanh XP mới bắt đầu với {ef.BREAKTHROUGH_XP} XP.",
        f"Không đạt: mất {round(ef.BREAKTHROUGH_FAIL_SHARE * 100)}% thanh XP, thi lại sau "
        f"{RETRY_DAYS} ngày khi thanh đầy lại.",
    )


def exam_how_to(kind: str, mission_type: str, band: int) -> tuple[str, ...]:
    """What an exam asks: the skill's own drill at the band it opens, under exam conditions."""
    if kind == PLACEMENT:
        return PLACEMENT_HOW
    if kind == FINAL:
        return final_how(band)
    if kind == BREAKTHROUGH:
        return breakthrough_how(band)
    known = mission_type if mission_type in PLAY else "free_talk"
    asked = exam_criteria(known, band)
    passing = describe_for_learner(known, band, asked)
    return (*PLAY[known], *_numbers(known, band), *EXAM_RULES, "Để đạt: " + passing)


def exam_xp_rules(kind: str) -> tuple[XpRule, ...]:
    if kind == BREAKTHROUGH:
        return (
            XpRule("Đạt: rồng lớn thêm một giai đoạn", f"+{ef.BREAKTHROUGH_XP}"),
            XpRule("Không đạt", f"−{round(ef.BREAKTHROUGH_FAIL_SHARE * 100)}% thanh"),
            XpRule("Bỏ dở giữa chừng", "0"),
            XpRule("Sau khi trượt, thi lại sau", f"{RETRY_DAYS} ngày"),
        )
    if kind == FINAL:
        return (
            XpRule("Đạt bài thi cuối khoá", f"+{ef.KIND_XP[FINAL]}"),
            XpRule("Không đạt hoặc bỏ dở", f"−{ef.CHECKPOINT_FAILED_XP}"),
            XpRule("Thi lại (một lần)", f"−{round(tu.RETAKE_FEE * 100)}% học phí"),
        )
    if kind == PLACEMENT:
        prize = ef.KIND_XP[PLACEMENT]
        return (
            XpRule("Hoàn thành bài xếp lớp (một lần)", f"+{prize}"),
            XpRule("Bỏ dở giữa chừng", f"−{round(prize * ef.ABANDONED_SHARE)}"),
        )
    return (
        XpRule("Đạt: mở trình độ tiếp theo của kỹ năng này", f"+{ef.KIND_XP[CHECKPOINT]}"),
        XpRule("Không đạt hoặc bỏ dở", f"−{ef.CHECKPOINT_FAILED_XP}"),
        XpRule("Sau khi trượt, thi lại sau", f"{RETRY_DAYS} ngày"),
    )


NOTE = (
    "XP là điểm nỗ lực: có khi đạt nhiệm vụ (một nửa khi làm đủ mà còn thiếu chút điểm), và "
    "mất thật khi trượt hoặc bỏ dở lần đầu (có thể tụt Lv, nhưng rồng không bao giờ nhỏ lại). "
    f"Mỗi ngày XP tính đủ tới {ef.DAILY_FULL_XP}, một nửa tới {ef.DAILY_HALF_XP}, sau đó học "
    "tiếp chỉ tính năng lực. Thanh XP đầy và sáu kỹ năng đủ mạnh thì mở bài thi để rồng lớn "
    f"thêm một giai đoạn; thanh đầy vẫn nhận thêm tới {round(ef.RESERVE_SHARE * 100)}% làm "
    "XP dự trữ, mang sang giai đoạn mới khi thi đạt."
)
