"""What the learner sees: one line per Live2D character, so the teacher knows how she looks."""

from __future__ import annotations

AVATAR_LOOKS: dict[str, str] = {
    "mao": "a cheerful anime girl dressed as a young witch: big purple witch hat, magic robe, wand",
    "haru": "a friendly anime girl with long brown hair in a school blazer",
    "hiyori": "a gentle anime girl with long light-brown hair in a casual school outfit",
}


def avatar_look(key: str | None) -> str | None:
    return AVATAR_LOOKS.get(key or "")
