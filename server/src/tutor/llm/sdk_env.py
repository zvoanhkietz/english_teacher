"""The environment each call to Claude runs with: what Claude Code adds or caches on its own.

Measured on the real model 2026-12-03 (a lesson's cache writes were half of its cost):
- a lesson writes its growing history to the cache every turn. Claude Code picks the 1-hour
  cache (twice the input price); turns are seconds apart, so the 5-minute one (1.25 times) does
  the same job.
- a grading is one question: what it writes to the cache is never read again. Without the
  cache the same tokens cost half as much.
- Claude Code puts a "<total_tokens>… tokens left" line into every turn; the teacher has no use
  for it and it stays in the history.
"""

from __future__ import annotations

_BASE = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"}
_LESSON = {"FORCE_PROMPT_CACHING_5M": "1", "CLAUDE_CODE_TOTAL_TOKENS_REMINDER": "off"}
_ONE_QUESTION = {"DISABLE_PROMPT_CACHING": "1", "CLAUDE_CODE_TOTAL_TOKENS_REMINDER": "off"}


def _with_token(env: dict[str, str], oauth_token: str | None) -> dict[str, str]:
    return {**env, "CLAUDE_CODE_OAUTH_TOKEN": oauth_token} if oauth_token else env


def lesson_env(oauth_token: str | None = None) -> dict[str, str]:
    """A teacher session: many turns close together, each reading the ones before it."""
    return _with_token({**_BASE, **_LESSON}, oauth_token)


def one_question_env(oauth_token: str | None = None) -> dict[str, str]:
    """One question, one answer (grading, the admin page's analyses): nothing to read back."""
    return _with_token({**_BASE, **_ONE_QUESTION}, oauth_token)
