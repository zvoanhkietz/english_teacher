"""Transcribing a recording ahead of time, while the learner's device still waits to be sure they
have finished.

The device ends a recording after ~0.9 s of silence, and only then sends it to be transcribed
(~0.6 s). So when the learner has been quiet for ~0.3 s it sends what it has so far, marked as
a preview, and that is transcribed meanwhile. When the recording ends, the device says whether
it only added silence to the preview (`early_id`); only then is the preview's transcript used,
and only if what the transcription depends on (her last words, the expected answer, the game)
has not changed since. Anything else is transcribed as before: the result never depends on the
shortcut, only the wait does.

Previews cost the Mac work that is thrown away when the learner goes on speaking. So at most a
few run at once across every lesson on this Mac, a preview never starts while the same lesson
is already transcribing a real recording, and a newer preview replaces an older one.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Protocol

from tutor.audio.pcm import Audio
from tutor.audio.stt import SttResult

# previews transcribing at once on this Mac (every lesson together): a real recording of
# another learner never waits behind more than this
EARLY_MAX_RUNNING = 1


class Transcriber(Protocol):
    async def transcribe(
        self,
        audio: Audio,
        context: str = "",
        expected: tuple[str, ...] = (),
        short_answers: bool = False,
    ) -> SttResult: ...


@dataclass(frozen=True, slots=True)
class SttArgs:
    """Everything a transcript depends on besides the audio."""

    context: str
    expected: tuple[str, ...]
    short_answers: bool


class EarlySlots:
    """How many previews are being transcribed right now, across every lesson."""

    def __init__(self, limit: int = EARLY_MAX_RUNNING) -> None:
        self.limit = limit
        self.running = 0

    def take(self) -> bool:
        if self.running >= self.limit:
            return False
        self.running += 1
        return True

    def give_back(self) -> None:
        self.running = max(0, self.running - 1)


SLOTS = EarlySlots()


@dataclass(slots=True)
class _Job:
    preview_id: str
    args: SttArgs
    task: asyncio.Task[SttResult]


class EarlyStt:
    """One lesson's preview: at most one at a time."""

    def __init__(self, stt: Transcriber, slots: EarlySlots = SLOTS) -> None:
        self._stt = stt
        self._slots = slots
        self._job: _Job | None = None

    def start(self, preview_id: str, audio: Audio, args: SttArgs, busy: bool) -> str:
        """Transcribe a preview now. Returns what happened, for the journal: "started", "busy"
        (this lesson is transcribing a real recording) or "full" (the Mac is busy enough)."""
        self.drop()
        if busy:
            return "busy"
        if not self._slots.take():
            return "full"

        task = asyncio.create_task(
            self._stt.transcribe(audio, args.context, args.expected, args.short_answers),
            name="stt-early",
        )
        # given back however it ends: done, failed, or cancelled even before it began
        task.add_done_callback(lambda _: self._slots.give_back())
        self._job = _Job(preview_id, args, task)
        return "started"

    async def take(self, early_id: str | None, args: SttArgs) -> SttResult | None:
        """The preview's transcript for a recording that only added silence to it, or None
        (no such preview, something changed, or it failed): then transcribe as usual."""
        job, self._job = self._job, None
        if job is None:
            return None
        if early_id is None or job.preview_id != early_id or job.args != args:
            job.task.cancel()
            return None
        try:
            # shielded: stopping this lesson stops the wait (re-raised), not just the preview
            return await asyncio.shield(job.task)
        except asyncio.CancelledError:
            if job.task.cancelled():
                return None  # the preview itself was stopped: transcribe as usual
            job.task.cancel()
            raise
        except Exception:  # a failed preview is simply transcribed again
            return None

    def drop(self) -> None:
        """Forget the preview (the learner went on, the lesson ended)."""
        job, self._job = self._job, None
        if job is not None:
            job.task.cancel()
