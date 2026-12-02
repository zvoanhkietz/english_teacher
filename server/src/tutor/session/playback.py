"""How far the learner's device is with playing her words.

The device says "idle" whenever its queue of her audio runs empty. That also happens between two
sentences, when the next one is still on its way: believed then, the lesson moved on to
"listening" (and to a nudge for silence) while she was still talking (journal 2026-12-02: a nudge
10 s into a 20 s greeting). The device also reports each segment it finished, so an "idle" is
early when those reports are behind the last segment sent.

A device whose reports stay behind for good (journal 2026-12-02 21:20: the goodbye had played,
its "idle" was taken as early, and the lesson stayed open until "stop" was pressed again) is
not waited for for ever: the server knows how long the audio it sent lasts, so once that time
has passed the turn counts as heard (`heard_by`).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

NOTHING = -1


@dataclass(frozen=True)
class Playback:
    turn_id: int = 0
    sent: int = NOTHING  # last segment sent to the end
    played: int = NOTHING  # last segment the device finished
    audio_s: float = 0.0  # seconds of her audio sent in this turn
    started_at: float | None = None  # when the first of it was sent


def segment_sent(playback: Playback, turn_id: int, segment_id: int) -> Playback:
    current = _for_turn(playback, turn_id)
    return replace(current, sent=max(current.sent, segment_id))


def audio_sent(playback: Playback, turn_id: int, seconds: float, now: float) -> Playback:
    current = _for_turn(playback, turn_id)
    started = current.started_at if current.started_at is not None else now
    return replace(current, audio_s=current.audio_s + seconds, started_at=started)


def heard_by(playback: Playback) -> float | None:
    """The earliest moment the device can have played everything sent in this turn."""
    if playback.started_at is None:
        return None
    return playback.started_at + playback.audio_s


def segment_played(playback: Playback, turn_id: int, segment_id: int) -> Playback:
    if turn_id < playback.turn_id:
        return playback  # a late report about an older turn
    current = _for_turn(playback, turn_id)
    return replace(current, played=max(current.played, segment_id))


def idle_is_early(playback: Playback, turn_id: int) -> bool:
    """The device finished some of this turn's segments, but not yet the last one sent."""
    return turn_id == playback.turn_id and NOTHING < playback.played < playback.sent


def _for_turn(playback: Playback, turn_id: int) -> Playback:
    return playback if turn_id == playback.turn_id else Playback(turn_id=turn_id)
