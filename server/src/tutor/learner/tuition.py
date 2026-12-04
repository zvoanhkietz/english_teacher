"""Credit, courses and the settlement statement (pure).

1 credit = 1 000 đ. A learner pays a course's tuition from their wallet into the course's fund.
During the course the fund pays for the AI one lesson at a time, and for a retake or an
extension. At the end the course is settled: a learner who passed the final exam gets back what
is left of the fund, less the system fee, in proportion to the missions they did and how well
they passed. Someone who gives up gets nothing back. The fund never goes below zero, and the
statement's lines always add up to what is refunded.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

CREDIT_VND = 1_000
USD_VND = 26_000  # to compare the real Claude cost with the AI fee (approximate)
FREE_GRANT = 20_000  # every profile, while the app is being tried out
MONTHLY_TUITION = {"A2": 1_200, "B1": 1_500, "B2": 1_800, "C1": 2_200}
COURSE_MONTHS = (1, 2, 3, 4, 5, 6, 9, 12)
DAYS_PER_MONTH = 30

SYSTEM_FEE = 0.10  # kept from every refund
AI_FEE = 10  # credit for one lesson with Emma
AI_FEE_DAILY_MAX = 4  # lessons charged in one day; more are free
RETAKE_FEE = 0.10  # of the tuition, for the second (and last) try at the final exam
EXTEND_FEE = 0.10  # of the tuition, for more time (once), however many days are chosen
RETAKE_WAIT_DAYS = 3
MAX_ATTEMPTS = 2
EXAM_OPENS_DAYS_BEFORE_END = 14

EXAM_PASS = 70  # final exam score (0..100) that passes
EXAM_EXCELLENT = 90
PASS_FACTOR = 0.8  # share of the fund kept when the exam is only just passed
CONSOLATION = 0.40  # of the tuition, when both tries failed but the best scored above ...
CONSOLATION_MIN_SCORE = 50
# Passed missions a committed day asks for, for the whole refund: the same two the weekly quest
# asks (effort.QUEST_MISSIONS_PER_DAY). The day's third mission is a bonus, not a debt: at
# three, one mission missed a day took a third of the refund (changed 2026-12-04).
MISSIONS_PER_DAY = 2

ACTIVE, PASSED, FAILED, ABANDONED = "active", "passed", "failed", "abandoned"


@dataclass(frozen=True, slots=True)
class Course:
    id: str
    profile_id: str
    goal_cefr: str
    months: int
    days_per_week: int
    start_band: int
    tuition: int
    started_on: date
    ends_on: date  # the last day, extension included
    status: str = ACTIVE
    extra_days: int = 0  # the one extension, in days (0: never extended)
    attempts: int = 0  # final exams taken
    best_score: int | None = None
    last_exam_on: date | None = None
    created_at: str = ""


@dataclass(frozen=True, slots=True)
class Line:
    label_vi: str
    amount: int  # + paid in, − kept


@dataclass(frozen=True, slots=True)
class Statement:
    outcome: str  # passed | failed | abandoned
    lines: tuple[Line, ...]
    refund: int  # what goes back to the wallet
    reason_vi: str


def tuition(goal_cefr: str, months: int) -> int:
    if goal_cefr not in MONTHLY_TUITION:
        raise ValueError(f"no course for {goal_cefr}")
    return MONTHLY_TUITION[goal_cefr] * max(1, months)


def course_end(started_on: date, months: int) -> date:
    return started_on + timedelta(days=DAYS_PER_MONTH * max(1, months) - 1)


def fee(course: Course, share: float) -> int:
    return round(course.tuition * share)


def fees_taken(course: Course) -> int:
    """Retake and extension fees the course has paid so far."""
    retake = fee(course, RETAKE_FEE) if course.attempts >= MAX_ATTEMPTS else 0
    return retake + (fee(course, EXTEND_FEE) if course.extra_days else 0)


def fund_left(course: Course, ai_fees: int) -> int:
    """What is in the fund now (the system fee is taken when it is settled)."""
    return max(0, course.tuition - fees_taken(course) - ai_fees)


def missions_needed(course: Course) -> int:
    days = (course.ends_on - course.started_on).days + 1
    days -= course.extra_days  # extra time asks for no extra missions
    return max(1, round(days / 7 * course.days_per_week * MISSIONS_PER_DAY))


def mission_rate(course: Course, passed: int) -> float:
    return min(1.0, max(0, passed) / missions_needed(course))


def exam_factor(score: int) -> float:
    """0.8 at the pass mark, 1.0 from the excellent mark, in a straight line between."""
    if score < EXAM_PASS:
        return 0.0
    span = (min(score, EXAM_EXCELLENT) - EXAM_PASS) / (EXAM_EXCELLENT - EXAM_PASS)
    return round(PASS_FACTOR + (1 - PASS_FACTOR) * span, 4)


def charge_ai(charged_today: int) -> int:
    """The AI fee of the next lesson today (the first four lessons of a day pay it)."""
    return AI_FEE if charged_today < AI_FEE_DAILY_MAX else 0


def exam_state(course: Course, today: date, at_target: bool) -> tuple[bool, date | None]:
    """(can the final exam be taken today, the day it opens if not yet)."""
    if course.status != ACTIVE or course.attempts >= MAX_ATTEMPTS or today > course.ends_on:
        return False, None
    if course.last_exam_on is not None:
        retry = course.last_exam_on + timedelta(days=RETAKE_WAIT_DAYS)
        return (today >= retry, None if today >= retry else retry)
    # counted from the planned end: an extension never closes an exam that was open
    planned_end = course.ends_on - timedelta(days=course.extra_days)
    opens = planned_end - timedelta(days=EXAM_OPENS_DAYS_BEFORE_END)
    if at_target or today >= opens:
        return True, None
    return False, opens


def can_extend(course: Course, today: date) -> bool:
    return course.status == ACTIVE and not course.extra_days and today <= course.ends_on


def add_month(day: date) -> date:
    """The same day a month later (the last day of that month when it is shorter)."""
    year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
    for d in (day.day, 30, 29, 28):
        try:
            return date(year, month, d)
        except ValueError:
            continue
    raise ValueError(day)


def latest_extension(course: Course) -> date:
    """An extension may run at most one month past the course's end."""
    return add_month(course.ends_on)


def extension_days(course: Course, until: date) -> int:
    """How many days moving the end to `until` adds; ValueError when not allowed."""
    days = (until - course.ends_on).days
    if days < 1 or until > latest_extension(course):
        raise ValueError("an extension runs one day to one month past the end")
    return days


def is_over(course: Course, today: date) -> bool:
    return course.status == ACTIVE and today > course.ends_on


def _deduct(lines: list[Line], left: int, label: str, amount: int) -> int:
    taken = min(left, max(0, amount))
    if taken:
        lines.append(Line(label, -taken))
    return left - taken


def settle(course: Course, ai_fees: int, missions_passed: int, passed: bool) -> Statement:
    """The statement at the end of a course. Each line takes from what is left, so nothing
    goes below zero, and the lines add up to the refund."""
    lines = [Line("Học phí đã nạp", course.tuition)]
    left = course.tuition
    left = _deduct(lines, left, "Phí hệ thống (10%)", fee(course, SYSTEM_FEE))
    if course.attempts >= MAX_ATTEMPTS:
        left = _deduct(lines, left, "Phí thi lại (10%)", fee(course, RETAKE_FEE))
    if course.extra_days:
        label = f"Phí gia hạn {course.extra_days} ngày (10%)"
        left = _deduct(lines, left, label, fee(course, EXTEND_FEE))
    left = _deduct(lines, left, f"Phí dùng AI ({ai_fees // AI_FEE} buổi)", ai_fees)
    score = course.best_score
    if passed and score is not None:
        rate = mission_rate(course, missions_passed)
        done = f"{round(rate * 100)}% nhiệm vụ"
        left = _deduct(lines, left, f"Không hoàn thành nhiệm vụ ({done})", round(left * (1 - rate)))
        factor = exam_factor(score)
        left = _deduct(lines, left, f"Kết quả thi {score} điểm", round(left * (1 - factor)))
        reason = f"Đạt mục tiêu {course.goal_cefr}, bài thi {score} điểm"
        return Statement(PASSED, tuple(lines), left, reason)
    if course.attempts >= MAX_ATTEMPTS and score is not None and score > CONSOLATION_MIN_SCORE:
        keep = min(left, round(course.tuition * CONSOLATION))
        left = _deduct(
            lines, left, f"Không đạt bài thi ({score} điểm): hoàn 40% học phí", left - keep
        )
        return Statement(FAILED, tuple(lines), left, "Không đạt bài thi, được hoàn 40% học phí")
    lines = _deduct_all(lines, left)
    if score is None:
        return Statement(ABANDONED, tuple(lines), 0, "Không hoàn credit: đã bỏ cuộc, không thi")
    return Statement(FAILED, tuple(lines), 0, "Không hoàn credit: khoá thất bại")


def _deduct_all(lines: list[Line], left: int) -> list[Line]:
    if left:
        lines.append(Line("Không đạt mục tiêu khoá học", -left))
    return lines
