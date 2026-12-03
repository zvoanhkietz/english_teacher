"""How long learners wait for Emma, step by step, from the lesson journals (`data/logs`).

    python3 scripts/latency_report.py [--dir DIR] [--lessons N]

For each step of a turn: how many were measured, the median (p50) and the slow tenth (p90),
in ms (kb for sizes). The steps, in the order a turn goes through them:

    wait          the learner's last word -> Emma's voice, as felt on their device (all of it)
    upload        their recording on its way up (device: sent -> the server said it arrived)
    stt           speech to text on the Mac (early: done ahead while their device still waited)
    commit_ms     recording arrived -> her turn begins (speech to text, "finished?" check)
    ttft_ms       her turn begins -> Claude's first words
    first_tts_ms  reading her first sentence aloud
    e2e_ms        recording arrived -> her first audio sent (all of the Mac's part)
    arrive        device: recording sent -> her first audio received (both roads + the Mac)
    audio_kb      her audio sent for a turn; first_kb: its first piece

Then `wait` and `arrive` by the road the device used: "direct" (WebRTC, not through Cloudflare)
or "socket". Read only: nothing in the journals is changed. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "data" / "logs"
DEFAULT_LESSONS = 50
SERVER_FIELDS = ("commit_ms", "ttft_ms", "first_tts_ms", "e2e_ms", "audio_kb", "first_kb")
ORDER = (
    "wait",
    "wait ahead=1",
    "wait ahead=0",
    "upload",
    "stt",
    "stt early",
    "stt usual",
    "commit_ms",
    "ttft_ms",
    "first_tts_ms",
    "e2e_ms",
    "arrive",
    "audio_kb",
    "first_kb",
)
_PAIR = re.compile(r"(\w+)=(\S+)")
# how often she began too early (to watch the turn-taking rules): her reply cancelled before a
# word was heard because they went on, and the learner speaking over her
COUNTED = ("teacher.reply", "teacher.cancel", "barge_in")

Samples = dict[str, list[float]]


def fields(detail: str) -> dict[str, str]:
    """ "ms=900 ahead=1" -> {"ms": "900", "ahead": "1"}"""
    return dict(_PAIR.findall(detail or ""))


def number(text: object) -> float | None:
    try:
        return float(str(text))
    except ValueError:
        return None


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def road_of(lines: list[dict[str, object]]) -> str:
    """The road a lesson mostly used, from its microphone reports ("direct" or "socket")."""
    roads: Counter[str] = Counter()
    for entry in lines:
        if entry.get("event") == "client" and entry.get("what") == "mic":
            link = fields(str(entry.get("detail", ""))).get("link", "")
            if link:
                roads["direct" if link.startswith("direct") else "socket"] += 1
    return roads.most_common(1)[0][0] if roads else "unknown"


def add(samples: Samples, name: str, value: float | None) -> None:
    if value is not None:
        samples.setdefault(name, []).append(value)


def read_lesson(path: Path, samples: Samples) -> None:
    lines: list[dict[str, object]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(raw)
        except ValueError:
            continue  # a line cut short by a crash
        if isinstance(entry, dict):
            lines.append(entry)
    road = road_of(lines)
    for entry in lines:
        kind = entry.get("event")
        if kind == "client":
            what = entry.get("what")
            got = fields(str(entry.get("detail", "")))
            ms = number(got.get("ms"))
            if what == "wait":
                add(samples, "wait", ms)
                add(samples, f"wait ahead={got.get('ahead', '0')}", ms)
                add(samples, f"wait {road}", ms)
            elif what == "upload":
                add(samples, "upload", ms)
            elif what == "arrive":
                add(samples, "arrive", ms)
                add(samples, f"arrive {got.get('via', road)}", ms)
        elif kind == "stt":
            ms = number(entry.get("ms"))
            add(samples, "stt", ms)
            add(samples, "stt early" if entry.get("early") else "stt usual", ms)
        elif kind == "teacher.reply":
            for name in SERVER_FIELDS:
                add(samples, name, number(entry.get(name)) if entry.get(name) is not None else None)
        if kind in COUNTED:
            add(samples, f"#{kind}", 1.0)


def collect(paths: list[Path]) -> Samples:
    samples: Samples = {}
    for path in paths:
        read_lesson(path, samples)
    return samples


def report(samples: Samples, lessons: int) -> str:
    out = [f"{lessons} buổi học", f"{'khâu':<16}{'n':>6}{'p50':>9}{'p90':>9}"]
    names = [n for n in ORDER if n in samples]
    names += sorted(n for n in samples if n not in ORDER and not n.startswith("#"))  # by road
    for name in names:
        values = samples[name]
        p50, p90 = percentile(values, 0.5), percentile(values, 0.9)
        out.append(f"{name:<16}{len(values):>6}{p50:>9.0f}{p90:>9.0f}")
    if len(out) == 2:
        out.append("(chưa có số đo nào)")
    replies = len(samples.get("#teacher.reply", []))
    if replies:
        cancelled = len(samples.get("#teacher.cancel", []))
        spoken_over = len(samples.get("#barge_in", []))
        out.append(
            f"mỗi 100 câu trả lời: huỷ vì học viên nói tiếp {100 * cancelled / replies:.1f}, "
            f"học viên nói chen lúc Emma nói {100 * spoken_over / replies:.1f}"
        )
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Thời gian chờ Emma, từng khâu, từ nhật ký.")
    parser.add_argument("--dir", default=str(DEFAULT_DIR), help="thư mục nhật ký buổi học")
    parser.add_argument("--lessons", type=int, default=DEFAULT_LESSONS, help="số buổi mới nhất")
    args = parser.parse_args(argv)
    folder = Path(args.dir)
    if not folder.is_dir():
        print(f"Không thấy thư mục nhật ký: {folder}", file=sys.stderr)
        return 1
    paths = sorted(folder.glob("lesson-*.jsonl"))[-max(1, args.lessons) :]
    print(report(collect(paths), len(paths)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
