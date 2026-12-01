"""One question to Claude, one JSON answer (no tools, no memory): the admin page's analyses."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from tutor.errors import EvaluationError


class AskJson(Protocol):
    async def ask(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class ClaudeJson:
    model: str
    cwd: Path
    oauth_token: str | None = None
    timeout_s: float = 90.0

    def _options(self, system: str, schema: dict[str, Any]) -> Any:
        from claude_agent_sdk import ClaudeAgentOptions

        env = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"}
        if self.oauth_token:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = self.oauth_token
        return ClaudeAgentOptions(
            system_prompt=system,
            model=self.model,
            thinking={"type": "disabled"},
            tools=[],
            setting_sources=[],
            strict_mcp_config=True,
            skills=[],
            permission_mode="dontAsk",
            cwd=str(self.cwd),
            env=env,
            output_format={"type": "json_schema", "schema": schema},
        )

    async def ask(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        try:
            return await asyncio.wait_for(self._ask(system, prompt, schema), self.timeout_s)
        except TimeoutError as exc:
            raise EvaluationError("Claude took too long") from exc

    async def _ask(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        from claude_agent_sdk import ResultMessage, query

        self.cwd.mkdir(parents=True, exist_ok=True)
        async for msg in query(prompt=prompt, options=self._options(system, schema)):
            if isinstance(msg, ResultMessage):
                if msg.is_error or not isinstance(msg.structured_output, dict):
                    raise EvaluationError(str(msg.result or msg.subtype)[:200])
                return dict(msg.structured_output)
        raise EvaluationError("no answer from Claude")
