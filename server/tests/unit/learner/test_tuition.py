"""Courses and the settlement statement: what is kept, what comes back, never below zero."""

from dataclasses import replace
from datetime import date

import pytest

from tutor.learner import effort as ef
from tutor.learner import tuition as tu

START = date(2026, 12, 1)


def course(**over):
    base = tu.Course("c1", "p1", "B1", 2, 5, 1, tu.tuition("B1", 2), START, tu.course_end(START, 2))
    return replace(base, **over)


def total(statement):
    return sum(line.amount for line in statement.lines)


def test_tuition_grows_with_the_goal_and_the_months():
    assert tu.tuition("A2", 4) == 4800 and tu.tuition("C1", 3) == 6600
    assert tu.tuition("B1", 0) == 1500
    with pytest.raises(ValueError):
        tu.tuition("A1", 2)
    assert tu.course_end(START, 2) == date(2027, 1, 29)  # 60 days, the first one included


def test_the_first_four_lessons_of_a_day_pay_the_ai_fee():
    assert [tu.charge_ai(n) for n in range(6)] == [10, 10, 10, 10, 0, 0]


def test_missions_needed_follow_the_days_committed():
    c = course()  # 60 days, 5 days a week, 2 passed missions a day (as the weekly quest asks)
    assert tu.MISSIONS_PER_DAY == ef.QUEST_MISSIONS_PER_DAY == 2
    assert tu.missions_needed(c) == round(60 / 7 * 5 * 2) == 86
    assert tu.missions_needed(replace(c, extra_days=3, ends_on=date(2027, 2, 1))) == 86
    assert tu.mission_rate(c, 200) == 1.0 and tu.mission_rate(c, -3) == 0.0


def test_the_exam_factor_runs_from_point_eight_at_the_pass_mark_to_one():
    assert [tu.exam_factor(s) for s in (60, 70, 80, 90, 100)] == [0.0, 0.8, 0.9, 1.0, 1.0]


def test_a_passed_course_gets_back_what_is_left_less_the_fees():
    c = replace(course(tuition=3000), attempts=2, best_score=80)
    s = tu.settle(c, ai_fees=600, missions_passed=round(86 * 0.95), passed=True)
    assert [(line.label_vi.split(" (")[0], line.amount) for line in s.lines] == [
        ("Học phí đã nạp", 3000),
        ("Phí hệ thống", -300),
        ("Phí thi lại", -300),
        ("Phí dùng AI", -600),
        ("Không hoàn thành nhiệm vụ", -84),  # 82 of 86
        ("Kết quả thi 80 điểm", -172),
    ]
    assert s.outcome == "passed" and s.refund == 1544 == total(s)


def test_an_excellent_learner_who_did_everything_pays_only_the_fees():
    c = replace(course(tuition=3000), attempts=1, best_score=95)
    s = tu.settle(c, ai_fees=0, missions_passed=500, passed=True)
    assert s.refund == 2700 == total(s)


def test_failing_both_tries_above_half_marks_refunds_forty_percent_at_most():
    c = replace(course(tuition=3000), attempts=2, best_score=62)
    s = tu.settle(c, ai_fees=600, missions_passed=10, passed=False)
    assert s.outcome == "failed" and s.refund == 1200 == total(s)
    poor = tu.settle(c, ai_fees=1700, missions_passed=10, passed=False)
    assert poor.refund == 700 == total(poor)  # never more than the fund holds


def test_giving_up_or_failing_badly_refunds_nothing_and_says_why():
    gave_up = tu.settle(course(), ai_fees=200, missions_passed=3, passed=False)
    assert gave_up.outcome == "abandoned" and gave_up.refund == 0 == total(gave_up)
    assert "bỏ cuộc" in gave_up.reason_vi
    once = tu.settle(replace(course(), attempts=1, best_score=65), 0, 50, passed=False)
    assert once.refund == 0  # one try and then gave up: no 40%
    bad = tu.settle(replace(course(), attempts=2, best_score=40), 0, 50, passed=False)
    assert bad.refund == 0 == total(bad) and "thất bại" in bad.reason_vi


def test_the_fund_never_goes_below_zero():
    c = replace(course(tuition=1000), attempts=2, extra_days=3, best_score=95)
    s = tu.settle(c, ai_fees=99_999, missions_passed=999, passed=True)
    assert s.refund == 0 == total(s) and all(line.amount <= 1000 for line in s.lines)
    assert tu.fund_left(c, 99_999) == 0 and tu.fund_left(course(), 100) == 2900


def test_when_the_final_exam_can_be_taken():
    c = course()  # ends 2027-01-29: the exam opens 14 days before
    assert tu.exam_state(c, START, at_target=False) == (False, date(2027, 1, 15))
    assert tu.exam_state(c, START, at_target=True) == (True, None)  # already at the goal
    assert tu.exam_state(c, date(2027, 1, 20), False) == (True, None)
    after_fail = replace(c, attempts=1, best_score=55, last_exam_on=date(2027, 1, 20))
    assert tu.exam_state(after_fail, date(2027, 1, 21), False) == (False, date(2027, 1, 23))
    assert tu.exam_state(after_fail, date(2027, 1, 23), False) == (True, None)
    assert tu.exam_state(replace(c, attempts=2), date(2027, 1, 23), False) == (False, None)
    assert tu.exam_state(c, date(2027, 1, 30), False) == (False, None)  # over
    assert tu.exam_state(replace(c, status="passed"), START, True) == (False, None)


def test_a_course_can_be_extended_once_before_it_ends():
    c = course()
    assert tu.can_extend(c, START) and not tu.can_extend(replace(c, extra_days=5), START)
    assert not tu.can_extend(c, date(2027, 1, 30)) and tu.is_over(c, date(2027, 1, 30))
    assert tu.fees_taken(replace(c, extra_days=20, attempts=2)) == 600  # 10% however long


def test_an_extension_never_closes_an_exam_that_was_open():
    c = replace(course(), extra_days=3, ends_on=date(2027, 2, 1))
    assert tu.exam_state(c, date(2027, 1, 15), False) == (True, None)


def test_an_extension_runs_one_day_to_one_month_past_the_end():
    c = course()  # ends 2027-01-29
    assert tu.latest_extension(c) == date(2027, 2, 28)  # February is shorter
    assert tu.add_month(date(2027, 3, 31)) == date(2027, 4, 30)
    assert tu.add_month(date(2027, 12, 15)) == date(2028, 1, 15)
    assert tu.extension_days(c, date(2027, 2, 5)) == 7
    assert tu.extension_days(c, date(2027, 2, 28)) == 30
    for bad in (date(2027, 1, 29), date(2027, 1, 20), date(2027, 3, 1)):
        with pytest.raises(ValueError):
            tu.extension_days(c, bad)
    s = tu.settle(replace(c, extra_days=12, best_score=None), 0, 0, passed=False)
    assert "Phí gia hạn 12 ngày (10%)" in [line.label_vi for line in s.lines]
