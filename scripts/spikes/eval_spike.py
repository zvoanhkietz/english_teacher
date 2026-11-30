"""Spike 2.0: does structured output work for the evaluator? Run on the Team login only:
env -u CLAUDE_CODE_OAUTH_TOKEN uv run --no-env-file python ../scripts/spikes/eval_spike.py
"""

import asyncio
import json
import sqlite3
import sys
import time
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = {
    "type": "object",
    "properties": {
        "fluency": {"type": "integer", "minimum": 1, "maximum": 5},
        "accuracy": {"type": "integer", "minimum": 1, "maximum": 5},
        "comprehension": {"type": "integer", "minimum": 1, "maximum": 5},
        "cefr": {"type": "string", "enum": ["A1", "A2", "B1", "B2", "C1"]},
        "summary_vi": {"type": "string"},
    },
    "required": ["fluency", "accuracy", "comprehension", "cefr", "summary_vi"],
    "additionalProperties": False,
}


def transcript() -> str:
    db = sqlite3.connect(f"file:{ROOT / 'data/tutor.db'}?mode=ro", uri=True)
    rows = db.execute("SELECT who, text FROM turns ORDER BY lesson_id, seq LIMIT 30").fetchall()
    return "\n".join(f"{'L' if w == 'learner' else 'T'}: {t}" for w, t in rows)


async def main(thinking: bool) -> None:
    opts = ClaudeAgentOptions(
        system_prompt="You grade a spoken English lesson. Reply only with the JSON asked for.",
        model="claude-sonnet-5",
        thinking=None if thinking else {"type": "disabled"},
        tools=[],
        setting_sources=[],
        strict_mcp_config=True,
        skills=[],
        permission_mode="dontAsk",
        cwd=str(ROOT / "data" / "claude_cwd"),
        env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"},
        output_format={"type": "json_schema", "schema": SCHEMA},
    )
    t0 = time.perf_counter()
    async for msg in query(prompt="Grade this lesson:\n" + transcript(), options=opts):
        if isinstance(msg, ResultMessage):
            print(json.dumps({
                "seconds": round(time.perf_counter() - t0, 1),
                "is_error": msg.is_error,
                "subtype": msg.subtype,
                "turns": msg.num_turns,
                "structured": msg.structured_output,
                "result_head": (msg.result or "")[:200],
                "usage": {k: v for k, v in (msg.usage or {}).items() if "tokens" in k},
            }, ensure_ascii=False, indent=1))


asyncio.run(main("--thinking" in sys.argv))
