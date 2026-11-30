"""Lesson journal: one JSON line per event, text only (no audio or images), stored locally.

Used to review lessons afterwards (what was heard, what the teacher said, latency, barge-ins)
and tune turn-taking, prompts and the character. One file per lesson.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol, TextIO

import structlog

log = structlog.get_logger(__name__)


class Journal(Protocol):
    def start_lesson(self) -> None: ...

    def write(self, event: str, **fields: Any) -> None: ...

    def close(self) -> None: ...


class NullJournal:
    def start_lesson(self) -> None:
        return None

    def write(self, event: str, **fields: Any) -> None:
        return None

    def close(self) -> None:
        return None


class FileJournal:
    def __init__(self, directory: Path) -> None:
        self._dir = directory
        self._file: TextIO | None = None
        self.path: Path | None = None

    def start_lesson(self) -> None:
        self.close()
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            self.path = self._dir / f"lesson-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
            self._file = self.path.open("a", encoding="utf-8")
        except OSError:
            log.exception("journal.open_failed", directory=str(self._dir))
            self._file = None

    def write(self, event: str, **fields: Any) -> None:
        if self._file is None:
            return
        record = {"t": round(time.time(), 3), "event": event, **fields}
        try:
            self._file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            self._file.flush()
        except OSError:
            log.exception("journal.write_failed")

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None
