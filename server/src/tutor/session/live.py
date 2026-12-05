"""Who is in a lesson with Emma right now: one live lesson per account, and a few at most on
this Mac (the speech models and Claude cost run for each). Other screens are never limited."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class InLesson(Protocol):
    @property
    def in_lesson(self) -> bool: ...


LESSON_BUSY_VI = (
    "Tài khoản này đang học với Emma ở một thiết bị khác. Kết thúc buổi học ở đó rồi thử lại. "
    "Các trang khác vẫn dùng bình thường."
)
SERVER_BUSY_VI = "Emma đang bận dạy học viên khác. Bạn thử lại sau ít phút nhé."
# the speech service (her ears and her voice) is restarting, e.g. just deployed: main.py LessonGate
SPEECH_STARTING_VI = "Emma đang khởi động lại, bạn thử lại sau khoảng nửa phút nhé."


@dataclass
class LiveLessons:
    limit: int
    _rooms: dict[int, tuple[str, InLesson]] = field(default_factory=dict)

    def join(self, account: str, conn: InLesson) -> None:
        self._rooms[id(conn)] = (account, conn)

    def leave(self, conn: InLesson) -> None:
        self._rooms.pop(id(conn), None)

    def lessons_now(self) -> int:
        """How many lessons are going on (or opening) on this Mac right now."""
        return sum(1 for _, conn in self._rooms.values() if conn.in_lesson)

    def learning_now(self) -> dict[str, str]:
        """Profile id -> since when (ISO) of every lesson going on now (the admin's "live")."""
        out: dict[str, str] = {}
        for _, conn in self._rooms.values():
            live = getattr(conn, "live_profile", None)  # a test connection may not say
            if conn.in_lesson and live is not None:
                profile, since = live
                out[profile] = min(since, out.get(profile, since))
        return out

    def refusal(self, account: str, conn: InLesson) -> str | None:
        """Why `conn` may not start a lesson now ("lesson_busy" | "server_busy"), or None."""
        others = [(a, c) for a, c in self._rooms.values() if c is not conn and c.in_lesson]
        if any(a == account for a, _ in others):
            return "lesson_busy"
        if len(others) >= self.limit:
            return "server_busy"
        return None
