"""The teacher's brain: one long-lived Claude Code session per lesson (Claude Agent SDK).

ClaudeSDKClient must be driven from a single asyncio task, so a worker task owns it and
receives turns through a queue. Interrupts are requested via a flag that the worker checks
on every streamed message (the client already stopped audio; stale deltas are dropped).
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog
from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage, StreamEvent

from tutor.errors import LlmAuthError, LlmError, TutorError
from tutor.llm.base import LlmDelta, LlmDone, LlmEvent, UserTurn
from tutor.llm.usage import usage_from

log = structlog.get_logger(__name__)
AUTH_MARKERS = (
    "401",
    "authentication",
    "oauth",
    "invalid api key",
    "please run /login",
    "not logged in",
    "invalid bearer",
)


@dataclass(frozen=True, slots=True)
class ClaudeConfig:
    system_prompt: str
    model: str
    effort: str | None
    cwd: Path
    oauth_token: str | None = None
    disable_thinking: bool = False


def build_options(cfg: ClaudeConfig) -> ClaudeAgentOptions:
    env = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"}
    if cfg.oauth_token:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = cfg.oauth_token
    return ClaudeAgentOptions(
        system_prompt=cfg.system_prompt,
        model=cfg.model,
        effort=cfg.effort,  # type: ignore[arg-type]
        thinking={"type": "disabled"} if cfg.disable_thinking else None,
        tools=[],
        setting_sources=[],
        strict_mcp_config=True,
        skills=[],
        permission_mode="dontAsk",
        include_partial_messages=True,
        cwd=str(cfg.cwd),
        max_buffer_size=8 * 1024 * 1024,
        env=env,
    )


def to_sdk_message(turn: UserTurn) -> dict[str, Any]:
    content: list[dict[str, Any]] = [{"type": "text", "text": turn.text}]
    if turn.jpeg:
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": base64.b64encode(turn.jpeg).decode("ascii"),
                },
            }
        )
    return {
        "type": "user",
        "parent_tool_use_id": None,
        "message": {"role": "user", "content": content},
    }


def classify_failure(text: str) -> TutorError:
    lowered = text.lower()
    if any(marker in lowered for marker in AUTH_MARKERS):
        return LlmAuthError(text[:200])
    return LlmError(text[:200])


def text_delta(msg: Any) -> str | None:
    if not isinstance(msg, StreamEvent):
        return None
    ev = msg.event
    if ev.get("type") == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
        return str(ev["delta"]["text"])
    return None


@dataclass
class _Job:
    turn: UserTurn
    out: asyncio.Queue[LlmEvent | TutorError] = field(default_factory=asyncio.Queue)
    interrupted: asyncio.Event = field(default_factory=asyncio.Event)


class ClaudeLlmSession:
    def __init__(self, cfg: ClaudeConfig) -> None:
        self._cfg = cfg
        self._jobs: asyncio.Queue[_Job | None] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()
        self._start_error: TutorError | None = None
        # keyed by id(turn): an interrupt must hit the turn it was meant for, never a newer one
        self._live: dict[int, _Job] = {}
        self._spent = 0.0  # what this session has cost so far (USD)

    async def start(self) -> None:
        self._cfg.cwd.mkdir(parents=True, exist_ok=True)
        self._worker = asyncio.create_task(self._run(), name="claude-session")
        await self._ready.wait()
        if self._start_error:
            raise self._start_error

    async def send(self, turn: UserTurn) -> AsyncIterator[LlmEvent]:
        if self._worker is None or self._worker.done():
            raise LlmError("session not running")
        job = _Job(turn)
        self._live[id(turn)] = job
        await self._jobs.put(job)
        try:
            while True:
                item = await job.out.get()
                if isinstance(item, TutorError):
                    raise item
                yield item
                if isinstance(item, LlmDone):
                    return
        finally:
            self._live.pop(id(turn), None)

    async def interrupt(self, turn: UserTurn) -> None:
        job = self._live.get(id(turn))
        if job is not None:
            job.interrupted.set()

    async def close(self) -> None:
        if self._worker is None:
            return
        await self._jobs.put(None)
        with contextlib.suppress(asyncio.TimeoutError, asyncio.CancelledError):
            await asyncio.wait_for(self._worker, timeout=5)
        if not self._worker.done():
            self._worker.cancel()
        self._worker = None

    async def _run(self) -> None:
        try:
            async with ClaudeSDKClient(build_options(self._cfg)) as client:
                self._spent = 0.0  # the session's running total, as Claude reports it
                self._ready.set()
                while (job := await self._jobs.get()) is not None:
                    await self._handle(client, job)
        except TutorError as exc:
            self._fail(exc)
        except Exception as exc:
            log.exception("llm.session_crashed")
            self._fail(classify_failure(str(exc)))

    def _fail(self, exc: TutorError) -> None:
        if not self._ready.is_set():
            self._start_error = exc
            self._ready.set()
        while not self._jobs.empty():
            job = self._jobs.get_nowait()
            if job is not None:
                job.out.put_nowait(exc)

    async def _handle(self, client: ClaudeSDKClient, job: _Job) -> None:
        if job.interrupted.is_set():  # cancelled while still queued: never send it
            job.out.put_nowait(LlmDone(interrupted=True, ttft_ms=None))
            return
        t0 = time.perf_counter()
        ttft: int | None = None
        interrupted = False
        cost = 0.0
        raw_usage: dict[str, Any] | None = None

        async def one() -> AsyncIterator[dict[str, Any]]:
            yield to_sdk_message(job.turn)

        try:
            await client.query(one())
            async for msg in client.receive_response():
                if job.interrupted.is_set() and not interrupted:
                    interrupted = True
                    await client.interrupt()
                delta = text_delta(msg)
                if delta and not interrupted:
                    if ttft is None:
                        ttft = round((time.perf_counter() - t0) * 1000)
                    job.out.put_nowait(LlmDelta(delta))
                if isinstance(msg, ResultMessage) and msg.total_cost_usd is not None:
                    # the total is for the whole session so far: this turn is the difference
                    total = float(msg.total_cost_usd)
                    cost = max(0.0, total - self._spent)
                    self._spent = max(self._spent, total)
                if isinstance(msg, ResultMessage):
                    raw_usage = msg.usage  # the tokens of this turn alone
                if isinstance(msg, ResultMessage) and msg.is_error and not interrupted:
                    job.out.put_nowait(classify_failure(str(msg.result or msg.subtype)))
                    return
        except Exception as exc:
            log.exception("llm.turn_failed")
            job.out.put_nowait(classify_failure(str(exc)))
            return
        log.info("llm.turn_done", ttft_ms=ttft, interrupted=interrupted, cost_usd=round(cost, 5))
        usage = usage_from(raw_usage, cost)
        job.out.put_nowait(
            LlmDone(interrupted=interrupted, ttft_ms=ttft, cost_usd=cost, usage=usage)
        )
