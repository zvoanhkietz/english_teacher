"""The admin page's "AI cost" section: what Claude cost for each learner, in tokens, USD and
credit, next to the AI fee they paid (server: learner/sqlite_ai_usage.py)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from tutor.learner import tuition as tu
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_ai_usage import CostReport, LearnerCost
from tutor.llm.usage import Usage


def to_credit(usd: float) -> float:
    """USD at API prices -> credit (approximate: one rate, see tuition.USD_VND)."""
    return round(usd * tu.USD_VND / tu.CREDIT_VND, 1)


def _usage(u: Usage) -> dict[str, Any]:
    return {
        "inputTokens": u.input_tokens,
        "outputTokens": u.output_tokens,
        "cacheReadTokens": u.cache_read_tokens,
        "cacheWriteTokens": u.cache_write_tokens,
        "costUsd": round(u.cost_usd, 4),
        "costCredit": to_credit(u.cost_usd),
    }


def _learner(row: LearnerCost) -> dict[str, Any]:
    cost = to_credit(row.usage.cost_usd)
    return {
        "profileId": row.profile_id,
        "name": row.name,
        "account": row.email,
        "lessons": row.lessons,
        **_usage(row.usage),
        "feeCredit": row.fee_credit,
        # what the fee left after Claude's cost: below zero, this learner costs more than they pay
        "marginCredit": round(row.fee_credit - cost, 1),
    }


def cost_out(report: CostReport, days: int) -> dict[str, Any]:
    learners = [_learner(r) for r in report.learners]
    total = sum((r.usage for r in report.learners), Usage()) + report.system
    fees = sum(r.fee_credit for r in report.learners)
    return {
        "days": days,
        "usdToCredit": tu.USD_VND / tu.CREDIT_VND,
        "countedSince": report.counted_since,
        "learners": learners,
        "system": _usage(report.system),
        "total": {
            **_usage(total),
            "lessons": sum(r.lessons for r in report.learners),
            "feeCredit": fees,
            "marginCredit": round(fees - to_credit(total.cost_usd), 1),
        },
    }


async def ai_costs(service: LearnerService, days: int) -> dict[str, Any] | None:
    """None on a server that does not count what Claude costs."""
    if service.ai_usage is None:
        return None
    since = (service.clock() - timedelta(days=days)).isoformat()
    return cost_out(await service.ai_usage.report(since), days)
