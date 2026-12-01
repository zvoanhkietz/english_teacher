"""SQLite storage of what Claude costs: every call's tokens and cost (`ai_usage`), and the admin
page's report of it per learner, next to the AI fee each one paid.

A lesson's cost is also kept on the lesson (`lessons.ai_cost_usd`), which is all there is for
lessons from before tokens were counted: the report takes a lesson's cost from there, tokens
from `ai_usage`, and the cost of the admin page's own analyses from `ai_usage` alone.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from tutor.llm.usage import GRADING, LESSON, PURPOSES, Usage
from tutor.store.db import Database

_LESSON_PURPOSES = (LESSON, GRADING)


@dataclass(frozen=True, slots=True)
class LearnerCost:
    profile_id: str | None  # None: the admin's own analyses (no learner)
    name: str
    email: str | None
    lessons: int  # lessons in which the learner spoke
    usage: Usage
    fee_credit: int  # the AI fee the learner paid (wallet and course)


@dataclass(frozen=True, slots=True)
class CostReport:
    since: str
    learners: tuple[LearnerCost, ...]
    system: Usage  # the digests: not any one learner's
    counted_since: str | None  # the first call whose tokens were counted


def record_usage(
    c: sqlite3.Connection,
    purpose: str,
    usage: Usage,
    at: str,
    profile_id: str | None = None,
    lesson_id: str | None = None,
) -> None:
    """One call (inside a transaction): a lesson's or a grading's cost also goes on the lesson."""
    if purpose not in PURPOSES:
        raise ValueError(f"unknown purpose {purpose!r}")
    if usage.empty:
        return
    c.execute(
        "INSERT INTO ai_usage (profile_id, lesson_id, purpose, input_tokens, output_tokens,"
        " cache_read_tokens, cache_write_tokens, cost_usd, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            profile_id,
            lesson_id,
            purpose,
            usage.input_tokens,
            usage.output_tokens,
            usage.cache_read_tokens,
            usage.cache_write_tokens,
            usage.cost_usd,
            at,
        ),
    )
    if lesson_id is not None and purpose in _LESSON_PURPOSES and usage.cost_usd > 0:
        c.execute(
            "UPDATE lessons SET ai_cost_usd = ai_cost_usd + ? WHERE id = ?",
            (usage.cost_usd, lesson_id),
        )


_TOKENS = (
    "COALESCE(SUM(input_tokens), 0), COALESCE(SUM(output_tokens), 0),"
    " COALESCE(SUM(cache_read_tokens), 0), COALESCE(SUM(cache_write_tokens), 0)"
)

_PER_LEARNER = f"""
SELECT p.id, p.name, p.owner_email,
  (SELECT COUNT(*) FROM lessons l
     WHERE l.profile_id = p.id AND l.started_at >= :since AND l.learner_turns > 0),
  (SELECT COALESCE(SUM(l.ai_cost_usd), 0) FROM lessons l
     WHERE l.profile_id = p.id AND l.started_at >= :since),
  (SELECT COALESCE(SUM(u.cost_usd), 0) FROM ai_usage u
     WHERE u.profile_id = p.id AND u.created_at >= :since
       AND u.purpose NOT IN ('{LESSON}', '{GRADING}')),
  (SELECT COALESCE(SUM(-w.amount), 0) FROM wallet_events w
     WHERE w.profile_id = p.id AND w.kind = 'ai_fee' AND w.created_at >= :since)
  + (SELECT COALESCE(SUM(e.amount), 0) FROM course_events e JOIN courses k ON k.id = e.course_id
     WHERE k.profile_id = p.id AND e.kind = 'ai_fee' AND e.created_at >= :since)
FROM profiles p
"""


def _tokens(c: sqlite3.Connection, where: str, args: tuple[object, ...], usd: float) -> Usage:
    row = c.execute(f"SELECT {_TOKENS} FROM ai_usage WHERE {where}", args).fetchone()
    return Usage(int(row[0]), int(row[1]), int(row[2]), int(row[3]), usd)


class SqliteAiUsageRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def record(
        self,
        purpose: str,
        usage: Usage,
        at: str,
        profile_id: str | None = None,
        lesson_id: str | None = None,
    ) -> None:
        if purpose not in PURPOSES:  # a bug in the caller, not a storage failure
            raise ValueError(f"unknown purpose {purpose!r}")
        await self._db.call(lambda c: record_usage(c, purpose, usage, at, profile_id, lesson_id))

    async def report(self, since: str) -> CostReport:
        def run(c: sqlite3.Connection) -> CostReport:
            learners = []
            for row in c.execute(_PER_LEARNER, {"since": since}).fetchall():
                pid, name, email, lessons, lesson_usd, other_usd, fee = tuple(row)
                usd = float(lesson_usd) + float(other_usd)
                usage = _tokens(c, "profile_id = ? AND created_at >= ?", (pid, since), usd)
                learners.append(LearnerCost(pid, name, email, int(lessons), usage, int(fee)))
            system_usd = c.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) FROM ai_usage"
                " WHERE profile_id IS NULL AND created_at >= ?",
                (since,),
            ).fetchone()[0]
            system = _tokens(
                c, "profile_id IS NULL AND created_at >= ?", (since,), float(system_usd)
            )
            first = c.execute("SELECT MIN(created_at) FROM ai_usage").fetchone()[0]
            ranked = sorted(learners, key=lambda x: (-x.usage.cost_usd, -x.lessons, x.name))
            return CostReport(since, tuple(ranked), system, first)

        return await self._db.call(run)
