"""Read one English word or sentence aloud with Emma's English voice (the notebook's speaker
button). Short text only; the audio comes back as a WAV file."""

from __future__ import annotations

import io
import wave
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from tutor.api.deps import require_local
from tutor.errors import NotFoundError
from tutor.tts.sentence_chunker import Segment

MAX_SPEAK_CHARS = 200
# letters, digits, spaces and ordinary punctuation: nothing a tag or a script could hide in
SPEAKABLE = r"^[A-Za-z0-9 ,.'’!?;:()\-]*[A-Za-z][A-Za-z0-9 ,.'’!?;:()\-]*$"

router = APIRouter(prefix="/api", dependencies=[Depends(require_local)])


def wav_bytes(pcm16: bytes, rate: int) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm16)
    return out.getvalue()


@router.get("/speak", response_class=Response)
async def speak(
    request: Request,
    text: Annotated[str, Query(min_length=1, max_length=MAX_SPEAK_CHARS, pattern=SPEAKABLE)],
) -> Response:
    engines = getattr(request.app.state, "engines", None)
    if engines is None:
        raise NotFoundError("voice")  # still loading
    tts = engines.tts
    pcm = b"".join(
        [chunk.pcm16 async for chunk in tts.synthesize(Segment("en", text.strip()), "slow")]
    )
    headers = {"Cache-Control": "private, max-age=86400"}
    return Response(wav_bytes(pcm, tts.sample_rate), media_type="audio/wav", headers=headers)
