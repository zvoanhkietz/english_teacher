"""LLM session contract (the real one is Claude; tests use a scripted fake)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Protocol

from tutor.llm.usage import Usage


@dataclass(frozen=True, slots=True)
class UserTurn:
    """One message to the teacher: app context, learner text or an event, optional image."""

    text: str
    jpeg: bytes | None = None


@dataclass(frozen=True, slots=True)
class LlmDelta:
    text: str


@dataclass(frozen=True, slots=True)
class LlmDone:
    interrupted: bool
    ttft_ms: int | None
    cost_usd: float = 0.0  # what this turn cost, as Claude reports it
    usage: Usage = field(default_factory=Usage)  # its tokens (and the same cost)


LlmEvent = LlmDelta | LlmDone


class LlmSession(Protocol):
    async def start(self) -> None: ...

    def send(self, turn: UserTurn) -> AsyncIterator[LlmEvent]: ...

    async def interrupt(self, turn: UserTurn) -> None:
        """Stop the reply to `turn` only (no-op if it already finished)."""
        ...

    async def close(self) -> None: ...
