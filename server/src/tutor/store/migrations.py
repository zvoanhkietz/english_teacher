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

MIGRATIONS: tuple[tuple[str, ...], ...] = (
    _V1_PROFILES_AND_LESSONS,
    _V2_GRADING,
    _V3_ROADMAP,
    _V4_GAME,
    _V5_SETTINGS,
    _V6_ROUNDS,
    _V7_GOAL,
)
