"""Fast fake engines for tests and `TUTOR_FAKE=1` (no models, no network)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import numpy as np

from tutor.audio.pcm import Audio, pcm16_bytes
from tutor.audio.pron_engine import spoken_words
from tutor.audio.pronunciation import PhoneScore, PronResult, WordScore
from tutor.audio.stt import SttResult, Word
from tutor.llm.base import LlmDelta, LlmDone, LlmEvent, UserTurn
from tutor.llm.oneshot import JsonAnswer
from tutor.llm.usage import Usage
from tutor.tts.base import TtsChunk, WordTiming

FAKE_RATE = 24000


@dataclass
class FakeStt:
    text: str = "I go to the market yesterday."
    language: str = "en"
    delay_s: float = 0.0
    calls: int = 0
    contexts: list[str] = field(default_factory=list)
    expected: list[tuple[str, ...]] = field(default_factory=list)
    warmed: int = 0

    async def warm(self) -> None:
        self.warmed += 1

    async def transcribe(
        self,
        audio: Audio,
        context: str = "",
        expected: tuple[str, ...] = (),
        short_answers: bool = False,
    ) -> SttResult:
        self.calls += 1
        self.contexts.append(context)
        self.expected.append(expected)
        await asyncio.sleep(self.delay_s)
        words = tuple(
            Word(w, i * 0.3, i * 0.3 + 0.25, 0.95) for i, w in enumerate(self.text.split())
        )
        return SttResult(self.text, self.language, 0.95, words)


@dataclass
class FakePronScorer:
    """Hears every word clearly, except the "th" of a word that has one (heard as /t/)."""

    calls: list[tuple[int, str]] = field(default_factory=list)  # (samples, sentence)
    warmed: int = 0

    async def warm(self) -> None:
        self.warmed += 1

    async def score(self, audio: Audio, text: str) -> PronResult | None:
        self.calls.append((len(audio), text))
        words = spoken_words(text)
        if not words:
            return None
        return PronResult(text.strip(), tuple(self._word(w) for w in words))

    @staticmethod
    def _word(word: str) -> WordScore:
        if word.lower().startswith("th"):
            return WordScore(word, (PhoneScore("θ", 0.02, "t"), PhoneScore("ɪ", 0.9, "ɪ")))
        return WordScore(word, (PhoneScore("ə", 0.9, "ə"),))


@dataclass
class FakeTurnDetector:
    probability: float = 0.9

    async def completion_probability(self, turn_audio: Audio) -> float:
        return self.probability


@dataclass
class FakeTts:
    sample_rate: int = FAKE_RATE
    chunk_ms: int = 200
    delay_s: float = 0.0
    calls: list[str] = field(default_factory=list)
    paces: list[str] = field(default_factory=list)

    async def synthesize(self, text: str, pace: str) -> AsyncIterator[TtsChunk]:
        self.calls.append(text)
        self.paces.append(pace)
        words = text.split()
        n = max(1, len(words) // 3)
        for i in range(n):
            await asyncio.sleep(self.delay_s)
            t = np.arange(self.sample_rate * self.chunk_ms // 1000) / self.sample_rate
            tone = 0.1 * np.sin(2 * np.pi * 220 * t).astype(np.float32)
            timed = tuple(
                WordTiming(w, i * self.chunk_ms + j * 60, 60)
                for j, w in enumerate(words[i * 3 : (i + 1) * 3])
            )
            yield TtsChunk(pcm16_bytes(tone), timed)


@dataclass
class FakeLlm:
    """Replies with scripted TutorScript; each reply streamed in small deltas."""

    replies: list[str] = field(
        default_factory=lambda: [
            "Hi Kiet! I'm Emma. How was your day?",
        ]
    )
    default_reply: str = (
        "Oh, you went to the market yesterday! What did you buy? "
        '<fix kind="grammar" said="I go" better="I went" why_vi="Dùng quá khứ cho yesterday."/>'
        '<level cefr="A2" confidence="0.5"/>'
    )
    delta_delay_s: float = 0.0
    received: list[UserTurn] = field(default_factory=list)
    started: int = 0
    closed: int = 0
    interrupts: int = 0

    async def start(self) -> None:
        self.started += 1

    async def send(self, turn: UserTurn) -> AsyncIterator[LlmEvent]:
        self.received.append(turn)
        reply = self.replies.pop(0) if self.replies else self.default_reply
        for i in range(0, len(reply), 7):
            await asyncio.sleep(self.delta_delay_s)
            yield LlmDelta(reply[i : i + 7])
        yield LlmDone(
            interrupted=False,
            ttft_ms=1,
            cost_usd=0.002,
            usage=Usage(10, 20, 3000, 0, 0.002),
        )

    async def interrupt(self, turn: UserTurn) -> None:
        self.interrupts += 1

    async def close(self) -> None:
        self.closed += 1


FAKE_REPORT = {
    "mission_done": True,  # a good lesson: the mission's goal was reached
    "estimates": [
        {"skill": "listening", "level": "A2", "within": "high", "confidence": 0.8},
        {"skill": "fluency", "level": "A2", "within": "mid", "confidence": 0.8},
        {"skill": "grammar", "level": "A2", "within": "mid", "confidence": 0.8},
        {"skill": "vocabulary", "level": "A2", "within": "mid", "confidence": 0.8},
        {"skill": "interaction", "level": "A2", "within": "high", "confidence": 0.8},
    ],
    "cefr": "A2",
    "confidence": 0.7,
    "summary_vi": "Bạn trò chuyện tự tin và trả lời đúng câu hỏi của Emma.",
    "strengths_vi": ["Trả lời đúng trọng tâm", "Dám nói câu dài"],
    "focus_vi": ["Thì quá khứ: went, saw"],
    "mistakes": [{"kind": "grammar", "said": "I go yesterday", "better": "I went yesterday"}],
    "new_words": [{"en": "market", "vi": "chợ"}],
    "facts": ["Goes to the market on weekends."],
    "recap_en": "Talked about the market. Practise the past simple next time.",
}


@dataclass
class FakeEvaluator:
    """Grades every lesson the same way; `fail=True` makes it fail like an unreachable Claude."""

    report: dict[str, object] = field(default_factory=lambda: dict(FAKE_REPORT))
    fail: bool = False
    calls: list[object] = field(default_factory=list)

    async def evaluate(self, data: object) -> object:
        from tutor.errors import EvaluationError
        from tutor.learner.report import AiReport

        self.calls.append(data)
        if self.fail:
            raise EvaluationError("fake evaluator is down")
        return AiReport.model_validate(self.report)


@dataclass
class FakeAsk:
    """Answers the admin page's questions without Claude: a fixed reason, or a failure."""

    answer: dict[str, object] = field(
        default_factory=lambda: {
            "reason_vi": "Emma nói quá nhanh so với trình độ của học viên.",
            "notes": [{"kind": "problem", "area": "speed", "text_vi": "Emma nói quá nhanh."}],
            "summary_vi": "Học viên học đều.",
            "actions": [
                {
                    "kind": "improve",
                    "priority": "high",
                    "title_vi": "Nói chậm hơn ở A2",
                    "why_vi": "Hai học viên than nhanh.",
                    "count": 2,
                }
            ],
        }
    )
    fail: bool = False
    calls: list[str] = field(default_factory=list)

    async def ask(self, system: str, prompt: str, schema: dict[str, object]) -> JsonAnswer:
        from tutor.errors import EvaluationError

        self.calls.append(prompt)
        if self.fail:
            raise EvaluationError("fake analyst is down")
        return JsonAnswer(dict(self.answer), Usage(50, 200, 4000, 0, 0.01))
