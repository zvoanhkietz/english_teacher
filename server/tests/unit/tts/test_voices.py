import asyncio

from tutor.fakes import FakeTts
from tutor.tts.router import TtsRouter
from tutor.tts.sentence_chunker import Segment
from tutor.tts.voices import split_voices


def test_quoted_english_inside_vietnamese_gets_the_english_voice():
    text = 'Mình nói "many new applicants" chứ không phải "new many applicants" nhé.'
    assert split_voices(text) == [
        ("vi", "Mình nói "),
        ("en", "many new applicants"),
        ("vi", " chứ không phải "),
        ("en", "new many applicants"),
        ("vi", " nhé."),
    ]


def test_single_quotes_keep_contractions_and_vietnamese_quotes_stay_vietnamese():
    assert split_voices("Dùng 'I've been working' nhé.") == [
        ("vi", "Dùng "),
        ("en", "I've been working"),
        ("vi", " nhé."),
    ]
    assert split_voices('Từ "thì quá khứ" rất quan trọng.') == [
        ("vi", 'Từ "thì quá khứ" rất quan trọng.')
    ]
    assert split_voices("Không có gì.") == [("vi", "Không có gì.")]


def test_router_speaks_each_part_with_its_voice():
    en, vi = FakeTts(), FakeTts()
    router = TtsRouter(en, vi, en.sample_rate, english_quotes_in_vi=True)

    async def collect() -> list:
        return [c async for c in router.synthesize(Segment("vi", 'Nói "I went" nhé.'), "normal")]

    chunks = asyncio.run(collect())
    assert vi.calls == ["Nói", "nhé."] and en.calls == ["I went"]
    assert len(chunks) == 3


def test_by_default_vietnamese_is_one_voice_english_words_included():
    en, vi = FakeTts(), FakeTts()
    router = TtsRouter(en, vi, en.sample_rate)

    async def collect() -> list:
        return [c async for c in router.synthesize(Segment("vi", 'Nói "I went" nhé.'), "normal")]

    asyncio.run(collect())
    assert vi.calls == ['Nói "I went" nhé.'] and en.calls == []
