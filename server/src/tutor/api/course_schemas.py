"""REST shapes for the wallet and courses (camelCase on the wire)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from tutor.learner import free_talk as ft
from tutor.learner import tuition as tu
from tutor.learner.access import AccessView
from tutor.learner.course_service import CourseView, Quote
from tutor.learner.sqlite_wallet import SettledCourse, WalletEvent

Goal = Literal["A2", "B1", "B2", "C1"]


class _Api(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)


class ExtendIn(_Api):
    """Either how many days to add, or the new last day (one day to one month past the end)."""

    days: int | None = Field(default=None, ge=1, le=31)
    until: date | None = None


class CourseIn(_Api):
    goal_cefr: Goal
    months: int = Field(ge=1, le=12)
    days_per_week: int = Field(default=5, ge=3, le=7)


class QuoteOut(_Api):
    goal_cefr: str
    months: int
    days_per_week: int
    monthly: int
    tuition: int
    balance: int
    enough: bool
    ends_on: str

    @classmethod
    def of(cls, q: Quote) -> QuoteOut:
        return cls(
            goal_cefr=q.goal_cefr,
            months=q.months,
            days_per_week=q.days_per_week,
            monthly=q.monthly,
            tuition=q.tuition,
            balance=q.balance,
            enough=q.enough,
            ends_on=q.ends_on.isoformat(),
        )


class LineOut(_Api):
    label_vi: str
    amount: int


class StatementOut(_Api):
    outcome: str
    lines: tuple[LineOut, ...]
    refund: int
    reason_vi: str


class CourseOut(_Api):
    """A course while it runs (fund and progress), or settled (its statement)."""

    id: str
    goal_cefr: str
    months: int
    days_per_week: int
    tuition: int
    started_on: str
    ends_on: str
    status: str
    extra_days: int  # the one extension, in days (0: none yet)
    attempts: int
    max_attempts: int = tu.MAX_ATTEMPTS
    best_score: int | None
    days_left: int = 0
    ai_fees: int = 0
    fund_left: int = 0
    missions_passed: int = 0
    missions_needed: int = 0
    exam_open: bool = False
    exam_opens_on: str | None = None
    can_extend: bool = False
    extend_until_max: str | None = None  # the latest end an extension may choose
    extend_fee: int = 0
    pass_mark: int = tu.EXAM_PASS
    statement: StatementOut | None = None
    settled_at: str | None = None

    @classmethod
    def running(cls, v: CourseView) -> CourseOut:
        c = v.course
        return cls(
            **_basics(c),
            days_left=v.days_left,
            ai_fees=v.ai_fees,
            fund_left=v.fund_left,
            missions_passed=v.missions_passed,
            missions_needed=v.missions_needed,
            exam_open=v.exam_open,
            exam_opens_on=v.exam_opens_on.isoformat() if v.exam_opens_on else None,
            can_extend=v.can_extend,
            extend_until_max=tu.latest_extension(c).isoformat() if v.can_extend else None,
            extend_fee=tu.fee(c, tu.EXTEND_FEE),
        )

    @classmethod
    def settled(cls, s: SettledCourse) -> CourseOut:
        st = s.statement
        statement = (
            StatementOut(
                outcome=st.outcome,
                lines=tuple(LineOut(label_vi=x.label_vi, amount=x.amount) for x in st.lines),
                refund=st.refund,
                reason_vi=st.reason_vi,
            )
            if st
            else None
        )
        return cls(**_basics(s.course), statement=statement, settled_at=s.settled_at)


def _basics(c: tu.Course) -> dict[str, object]:
    return {
        "id": c.id,
        "goal_cefr": c.goal_cefr,
        "months": c.months,
        "days_per_week": c.days_per_week,
        "tuition": c.tuition,
        "started_on": c.started_on.isoformat(),
        "ends_on": c.ends_on.isoformat(),
        "status": c.status,
        "extra_days": c.extra_days,
        "attempts": c.attempts,
        "best_score": c.best_score,
    }


class WalletEventOut(_Api):
    id: int
    kind: str
    amount: int
    balance_after: int
    course_id: str | None
    detail: str
    at: str

    @classmethod
    def of(cls, e: WalletEvent) -> WalletEventOut:
        return cls(
            id=e.id,
            kind=e.kind,
            amount=e.amount,
            balance_after=e.balance_after,
            course_id=e.course_id,
            detail=e.detail,
            at=e.created_at,
        )


class WalletOut(_Api):
    balance: int
    credit_vnd: int = tu.CREDIT_VND
    events: tuple[WalletEventOut, ...]
    more: bool  # older events exist


class FreeTalkOut(_Api):
    """Free talk today (learner/free_talk.py): times in whole seconds, chats counted."""

    used_s: int
    left_s: int
    allowance_s: int
    lesson_max_s: int
    chats_left: int
    chats_allowed: int
    extra_chats: int
    extra_price: int

    @classmethod
    def of(cls, day: ft.FreeTalkDay) -> FreeTalkOut:
        return cls(
            used_s=round(day.used_s),
            left_s=int(day.left_s),
            allowance_s=int(day.allowance_s),
            lesson_max_s=ft.LESSON_MAX_MIN * 60,
            chats_left=day.chats_left,
            chats_allowed=day.chats_allowed,
            extra_chats=ft.EXTRA_CHATS,
            extra_price=ft.EXTRA_PRICE,
        )


class AccessOut(_Api):
    """What the learner may do live: "enroll" (no course yet), "placement" (the placement test
    first) or "open" (missions and free talk)."""

    stage: Literal["enroll", "placement", "open"]
    free_talk: FreeTalkOut

    @classmethod
    def of(cls, view: AccessView) -> AccessOut:
        return cls(stage=view.stage, free_talk=FreeTalkOut.of(view.free_talk))
