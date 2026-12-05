"""The speech service (tutor/speech/server.py) and the app's side of it (tutor/remote_speech.py),
talking over a real local socket: fake models, the real contract."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import numpy as np
import pytest
import uvicorn

from tutor.audio.pcm import Audio, pcm16_bytes
from tutor.errors import SttError, TtsError
from tutor.fakes import FakePronScorer, FakeStt, FakeTts, FakeTurnDetector
from tutor.remote_speech import RemotePron, RemoteStt, RemoteTts, RemoteTurn, SpeechClient
from tutor.speech import wire
from tutor.speech.local import SpeechEngines
from tutor.speech.server import create_speech_app
from tutor.speech.settings import SpeechSettings
from tutor.tts.base import TtsChunk, WordTiming

SPEECH = np.linspace(-0.5, 0.5, 16000, dtype=np.float32)


@dataclass
class SlowVoice:
    """Says a sentence in many small pieces, and notes when it was told to stop."""

    sample_rate: int = wire.TTS_SAMPLE_RATE
    pieces: int = 50
    made: int = 0
    stopped: asyncio.Event = field(default_factory=asyncio.Event)
    fail_after: int | None = None

    async def synthesize(self, text: str, pace: str) -> AsyncIterator[TtsChunk]:
        try:
            for i in range(self.pieces):
                if self.fail_after is not None and i >= self.fail_after:
                    raise TtsError("the voice broke")
                await asyncio.sleep(0.01)
                self.made += 1
                yield TtsChunk(
                    pcm16_bytes(np.zeros(240, dtype=np.float32)), (WordTiming(text, i, 10),)
                )
        finally:
            self.stopped.set()


@dataclass
class Fakes:
    stt: FakeStt = field(default_factory=FakeStt)
    turn: FakeTurnDetector = field(default_factory=FakeTurnDetector)
    en: FakeTts = field(default_factory=lambda: FakeTts(sample_rate=wire.TTS_SAMPLE_RATE))
    vi: SlowVoice = field(default_factory=SlowVoice)
    pron: FakePronScorer | None = field(default_factory=FakePronScorer)


@contextlib.asynccontextmanager
async def serving(fakes: Fakes) -> AsyncIterator[SpeechClient]:
    """The speech service on a free local port, and a client of it."""
    settings = SpeechSettings(_env_file=None, gpu_log_every_s=0)  # type: ignore[call-arg]
    engines = SpeechEngines(fakes.stt, fakes.turn, fakes.en, fakes.vi, fakes.pron)
    app = create_speech_app(settings, lambda _s: engines)
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="on")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    client = SpeechClient(f"http://127.0.0.1:{port}", timeout_s=5.0)
    try:
        yield client
    finally:
        await client.aclose()
        server.should_exit = True
        await task


@pytest.fixture
def fakes() -> Fakes:
    return Fakes()


async def test_it_says_it_is_ready_and_which_contract_it_speaks(fakes):
    async with serving(fakes) as client:
        assert await client.check() == "ok"
        assert client.state == "ok"


async def test_a_service_that_is_not_there_is_down_not_an_error():
    client = SpeechClient("http://127.0.0.1:9", timeout_s=0.5)  # nothing listens on port 9
    assert await client.check() == "down"
    await client.aclose()


async def test_what_the_learner_said_is_heard_with_the_context_and_the_expected_words(fakes):
    fakes.stt.text = "Tôi đi chợ."
    fakes.stt.language = "vi"
    async with serving(fakes) as client:
        heard = await RemoteStt(client).transcribe(SPEECH, "the market", ("bird", "word"), True)
    assert heard.text == "Tôi đi chợ." and heard.language == "vi"
    assert [w.w for w in heard.words] == ["Tôi", "đi", "chợ."]
    assert fakes.stt.contexts == ["the market"] and fakes.stt.expected == [("bird", "word")]


async def test_a_listening_that_fails_is_an_stt_error_like_the_model_in_this_process(fakes):
    async def broken(*_a: object, **_k: object) -> None:
        raise SttError("whisper broke")

    fakes.stt.transcribe = broken  # type: ignore[method-assign]
    async with serving(fakes) as client:
        with pytest.raises(SttError):
            await RemoteStt(client).transcribe(SPEECH)


async def test_no_service_is_an_stt_error_too():
    client = SpeechClient("http://127.0.0.1:9", timeout_s=0.5)
    with pytest.raises(SttError):
        await RemoteStt(client).transcribe(SPEECH)
    await client.aclose()


async def test_whether_the_learner_finished_is_asked_with_the_last_seconds_only(fakes):
    seen: list[int] = []

    async def probability(audio: Audio) -> float:
        seen.append(len(audio))
        return 0.83

    fakes.turn.completion_probability = probability  # type: ignore[method-assign]
    long_talk = np.zeros(16000 * 20, dtype=np.float32)
    async with serving(fakes) as client:
        assert await RemoteTurn(client).completion_probability(long_talk) == pytest.approx(0.83)
    assert seen == [16000 * 8]


async def test_her_voice_arrives_piece_by_piece_with_its_word_timings(fakes):
    async with serving(fakes) as client:
        voice = RemoteTts(client, "en")
        chunks = [c async for c in voice.synthesize("one two three four five six", "slow")]
    assert voice.sample_rate == wire.TTS_SAMPLE_RATE
    assert len(chunks) == 2 and all(len(c.pcm16) > 0 for c in chunks)
    assert [w.word for w in chunks[0].words] == ["one", "two", "three"]
    assert fakes.en.calls == ["one two three four five six"] and fakes.en.paces == ["slow"]


async def test_when_the_app_stops_listening_the_voice_stops_too(fakes):
    """A learner who interrupts her: the model must not go on reading the sentence."""
    async with serving(fakes) as client:
        stream = RemoteTts(client, "vi").synthesize("Một câu rất dài", "natural")
        got = 0
        async for _ in stream:
            got += 1
            if got == 3:
                break
        await stream.aclose()  # type: ignore[attr-defined]
        await asyncio.wait_for(fakes.vi.stopped.wait(), 2.0)
    assert fakes.vi.made < fakes.vi.pieces


async def test_a_voice_that_breaks_half_way_is_a_tts_error_after_what_was_said(fakes):
    fakes.vi.fail_after = 2
    got = []
    async with serving(fakes) as client:
        with pytest.raises(TtsError, match="the voice broke"):
            async for chunk in RemoteTts(client, "vi").synthesize("Xin chào", "natural"):
                got.append(chunk)
    assert len(got) == 2


async def test_an_unknown_voice_is_refused(fakes):
    async with serving(fakes) as client:
        with pytest.raises(TtsError):
            async for _ in RemoteTts(client, "fr").synthesize("Bonjour", "natural"):
                pass


async def test_how_clearly_it_was_said_comes_back_and_a_failure_is_no_score(fakes):
    async with serving(fakes) as client:
        scorer = RemotePron(client)
        result = await scorer.score(SPEECH, "think about it")
        assert result is not None and [w.word for w in result.words] == ["think", "about", "it"]
        assert result.words[0].phones[0].heard == "t"
        fakes.pron = None
    client = SpeechClient("http://127.0.0.1:9", timeout_s=0.5)
    assert await RemotePron(client).score(SPEECH, "think") is None  # never costs the turn
    await client.aclose()


async def test_a_service_without_the_scorer_gives_no_score():
    fakes = Fakes(pron=None)
    async with serving(fakes) as client:
        assert await RemotePron(client).score(SPEECH, "think") is None


async def test_warming_reaches_both_models_and_never_fails_the_lesson(fakes):
    async with serving(fakes) as client:
        await RemoteStt(client).warm()
        await RemotePron(client).warm()
    assert fakes.stt.warmed == 1 and fakes.pron is not None and fakes.pron.warmed == 1
    client = SpeechClient("http://127.0.0.1:9", timeout_s=0.5)
    await RemoteStt(client).warm()  # no service: only a head start is lost
    await client.aclose()


async def test_audio_that_is_not_audio_is_refused_not_guessed(fakes):
    async with serving(fakes) as client:
        reply = await client.http.post("/v1/turn", content=b"\x00\x01\x02")
        assert reply.status_code == 422
        reply = await client.http.post("/v1/stt", content=b"not a frame")
        assert reply.status_code == 422
    assert fakes.stt.calls == 0
