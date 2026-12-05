"""Schema history. Each entry is one version: its statements run in a single transaction.

Never edit a released entry; add a new one. `PRAGMA user_version` records how many have run.
"""

from __future__ import annotations

_V1_PROFILES_AND_LESSONS: tuple[str, ...] = (
    """
    CREATE TABLE profiles (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('adult', 'child')),
        avatar TEXT NOT NULL DEFAULT '',
        occupation TEXT NOT NULL DEFAULT '',
        interests TEXT NOT NULL DEFAULT '',
        daily_goal_min INTEGER NOT NULL DEFAULT 10,
        cefr TEXT,
        cefr_confidence REAL NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE lessons (
        id TEXT PRIMARY KEY,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        started_at TEXT NOT NULL,
        ended_at TEXT,
        duration_s REAL NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'active'
            CHECK (status IN ('active', 'recorded', 'evaluated', 'skipped', 'failed')),
        mission_id TEXT,
        learner_turns INTEGER NOT NULL DEFAULT 0,
        learner_seconds REAL NOT NULL DEFAULT 0,
        recap TEXT NOT NULL DEFAULT '',
        cefr TEXT,
        metrics_json TEXT,
        report_json TEXT,
        overall REAL,
        speaking REAL,
        listening REAL,
        summary_vi TEXT,
        eval_attempts INTEGER NOT NULL DEFAULT 0
    )
    """,
    "CREATE INDEX lessons_by_profile ON lessons (profile_id, started_at DESC)",
    """
    CREATE TABLE turns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
        seq INTEGER NOT NULL,
        who TEXT NOT NULL CHECK (who IN ('learner', 'teacher')),
        lang TEXT NOT NULL DEFAULT 'en',
        text TEXT NOT NULL,
        seconds REAL,
        words INTEGER,
        mean_p REAL,
        latency_ms INTEGER,
        interrupted INTEGER NOT NULL DEFAULT 0
    )
    """,
    "CREATE INDEX turns_by_lesson ON turns (lesson_id, seq)",
    """
    CREATE TABLE lesson_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        at_s REAL NOT NULL
    )
    """,
    """
    CREATE TABLE mistakes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        said TEXT NOT NULL DEFAULT '',
        better TEXT NOT NULL,
        why_vi TEXT NOT NULL DEFAULT '',
        key TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX mistakes_by_profile ON mistakes (profile_id, key)",
    """
    CREATE TABLE facts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        lesson_id TEXT REFERENCES lessons(id) ON DELETE SET NULL,
        text TEXT NOT NULL,
        text_norm TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE (profile_id, text_norm)
    )
    """,
)

# P2: grading. The grader's level estimate is kept per lesson so the profile level only moves
# when two lessons in a row agree; `memory` is the grader's note to Emma for next time.
_V2_GRADING: tuple[str, ...] = (
    "ALTER TABLE lessons ADD COLUMN eval_cefr TEXT",
    "ALTER TABLE lessons ADD COLUMN eval_confidence REAL",
    "ALTER TABLE lessons ADD COLUMN memory TEXT NOT NULL DEFAULT ''",
    "CREATE INDEX lessons_by_status ON lessons (status)",
)

# P3: roadmap progress per skill, and lesson missions (suggested topics included)
_V3_ROADMAP: tuple[str, ...] = (
    """
    CREATE TABLE skill_progress (
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        skill_id TEXT NOT NULL,
        mastery REAL NOT NULL DEFAULT 0,
        ratings INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (profile_id, skill_id)
    )
    """,
    """
    CREATE TABLE missions (
        id TEXT PRIMARY KEY,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        type TEXT NOT NULL,
        skill_id TEXT NOT NULL DEFAULT '',
        title_en TEXT NOT NULL,
        title_vi TEXT NOT NULL,
        brief_en TEXT NOT NULL DEFAULT '',
        why_vi TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'suggested'
            CHECK (status IN ('suggested', 'active', 'done', 'failed', 'skipped')),
        lesson_id TEXT REFERENCES lessons(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX missions_by_profile ON missions (profile_id, status, created_at DESC)",
)

# P4: the game. XP state per profile, the XP ledger (what was asked and what really moved),
# and badges (each earned once).
_V4_GAME: tuple[str, ...] = (
    """
    CREATE TABLE game_state (
        profile_id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
        level INTEGER NOT NULL DEFAULT 1,
        xp INTEGER NOT NULL DEFAULT 0,
        streak INTEGER NOT NULL DEFAULT 0,
        best_streak INTEGER NOT NULL DEFAULT 0,
        last_active TEXT,
        missed_penalized INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE xp_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        lesson_id TEXT REFERENCES lessons(id) ON DELETE SET NULL,
        reason TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        delta_requested INTEGER NOT NULL,
        delta_applied INTEGER NOT NULL,
        level_after INTEGER NOT NULL,
        xp_after INTEGER NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX xp_events_by_profile ON xp_events (profile_id, id DESC)",
    "CREATE INDEX xp_events_by_lesson ON xp_events (lesson_id)",
    """
    CREATE TABLE badges (
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        badge_id TEXT NOT NULL,
        earned_at TEXT NOT NULL,
        lesson_id TEXT REFERENCES lessons(id) ON DELETE SET NULL,
        PRIMARY KEY (profile_id, badge_id)
    )
    """,
)

# P5: whether this learner's utterances may be kept as WAV files for debugging (off by default)
_V5_SETTINGS: tuple[str, ...] = (
    "ALTER TABLE profiles ADD COLUMN keep_audio INTEGER NOT NULL DEFAULT 0",
)

# P6: scored challenges, one row per round (a guessed word, a repeated sentence, an answer)
_V6_ROUNDS: tuple[str, ...] = (
    """
    CREATE TABLE rounds (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        item TEXT NOT NULL,
        said TEXT NOT NULL DEFAULT '',
        meaning_vi TEXT NOT NULL DEFAULT '',
        hints INTEGER NOT NULL DEFAULT 0,
        solved INTEGER NOT NULL DEFAULT 1,
        points INTEGER NOT NULL,
        max_points INTEGER NOT NULL,
        percent INTEGER
    )
    """,
    "CREATE INDEX rounds_by_lesson ON rounds (lesson_id, id)",
)

# P7: the learner's goal ("B1 in four months"), so the app can show the pace it takes
_V7_GOAL: tuple[str, ...] = (
    "ALTER TABLE profiles ADD COLUMN goal_cefr TEXT",
    "ALTER TABLE profiles ADD COLUMN goal_months INTEGER NOT NULL DEFAULT 4",
    "ALTER TABLE profiles ADD COLUMN goal_set_at TEXT",
)

# P8: competency. What the learner can do, per skill, on one absolute scale; and the evidence
# every change came from (append-only, so a number can always be explained)
_V8_COMPETENCY: tuple[str, ...] = (
    """
    CREATE TABLE skill_state (
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        skill TEXT NOT NULL,
        ability REAL NOT NULL,
        peak REAL NOT NULL,
        confidence REAL NOT NULL,
        evidence_count INTEGER NOT NULL,
        last_evidence_on TEXT,
        secured_band INTEGER,
        PRIMARY KEY (profile_id, skill)
    )
    """,
    """
    CREATE TABLE skill_evidence (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        lesson_id TEXT REFERENCES lessons(id) ON DELETE SET NULL,
        skill TEXT NOT NULL,
        value REAL NOT NULL,
        weight REAL NOT NULL,
        source TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        ability_before REAL NOT NULL,
        ability_after REAL NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX skill_evidence_by_profile ON skill_evidence (profile_id, skill, id DESC)",
    "CREATE INDEX skill_evidence_by_lesson ON skill_evidence (lesson_id)",
)

# P9: better measurements. How fluently each learner turn was spoken (from word timestamps),
# whether the transcript was on screen while they listened, and every scored practice sentence
_V9_MEASURES: tuple[str, ...] = (
    "ALTER TABLE turns ADD COLUMN speech_s REAL",
    "ALTER TABLE turns ADD COLUMN pauses INTEGER",
    "ALTER TABLE turns ADD COLUMN runs INTEGER",
    "ALTER TABLE turns ADD COLUMN saw_text INTEGER",
    """
    CREATE TABLE pron_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
        text TEXT NOT NULL,
        percent INTEGER NOT NULL,
        weak TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX pron_attempts_by_lesson ON pron_attempts (lesson_id, id)",
)

# P10: effort. A mission knows how big it is, what band it was pitched at and what it pays;
# the day's three missions have a date; XP has a lifetime total and the weekly quest a memory;
# a profile commits to a number of days a week
_V10_EFFORT: tuple[str, ...] = (
    "ALTER TABLE missions ADD COLUMN kind TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE missions ADD COLUMN band INTEGER",
    "ALTER TABLE missions ADD COLUMN xp INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE missions ADD COLUMN due_on TEXT",
    "ALTER TABLE missions ADD COLUMN slot INTEGER",
    "ALTER TABLE missions ADD COLUMN target_skill TEXT NOT NULL DEFAULT ''",
    "CREATE INDEX missions_by_day ON missions (profile_id, due_on)",
    "ALTER TABLE game_state ADD COLUMN total_xp INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE game_state ADD COLUMN week_awarded TEXT",
    "ALTER TABLE game_state ADD COLUMN week_settled TEXT",
    "ALTER TABLE profiles ADD COLUMN commit_days INTEGER NOT NULL DEFAULT 5",
    # weeks before this upgrade were played under the old rules: never charged under the new
    "UPDATE game_state SET week_settled = date('now', 'localtime', '-6 days', 'weekday 1',"
    " '-7 days')",
)

# P11: a ledger that can be checked. A commitment (reach a level in some months at some days a
# week) is the period a refund would be worked out over; every XP line says which mission it
# came from and what was measured, so a total can be rebuilt from the lines alone.
_V11_STAKE: tuple[str, ...] = (
    """
    CREATE TABLE commitments (
        id TEXT PRIMARY KEY,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        goal_cefr TEXT NOT NULL,
        months INTEGER NOT NULL,
        days_per_week INTEGER NOT NULL,
        start_band INTEGER NOT NULL DEFAULT 0,
        started_on TEXT NOT NULL,
        ends_on TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active'
            CHECK (status IN ('active', 'finished', 'cancelled')),
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX commitments_by_profile ON commitments (profile_id, status)",
    "ALTER TABLE xp_events ADD COLUMN mission_id TEXT",
    "ALTER TABLE xp_events ADD COLUMN evidence TEXT",
)

# P12: credit. A wallet per profile (1 credit = 1 000 đ), the course a learner pays into, and
# what the course's fund paid for. Commitments (V11) are replaced by courses.
_V12_CREDIT: tuple[str, ...] = (
    "DROP TABLE commitments",
    """
    CREATE TABLE wallets (
        profile_id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
        balance INTEGER NOT NULL CHECK (balance >= 0)
    )
    """,
    """
    CREATE TABLE wallet_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        amount INTEGER NOT NULL,
        balance_after INTEGER NOT NULL,
        course_id TEXT,
        lesson_id TEXT REFERENCES lessons(id) ON DELETE SET NULL,
        detail TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX wallet_events_by_profile ON wallet_events (profile_id, id DESC)",
    "CREATE UNIQUE INDEX wallet_ai_fee_once ON wallet_events (lesson_id, kind)"
    " WHERE lesson_id IS NOT NULL",
    """
    CREATE TABLE courses (
        id TEXT PRIMARY KEY,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        goal_cefr TEXT NOT NULL,
        months INTEGER NOT NULL,
        days_per_week INTEGER NOT NULL,
        start_band INTEGER NOT NULL,
        tuition INTEGER NOT NULL CHECK (tuition > 0),
        started_on TEXT NOT NULL,
        ends_on TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active'
            CHECK (status IN ('active', 'passed', 'failed', 'abandoned')),
        extended INTEGER NOT NULL DEFAULT 0,
        attempts INTEGER NOT NULL DEFAULT 0,
        best_score INTEGER,
        last_exam_on TEXT,
        statement TEXT,
        settled_at TEXT,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX courses_by_profile ON courses (profile_id, status)",
    "CREATE UNIQUE INDEX one_active_course ON courses (profile_id) WHERE status = 'active'",
    """
    CREATE TABLE course_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        amount INTEGER NOT NULL,
        lesson_id TEXT REFERENCES lessons(id) ON DELETE SET NULL,
        detail TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX course_events_by_course ON course_events (course_id, id)",
    "CREATE UNIQUE INDEX course_ai_fee_once ON course_events (lesson_id, kind)"
    " WHERE lesson_id IS NOT NULL",
    # what Claude really cost for each lesson (USD): to set the AI fee from facts
    "ALTER TABLE lessons ADD COLUMN ai_cost_usd REAL NOT NULL DEFAULT 0",
)

# P13: accounts. Each profile belongs to the account (Cloudflare login email) that made it;
# profiles made before this have none and belong to the owner of this Mac.
_V13_ACCOUNTS: tuple[str, ...] = (
    "ALTER TABLE profiles ADD COLUMN owner_email TEXT",
    "CREATE INDEX profiles_by_owner ON profiles (owner_email)",
)

# P14: what learners find hard and what the app gets wrong, for the admin page: notes from the
# grader and from low ratings, the learners' star ratings, and weekly digests.
_V14_FEEDBACK: tuple[str, ...] = (
    """
    CREATE TABLE feedback_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lesson_id TEXT REFERENCES lessons(id) ON DELETE CASCADE,
        profile_id TEXT REFERENCES profiles(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK (kind IN ('issue', 'problem', 'improve', 'enhance')),
        area TEXT NOT NULL DEFAULT '',
        text_vi TEXT NOT NULL,
        quote TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'new'
            CHECK (status IN ('new', 'doing', 'done', 'ignored')),
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX feedback_by_time ON feedback_items (created_at)",
    "CREATE UNIQUE INDEX feedback_once ON feedback_items (lesson_id, source, text_vi)",
    """
    CREATE TABLE lesson_ratings (
        lesson_id TEXT PRIMARY KEY REFERENCES lessons(id) ON DELETE CASCADE,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        stars INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
        comment TEXT NOT NULL DEFAULT '',
        reason_vi TEXT,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX ratings_by_time ON lesson_ratings (created_at)",
    """
    CREATE TABLE admin_digests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        since TEXT NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
)

# P15: an extension is chosen in days (up to a month): `courses.extended` holds how many.
# Extensions made before were three days.
_V15_EXTENSION_DAYS: tuple[str, ...] = ("UPDATE courses SET extended = 3 WHERE extended = 1",)

# P16: fees for an extension or a retake get their own line in the course's ledger when they
# are paid. Extensions made before this get theirs now.
_V16_FEE_LINES: tuple[str, ...] = (
    "INSERT INTO course_events (course_id, kind, amount, detail, created_at)"
    " SELECT id, 'extend_fee', CAST(ROUND(tuition * 0.1) AS INTEGER),"
    " 'Gia hạn ' || extended || ' ngày', created_at FROM courses"
    " WHERE extended > 0 AND id NOT IN"
    " (SELECT course_id FROM course_events WHERE kind = 'extend_fee')",
    "INSERT INTO course_events (course_id, kind, amount, detail, created_at)"
    " SELECT id, 'retake_fee', CAST(ROUND(tuition * 0.1) AS INTEGER), 'Thi lại', created_at"
    " FROM courses WHERE attempts >= 2 AND id NOT IN"
    " (SELECT course_id FROM course_events WHERE kind = 'retake_fee')",
)

# P17: XP fills the bar of the learner's band. `realm` is that band (0 = A1); NULL until the
# app places the XP earned before (at startup, from the profile's level).
_V17_REALMS: tuple[str, ...] = ("ALTER TABLE game_state ADD COLUMN realm INTEGER",)

# P18: every call to Claude, with its tokens and cost: what each learner costs, for the admin.
# `lessons.ai_cost_usd` still holds a lesson's total (and is all there is for older lessons).
_V18_AI_USAGE: tuple[str, ...] = (
    """
    CREATE TABLE ai_usage (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        profile_id TEXT REFERENCES profiles(id) ON DELETE SET NULL,
        lesson_id TEXT REFERENCES lessons(id) ON DELETE SET NULL,
        purpose TEXT NOT NULL CHECK (purpose IN ('lesson', 'grading', 'feedback', 'digest')),
        input_tokens INTEGER NOT NULL DEFAULT 0,
        output_tokens INTEGER NOT NULL DEFAULT 0,
        cache_read_tokens INTEGER NOT NULL DEFAULT 0,
        cache_write_tokens INTEGER NOT NULL DEFAULT 0,
        cost_usd REAL NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX ai_usage_by_time ON ai_usage (created_at)",
)

# A failed mission may be tried once more on its day: how often it was judged "not passed".
# Missions that failed before tries were counted have had their one try.
_V19_MISSION_TRIES: tuple[str, ...] = (
    "ALTER TABLE missions ADD COLUMN tries INTEGER NOT NULL DEFAULT 0",
    "UPDATE missions SET tries = 1 WHERE status = 'failed'",
)

# The notes and the code: which commit solved a note (named in its message, or suggested by
# Claude and confirmed on the admin page), and the commits already looked at. Notes done before
# this have no commit; they count as solved now, so a note like them from now on is a recurrence.
_V20_CODE_LINKS: tuple[str, ...] = (
    "ALTER TABLE feedback_items ADD COLUMN resolved_at TEXT",
    "ALTER TABLE feedback_items ADD COLUMN resolved_by TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE feedback_items ADD COLUMN resolved_note TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE feedback_items ADD COLUMN suggested_by TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE feedback_items ADD COLUMN suggested_why TEXT NOT NULL DEFAULT ''",
    "UPDATE feedback_items SET resolved_at = strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')"
    " WHERE status = 'done'",
    """
    CREATE TABLE code_commits (
        sha TEXT PRIMARY KEY,
        subject TEXT NOT NULL,
        committed_at TEXT NOT NULL,
        seen_at TEXT NOT NULL,
        asked INTEGER NOT NULL DEFAULT 0
    )
    """,
)

# Where a profile's starting level came from (2026-12-05): "" the placement test (or none yet),
# "self" told by the learner when the profile was made (no placement test; the skills settle by
# themselves over the first lessons), "admin" set by an admin to try a level (placed at once).
_V21_LEVEL_SOURCE: tuple[str, ...] = (
    "ALTER TABLE profiles ADD COLUMN level_source TEXT NOT NULL DEFAULT ''",
)

MIGRATIONS: tuple[tuple[str, ...], ...] = (
    _V1_PROFILES_AND_LESSONS,
    _V2_GRADING,
    _V3_ROADMAP,
    _V4_GAME,
    _V5_SETTINGS,
    _V6_ROUNDS,
    _V7_GOAL,
    _V8_COMPETENCY,
    _V9_MEASURES,
    _V10_EFFORT,
    _V11_STAKE,
    _V12_CREDIT,
    _V13_ACCOUNTS,
    _V14_FEEDBACK,
    _V15_EXTENSION_DAYS,
    _V16_FEE_LINES,
    _V17_REALMS,
    _V18_AI_USAGE,
    _V19_MISSION_TRIES,
    _V20_CODE_LINKS,
    _V21_LEVEL_SOURCE,
)
