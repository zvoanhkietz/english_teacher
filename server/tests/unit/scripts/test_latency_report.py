"""scripts/latency_report.py: each step of the wait, from lesson journals."""

import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "latency_report.py"
spec = importlib.util.spec_from_file_location("latency_report", SCRIPT)
lr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lr)


def lesson(folder: Path, name: str, entries: list[dict]) -> None:
    lines = [json.dumps(e) for e in entries] + ['{"cut short']
    (folder / f"lesson-{name}.jsonl").write_text("\n".join(lines), encoding="utf-8")


def client(what, detail):
    return {"event": "client", "what": what, "detail": detail}


def test_every_step_is_measured_and_split_by_road(tmp_path, capsys):
    lesson(
        tmp_path,
        "20261203-100000",
        [
            client("mic", "frames=30 late=1 link=direct:host/v6"),
            client("wait", "ms=2000 ahead=1"),
            client("wait", "ms=3000 ahead=0"),
            client("upload", "ms=150 held=40 kb=12.0 codec=opus"),
            client("arrive", "ms=2500 kb=60.1 via=direct"),
            {"event": "stt", "ms": 10, "early": True},
            {"event": "stt", "ms": 640},
            {"event": "teacher.reply", "ttft_ms": 900, "e2e_ms": 2400, "audio_kb": 120.5},
        ],
    )
    lesson(
        tmp_path,
        "20261203-110000",
        [client("mic", "link=socket"), client("wait", "ms=5000 ahead=0")],
    )
    samples = lr.collect(sorted(tmp_path.glob("lesson-*.jsonl")))
    assert samples["wait"] == [2000, 3000, 5000]
    assert samples["wait ahead=1"] == [2000] and samples["wait ahead=0"] == [3000, 5000]
    assert samples["wait direct"] == [2000, 3000] and samples["wait socket"] == [5000]
    assert samples["arrive direct"] == [2500]
    assert samples["stt early"] == [10] and samples["stt usual"] == [640]
    assert samples["audio_kb"] == [120.5] and "first_kb" not in samples
    assert lr.main(["--dir", str(tmp_path), "--lessons", "5"]) == 0
    out = capsys.readouterr().out
    assert "2 buổi học" in out and "wait ahead=1" in out


def test_percentiles_and_an_empty_or_missing_folder(tmp_path, capsys):
    assert lr.percentile([5, 1, 3, 2, 4], 0.5) == 3
    assert lr.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.9) == 10
    assert lr.fields("ms=900 ahead=1") == {"ms": "900", "ahead": "1"}
    assert "chưa có số đo" in lr.report({}, 0)
    assert lr.main(["--dir", str(tmp_path / "nowhere")]) == 1


def test_how_often_she_began_too_early_per_hundred_replies(tmp_path):
    entries = [{"event": "teacher.reply"}] * 20 + [
        {"event": "teacher.cancel"},
        {"event": "barge_in"},
    ]
    lesson(tmp_path, "20261203-120000", entries)
    out = lr.report(lr.collect(sorted(tmp_path.glob("lesson-*.jsonl"))), 1)
    assert "huỷ vì học viên nói tiếp 5.0" in out and "nói chen lúc Emma nói 5.0" in out
    assert "#teacher" not in out
