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


def test_one_voice_for_vietnamese_can_be_set_back():
    en, vi = FakeTts(), FakeTts()
    router = TtsRouter(en, vi, en.sample_rate, english_quotes_in_vi=False)

    async def collect() -> list:
        return [c async for c in router.synthesize(Segment("vi", 'Nói "I went" nhé.'), "normal")]

    asyncio.run(collect())
    assert vi.calls == ['Nói "I went" nhé.'] and en.calls == []


def test_by_default_quoted_english_gets_the_english_voice():
    # the Vietnamese voice made it sound "Vietlish" (owner, 2026-12-04)
    en, vi = FakeTts(), FakeTts()
    router = TtsRouter(en, vi, en.sample_rate)

    async def collect() -> list:
        text = 'Bạn hỏi lại "Which place?" hoặc "Where exactly?" nha.'
        return [c async for c in router.synthesize(Segment("vi", text), "A2")]

    asyncio.run(collect())
    assert en.calls == ["Which place?", "Where exactly?"] and en.paces == ["A2", "A2"]
    assert vi.calls == ["Bạn hỏi lại", "hoặc", "nha."]


def test_a_lone_sound_stays_with_the_vietnamese_voice():
    assert split_voices('Đặt lưỡi giữa hai hàm răng để nói "th" nhé.') == [
        ("vi", 'Đặt lưỡi giữa hai hàm răng để nói "th" nhé.')
    ]
    assert split_voices('"I am" nhé.')[0] == ("en", "I am")
