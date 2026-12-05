"""SQLite storage for profiles and lessons. Every query is parameterised."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from typing import Any

from tutor.learner.challenges import Round
from tutor.learner.models import (
    Evaluation,
    Lesson,
    LessonEnd,
    LessonStatus,
    Mistake,
    NotebookMistake,
    Profile,
    PronAttempt,
    RecurringMistake,
    Turn,
    normalize,
)
from tutor.learner.sqlite_ai_usage import record_usage
from tutor.llm.usage import Usage
from tutor.store.db import Database

MAX_FACTS_PER_PROFILE = 30
_PROFILE_COLUMNS = (
    "id, name, kind, created_at, avatar, occupation, interests, daily_goal_min, cefr,"
    " cefr_confidence, keep_audio, goal_cefr, goal_months, goal_set_at, commit_days, owner_email,"
    " level_source"
)
_LESSON_COLUMNS = (
    "id, profile_id, started_at, ended_at, duration_s, status, mission_id, learner_turns,"
    " learner_seconds, recap, cefr, overall, speaking, listening, summary_vi, eval_attempts,"
    " metrics_json, report_json"
)


def _profile(row: sqlite3.Row) -> Profile:
    return Profile(**{**dict(row), "keep_audio": bool(row["keep_audio"])})


def _json(text: str | None) -> dict[str, Any] | None:
    if not text:
        return None
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _lesson(row: sqlite3.Row) -> Lesson:
    data = dict(row)
    metrics, report = data.pop("metrics_json"), data.pop("report_json")
    return Lesson(**data, metrics=_json(metrics), report=_json(report))


def _turn(row: sqlite3.Row) -> Turn:
    seen = row["saw_text"]
    return Turn(
        **{
            **dict(row),
            "interrupted": bool(row["interrupted"]),
            "saw_text": None if seen is None else bool(seen),
        }
    )


class SqliteProfileRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def find_all(self) -> tuple[Profile, ...]:
        sql = f"SELECT {_PROFILE_COLUMNS} FROM profiles ORDER BY created_at"
        rows = await self._db.call(lambda c: c.execute(sql).fetchall())
        return tuple(_profile(r) for r in rows)

    async def find_by_id(self, profile_id: str) -> Profile | None:
        sql = f"SELECT {_PROFILE_COLUMNS} FROM profiles WHERE id = ?"
        row = await self._db.call(lambda c: c.execute(sql, (profile_id,)).fetchone())
        return _profile(row) if row else None

    async def create(self, profile: Profile) -> Profile:
        values = asdict(profile)
        sql = (
            f"INSERT INTO profiles ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})"
        )
        await self._db.call(lambda c: c.execute(sql, tuple(values.values())))
        return profile

    async def update(self, profile: Profile) -> Profile:
        sql = (
            "UPDATE profiles SET name = ?, kind = ?, avatar = ?, occupation = ?, interests = ?,"
            " daily_goal_min = ?, cefr = ?, cefr_confidence = ?, keep_audio = ?, goal_cefr = ?,"
            " goal_months = ?, goal_set_at = ?, commit_days = ? WHERE id = ?"
        )
        args = (
            profile.name,
            profile.kind,
            profile.avatar,
            profile.occupation,
            profile.interests,
            profile.daily_goal_min,
            profile.cefr,
            profile.cefr_confidence,
            int(profile.keep_audio),
            profile.goal_cefr,
            profile.goal_months,
            profile.goal_set_at,
            profile.commit_days,
            profile.id,
        )
        await self._db.call(lambda c: c.execute(sql, args))
        return profile

    async def set_level(self, profile_id: str, cefr: str, confidence: float) -> None:
        sql = "UPDATE profiles SET cefr = ?, cefr_confidence = ? WHERE id = ?"
        await self._db.call(lambda c: c.execute(sql, (cefr, confidence, profile_id)))

    async def set_level_source(self, profile_id: str, source: str) -> None:
        sql = "UPDATE profiles SET level_source = ? WHERE id = ?"
        await self._db.call(lambda c: c.execute(sql, (source, profile_id)))

    async def delete(self, profile_id: str) -> bool:
        sql = "DELETE FROM profiles WHERE id = ?"
        deleted = await self._db.call(lambda c: c.execute(sql, (profile_id,)).rowcount)
        return bool(deleted)


class SqliteLessonRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, lesson: Lesson) -> Lesson:
        sql = (
            "INSERT INTO lessons (id, profile_id, started_at, status, mission_id)"
            " VALUES (?, ?, ?, ?, ?)"
        )
        args = (lesson.id, lesson.profile_id, lesson.started_at, lesson.status, lesson.mission_id)
        await self._db.call(lambda c: c.execute(sql, args))
        return lesson

    async def set_mission(self, lesson_id: str, mission_id: str) -> None:
        sql = "UPDATE lessons SET mission_id = ? WHERE id = ?"
        await self._db.call(lambda c: c.execute(sql, (mission_id, lesson_id)))

    async def append_turn(self, turn: Turn) -> None:
        sql = (
            "INSERT INTO turns (lesson_id, seq, who, lang, text, seconds, words, mean_p,"
            " latency_ms, interrupted, speech_s, pauses, runs, saw_text)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        args = (
            turn.lesson_id,
            turn.seq,
            turn.who,
            turn.lang,
            turn.text,
            turn.seconds,
            turn.words,
            turn.mean_p,
            turn.latency_ms,
            int(turn.interrupted),
            turn.speech_s,
            turn.pauses,
            turn.runs,
            None if turn.saw_text is None else int(turn.saw_text),
        )
        await self._db.call(lambda c: c.execute(sql, args))

    async def delete_turn(self, lesson_id: str, seq: int) -> None:
        sql = "DELETE FROM turns WHERE lesson_id = ? AND seq = ?"
        await self._db.call(lambda c: c.execute(sql, (lesson_id, seq)))

    async def append_event(self, lesson_id: str, kind: str, at_s: float) -> None:
        sql = "INSERT INTO lesson_events (lesson_id, kind, at_s) VALUES (?, ?, ?)"
        await self._db.call(lambda c: c.execute(sql, (lesson_id, kind, at_s)))

    async def append_mistake(self, mistake: Mistake) -> None:
        sql = (
            "INSERT INTO mistakes (lesson_id, profile_id, kind, said, better, why_vi, key,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
        )
        args = (
            mistake.lesson_id,
            mistake.profile_id,
            mistake.kind,
            mistake.said,
            mistake.better,
            mistake.why_vi,
            mistake.key,
            mistake.created_at,
        )
        await self._db.call(lambda c: c.execute(sql, args))

    async def add_fact(self, profile_id: str, lesson_id: str, text: str, created_at: str) -> None:
        def run(c: sqlite3.Connection) -> None:
            c.execute(
                "INSERT OR IGNORE INTO facts (profile_id, lesson_id, text, text_norm, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (profile_id, lesson_id, text, normalize(text), created_at),
            )
            c.execute(  # keep only the newest facts
                "DELETE FROM facts WHERE profile_id = ? AND id NOT IN ("
                " SELECT id FROM facts WHERE profile_id = ? ORDER BY id DESC LIMIT ?)",
                (profile_id, profile_id, MAX_FACTS_PER_PROFILE),
            )

        await self._db.call(run)

    async def add_ai_usage(self, lesson_id: str, purpose: str, usage: Usage) -> None:
        """What Claude used for this lesson (Emma's turns, or its grading), counted on the day
        of the lesson."""
        if usage.empty:
            return

        def run(c: sqlite3.Connection) -> None:
            row = c.execute(
                "SELECT profile_id, started_at FROM lessons WHERE id = ?", (lesson_id,)
            ).fetchone()
            if row is not None:
                record_usage(c, purpose, usage, row[1], row[0], lesson_id)

        await self._db.call(run)

    async def ai_cost_since(self, since: str) -> tuple[int, float]:
        sql = (
            "SELECT COUNT(*), COALESCE(SUM(ai_cost_usd), 0) FROM lessons"
            " WHERE started_at >= ? AND learner_turns > 0"
        )
        row = await self._db.call(lambda c: c.execute(sql, (since,)).fetchone())
        return int(row[0]), float(row[1])

    async def finish(self, end: LessonEnd) -> None:
        sql = (
            "UPDATE lessons SET ended_at = ?, duration_s = ?, status = ?, learner_turns = ?,"
            " learner_seconds = ?, recap = ?, cefr = ? WHERE id = ?"
        )
        args = (
            end.ended_at,
            end.duration_s,
            end.status,
            end.learner_turns,
            end.learner_seconds,
            end.recap,
            end.cefr,
            end.lesson_id,
        )
        await self._db.call(lambda c: c.execute(sql, args))

    async def close_stale(self, ended_at: str) -> int:
        # The app stopped mid-lesson: rebuild the counts from the stored turns and estimate the
        # length as speaking time (learner seconds + Emma's words at 2.5 per second) plus waits.
        sql = (
            "UPDATE lessons SET status = 'recorded', ended_at = ?,"
            " learner_turns = (SELECT COUNT(*) FROM turns t"
            "   WHERE t.lesson_id = lessons.id AND t.who = 'learner'),"
            " learner_seconds = (SELECT COALESCE(SUM(t.seconds), 0) FROM turns t"
            "   WHERE t.lesson_id = lessons.id AND t.who = 'learner'),"
            " duration_s = (SELECT COALESCE(SUM(CASE WHEN t.who = 'learner'"
            "   THEN COALESCE(t.seconds, 0) + COALESCE(t.latency_ms, 0) / 1000.0"
            "   ELSE COALESCE(t.words, 0) / 2.5 END), 0) FROM turns t"
            "   WHERE t.lesson_id = lessons.id)"
            " WHERE status = 'active'"
        )
        return int(await self._db.call(lambda c: c.execute(sql, (ended_at,)).rowcount))

    async def find_by_id(self, lesson_id: str) -> Lesson | None:
        sql = f"SELECT {_LESSON_COLUMNS} FROM lessons WHERE id = ?"
        row = await self._db.call(lambda c: c.execute(sql, (lesson_id,)).fetchone())
        return _lesson(row) if row else None

    async def find_turns(self, lesson_id: str) -> tuple[Turn, ...]:
        sql = (
            "SELECT lesson_id, seq, who, text, lang, seconds, words, mean_p, latency_ms,"
            " interrupted, speech_s, pauses, runs, saw_text"
            " FROM turns WHERE lesson_id = ? ORDER BY seq"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (lesson_id,)).fetchall())
        return tuple(_turn(r) for r in rows)

    async def append_pron_attempt(self, lesson_id: str, attempt: PronAttempt, at: str) -> None:
        sql = (
            "INSERT INTO pron_attempts (lesson_id, text, percent, weak, created_at)"
            " VALUES (?, ?, ?, ?, ?)"
        )
        args = (lesson_id, attempt.text, attempt.percent, " ".join(attempt.weak), at)
        await self._db.call(lambda c: c.execute(sql, args))

    async def find_pron_attempts(self, lesson_id: str) -> tuple[PronAttempt, ...]:
        sql = "SELECT text, percent, weak FROM pron_attempts WHERE lesson_id = ? ORDER BY id"
        rows = await self._db.call(lambda c: c.execute(sql, (lesson_id,)).fetchall())
        return tuple(PronAttempt(r["text"], r["percent"], tuple(r["weak"].split())) for r in rows)

    async def find_mistakes(self, lesson_id: str) -> tuple[Mistake, ...]:
        sql = (
            "SELECT lesson_id, profile_id, kind, better, created_at, said, why_vi"
            " FROM mistakes WHERE lesson_id = ? ORDER BY id"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (lesson_id,)).fetchall())
        return tuple(Mistake(**dict(r)) for r in rows)

    async def find_by_profile(
        self, profile_id: str, page: int, limit: int
    ) -> tuple[tuple[Lesson, ...], int]:
        where = "profile_id = ? AND status != 'active'"
        sql = (
            f"SELECT {_LESSON_COLUMNS} FROM lessons WHERE {where}"
            " ORDER BY started_at DESC LIMIT ? OFFSET ?"
        )
        offset = (max(1, page) - 1) * limit

        def run(c: sqlite3.Connection) -> tuple[list[sqlite3.Row], int]:
            rows = c.execute(sql, (profile_id, limit, offset)).fetchall()
            total = c.execute(f"SELECT COUNT(*) FROM lessons WHERE {where}", (profile_id,))
            return rows, int(total.fetchone()[0])

        rows, total = await self._db.call(run)
        return tuple(_lesson(r) for r in rows), total

    async def find_recent_recaps(self, profile_id: str, n: int) -> tuple[str, ...]:
        # the grader's note to Emma when there is one, else her own goodbye
        sql = (
            "SELECT COALESCE(NULLIF(memory, ''), recap) AS recap FROM lessons"
            " WHERE profile_id = ? AND (memory != '' OR recap != '')"
            " ORDER BY started_at DESC LIMIT ?"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, n)).fetchall())
        return tuple(r["recap"] for r in rows)

    async def find_recurring_mistakes(
        self, profile_id: str, n: int
    ) -> tuple[RecurringMistake, ...]:
        sql = (
            # with a single MAX(), SQLite takes the other columns from that (newest) row
            "SELECT said, better, COUNT(*) AS count, MAX(id) AS newest FROM mistakes"
            # in two lessons or more: Emma practises these, not a slip said twice in one go
            " WHERE profile_id = ? GROUP BY key HAVING COUNT(DISTINCT lesson_id) >= 2"
            " ORDER BY count DESC, newest DESC LIMIT ?"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, n)).fetchall())
        return tuple(RecurringMistake(r["said"], r["better"], r["count"]) for r in rows)

    async def find_facts(self, profile_id: str, n: int) -> tuple[str, ...]:
        sql = "SELECT text FROM facts WHERE profile_id = ? ORDER BY id DESC LIMIT ?"
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, n)).fetchall())
        return tuple(r["text"] for r in rows)

    async def find_events(self, lesson_id: str) -> tuple[str, ...]:
        sql = "SELECT kind FROM lesson_events WHERE lesson_id = ? ORDER BY id"
        rows = await self._db.call(lambda c: c.execute(sql, (lesson_id,)).fetchall())
        return tuple(r["kind"] for r in rows)

    async def save_evaluation(self, evaluation: Evaluation) -> None:
        e = evaluation
        sql = (
            "UPDATE lessons SET status = ?, metrics_json = ?, report_json = ?, overall = ?,"
            " speaking = ?, listening = ?, summary_vi = ?, eval_cefr = ?, eval_confidence = ?,"
            " memory = ?, eval_attempts = eval_attempts + ? WHERE id = ?"
        )
        args = (
            e.status,
            json.dumps(e.metrics, ensure_ascii=False),
            json.dumps(e.report, ensure_ascii=False) if e.report is not None else None,
            e.overall,
            e.speaking,
            e.listening,
            e.summary_vi,
            e.eval_cefr,
            e.eval_confidence,
            e.memory,
            int(e.attempted),
            e.lesson_id,
        )
        await self._db.call(lambda c: c.execute(sql, args))

    async def find_by_status(
        self, statuses: tuple[LessonStatus, ...], max_attempts: int
    ) -> tuple[Lesson, ...]:
        marks = ", ".join("?" for _ in statuses)
        sql = (
            f"SELECT {_LESSON_COLUMNS} FROM lessons WHERE status IN ({marks})"
            " AND eval_attempts < ? ORDER BY started_at"
        )
        args = (*statuses, max_attempts)
        rows = await self._db.call(lambda c: c.execute(sql, args).fetchall())
        return tuple(_lesson(r) for r in rows)

    async def find_level_proposals(self, profile_id: str, n: int) -> tuple[tuple[str, float], ...]:
        sql = (
            "SELECT eval_cefr, eval_confidence FROM lessons WHERE profile_id = ?"
            " AND status = 'evaluated' AND eval_cefr IS NOT NULL ORDER BY started_at DESC LIMIT ?"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, n)).fetchall())
        return tuple((r["eval_cefr"], float(r["eval_confidence"] or 0.0)) for r in rows)

    async def find_known_mistake_keys(self, profile_id: str, except_lesson: str) -> frozenset[str]:
        sql = "SELECT DISTINCT key FROM mistakes WHERE profile_id = ? AND lesson_id != ?"
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, except_lesson)).fetchall())
        return frozenset(r["key"] for r in rows)

    async def find_since(self, profile_id: str, since: str) -> tuple[Lesson, ...]:
        sql = (
            f"SELECT {_LESSON_COLUMNS} FROM lessons WHERE profile_id = ? AND started_at >= ?"
            " AND status != 'active' ORDER BY started_at"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, since)).fetchall())
        return tuple(_lesson(r) for r in rows)

    async def find_scored(self, profile_id: str, n: int) -> tuple[Lesson, ...]:
        sql = (
            f"SELECT {_LESSON_COLUMNS} FROM lessons WHERE profile_id = ? AND overall IS NOT NULL"
            " ORDER BY started_at DESC LIMIT ?"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, n)).fetchall())
        return tuple(_lesson(r) for r in rows)

    async def append_round(self, lesson_id: str, r: Round) -> None:
        sql = (
            "INSERT INTO rounds (lesson_id, kind, item, said, meaning_vi, hints, solved, points,"
            " max_points, percent) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        args = (
            lesson_id,
            r.kind,
            r.item,
            r.said,
            r.meaning_vi,
            r.hints,
            int(r.solved),
            r.points,
            r.max_points,
            r.percent,
        )
        await self._db.call(lambda c: c.execute(sql, args))

    async def find_rounds(self, lesson_id: str) -> tuple[Round, ...]:
        sql = (
            "SELECT kind, item, points, max_points, said, meaning_vi, hints, solved, percent"
            " FROM rounds WHERE lesson_id = ? ORDER BY id"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (lesson_id,)).fetchall())
        return tuple(Round(**{**dict(r), "solved": bool(r["solved"])}) for r in rows)

    async def find_mistake_book(self, profile_id: str, n: int) -> tuple[NotebookMistake, ...]:
        sql = (
            # with a single MAX(), SQLite takes the other columns from that (newest) row
            "SELECT kind, said, better, why_vi, COUNT(*) AS count, MAX(id) AS newest,"
            " created_at AS last_at FROM mistakes WHERE profile_id = ? GROUP BY key"
            " ORDER BY count DESC, newest DESC LIMIT ?"
        )
        rows = await self._db.call(lambda c: c.execute(sql, (profile_id, n)).fetchall())
        return tuple(
            NotebookMistake(
                r["kind"], r["said"], r["better"], r["why_vi"], r["count"], r["last_at"]
            )
            for r in rows
        )
