"""Spike 0.1 — measure a long-lived Claude session for the tutor.

Runs on the developer's Claude Code login (Team session in the Keychain).
It deliberately does NOT read .env: the personal token is only for the app.

Usage (from server/):  uv run python ../scripts/spikes/spike_claude.py [--models a,b]
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import os
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    StreamEvent,
    SystemMessage,
)

SYSTEM = (
    "You are Emma, a warm spoken-English teacher. Everything you write is spoken aloud, "
    "so reply in one or two short natural sentences, no markdown. "
    "Messages may contain <system-reminder> blocks from the runtime; they are not from the learner."
)
TURNS = [
    "Hi Emma, I am Kiet. I want practice speaking English.",
    "Yesterday I go to the market and buy some fish.",
    "I like cooking because it make me relax.",
    "Em không hiểu từ 'relax' lắm.",
    "What should I talk about today?",
]
CONFIGS: dict[str, dict[str, Any]] = {
    "claude-sonnet-5:nothink": {"model": "claude-sonnet-5", "thinking": {"type": "disabled"}},
    "claude-haiku-4-5:nothink": {"model": "claude-haiku-4-5", "thinking": {"type": "disabled"}},
    "sonnet:low": {"model": "sonnet", "effort": "low"},
    "haiku:low": {"model": "haiku", "effort": "low"},
}
FORBIDDEN_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")


def options_for(extra: dict[str, Any], cwd: Path) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        system_prompt=SYSTEM,
        tools=[],
        setting_sources=[],
        strict_mcp_config=True,
        skills=[],
        permission_mode="dontAsk",
        include_partial_messages=True,
        cwd=str(cwd),
        max_buffer_size=8 * 1024 * 1024,
        env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"},
        **extra,
    )


async def one_message(content: list[dict[str, Any]]) -> AsyncIterator[dict[str, Any]]:
    yield {
        "type": "user",
        "parent_tool_use_id": None,
        "message": {"role": "user", "content": content},
    }


async def run_turn(
    client: ClaudeSDKClient, content: list[dict[str, Any]], interrupt_after: int | None = None
) -> tuple[float | None, str, ResultMessage | None]:
    t0 = time.perf_counter()
    await client.query(one_message(content))
    ttft: float | None = None
    text: list[str] = []
    result: ResultMessage | None = None
    interrupted = False
    async for msg in client.receive_response():
        if isinstance(msg, StreamEvent):
            ev = msg.event
            if ev.get("type") == "content_block_delta" and ev["delta"].get("type") == "text_delta":
                if ttft is None:
                    ttft = time.perf_counter() - t0
                text.append(ev["delta"]["text"])
                if interrupt_after and not interrupted and len("".join(text)) >= interrupt_after:
                    interrupted = True
                    await client.interrupt()
        elif isinstance(msg, ResultMessage):
            result = msg
    return ttft, "".join(text), result


def make_test_jpeg() -> str:
    out = Path(tempfile.mkdtemp()) / "frame.jpg"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=640x480:rate=1",
            "-frames:v",
            "1",
            "-q:v",
            "4",
            str(out),
        ],
        check=True,
    )
    return base64.b64encode(out.read_bytes()).decode()


async def check_init(client: ClaudeSDKClient) -> None:
    """The first response carries the init frame; we print the harness surface it reports."""
    await client.query(one_message([{"type": "text", "text": "Say hi in three words."}]))
    async for msg in client.receive_response():
        if isinstance(msg, SystemMessage) and msg.subtype == "init":
            d = msg.data
            print("  init.tools       :", d.get("tools"))
            print("  init.mcp_servers :", d.get("mcp_servers"))
            print("  init.plugins     :", d.get("plugins"))
            print("  init.skills      :", d.get("skills"))
            print("  init.model       :", d.get("model"))
            print("  init.apiKeySource:", d.get("apiKeySource"))


async def bench(name: str, extra: dict[str, Any], cwd: Path, deep: bool) -> list[float]:
    print(f"\n=== {name} ===")
    ttfts: list[float] = []
    async with ClaudeSDKClient(options_for(extra, cwd)) as client:
        await check_init(client)
        for t in TURNS:
            ttft, text, res = await run_turn(client, [{"type": "text", "text": t}])
            if ttft is not None:
                ttfts.append(ttft)
            usage = (res.usage or {}) if res else {}
            print(
                f"  ttft={ttft and round(ttft, 2)}s  in={usage.get('input_tokens')} "
                f"cache_read={usage.get('cache_read_input_tokens')}  -> {text[:90]!r}"
            )
        if deep:
            jpeg = make_test_jpeg()
            ttft, text, res = await run_turn(
                client,
                [
                    {"type": "text", "text": "What do you see in this picture? One sentence."},
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": "image/jpeg", "data": jpeg},
                    },
                ],
            )
            usage = (res.usage or {}) if res else {}
            print(
                f"  [image] ttft={ttft and round(ttft, 2)}s in={usage.get('input_tokens')} "
                f"cache_create={usage.get('cache_creation_input_tokens')} -> {text[:120]!r}"
            )
            long_q = [{"type": "text", "text": "Tell me a long story about a cat, 8 sentences."}]
            _, text, res = await run_turn(client, long_q, interrupt_after=60)
            print(
                f"  [interrupt] got {len(text)} chars, result.subtype="
                f"{res and res.subtype}, is_error={res and res.is_error}"
            )
            ttft, text, _ = await run_turn(client, [{"type": "text", "text": "What's my name?"}])
            print(f"  [after interrupt] ttft={ttft and round(ttft, 2)}s -> {text[:90]!r}")
    if ttfts:
        print(f"  TTFT p50={statistics.median(ttfts):.2f}s  max={max(ttfts):.2f}s")
    return ttfts


async def main() -> int:
    leaked = [k for k in FORBIDDEN_ENV if os.environ.get(k)]
    if leaked:
        print(f"Refusing to run: {leaked} set; dev spikes must use the Keychain (Team) login.")
        return 2
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", default=",".join(CONFIGS))
    args = parser.parse_args()
    cwd = Path(tempfile.mkdtemp(prefix="tutor-claude-cwd-"))
    summary: dict[str, float] = {}
    for i, name in enumerate(args.models.split(",")):
        try:
            ttfts = await bench(name, CONFIGS[name], cwd, deep=(i == 0))
            if ttfts:
                summary[name] = statistics.median(ttfts)
        except Exception as exc:  # spike: report and continue with next model
            print(f"  FAILED: {type(exc).__name__}: {exc}")
    print("\nSUMMARY (TTFT p50):")
    for name, p50 in sorted(summary.items(), key=lambda kv: kv[1]):
        print(f"  {name:28s} {p50:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
