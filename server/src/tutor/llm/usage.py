"""What one call to Claude used: tokens and the cost Claude reports (USD, at API prices; on a
subscription it is an estimate of the worth, not money spent)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# where a call to Claude was made, for the admin page
LESSON, GRADING, FEEDBACK, DIGEST = "lesson", "grading", "feedback", "digest"
PURPOSES = (LESSON, GRADING, FEEDBACK, DIGEST)


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0  # the prompt read back from Claude's cache (cheap)
    cache_write_tokens: int = 0  # the prompt written into the cache
    cost_usd: float = 0.0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cache_read_tokens + other.cache_read_tokens,
            self.cache_write_tokens + other.cache_write_tokens,
            self.cost_usd + other.cost_usd,
        )

    @property
    def empty(self) -> bool:
        return self == Usage()


def _count(raw: Mapping[str, Any], key: str) -> int:
    value = raw.get(key)
    return value if isinstance(value, int) and value > 0 else 0


def usage_from(raw: Mapping[str, Any] | None, cost_usd: float) -> Usage:
    """From a ResultMessage's `usage` (the tokens of that one turn) and the turn's cost."""
    data = raw or {}
    return Usage(
        _count(data, "input_tokens"),
        _count(data, "output_tokens"),
        _count(data, "cache_read_input_tokens"),
        _count(data, "cache_creation_input_tokens"),
        max(0.0, float(cost_usd)),
    )
