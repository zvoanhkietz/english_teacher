import wave

import numpy as np

from tutor.audio.stt import drop_reason, postprocess
from tutor.audio.whisper_single_pass import RawTranscript, RawWord
from tutor.session.screening import is_backchannel, is_echo, is_unclear, save_wav


def raw(text, words=(), no_speech=0.0, logprob=-0.2, compression=1.0):
    return RawTranscript(text, "en", 0.9, words, logprob, no_speech, compression)


def test_echo_is_the_teachers_own_words():
    teacher = "So tell me, how was your day today? Anything interesting happen?"
    assert is_echo("how was your day", teacher)
    assert is_echo("Anything interesting?", teacher)
    assert not is_echo("I went to the gym after work", teacher)
    assert not is_echo("", teacher)
    assert not is_echo("how was your day", "")


def test_drop_reason_names_the_filter():
    assert drop_reason(raw(""), 0.6, 2.4) == "empty"
    assert drop_reason(raw("hello", no_speech=0.9, logprob=-1.5), 0.6, 2.4) == "no_speech"
    assert drop_reason(raw("la la la", compression=3.0), 0.6, 2.4) == "repetitive"
    assert drop_reason(raw("Thank you.", logprob=-0.8), 0.6, 2.4) == "hallucination"
    assert drop_reason(raw("Thank you."), 0.6, 2.4) == ""  # clearly said (a child thanking)
    me = (RawWord("me", 0, 0.2, 0.1),)
    assert drop_reason(raw("me", words=me, logprob=-1.2), 0.6, 2.4) == "noise"
    assert drop_reason(raw("I like tea"), 0.6, 2.4) == ""


def test_dropped_result_keeps_diagnostics():
    result = postprocess(raw("hello", no_speech=0.9, logprob=-1.5), 0.6, 2.4)
    assert result.is_empty
    assert result.drop_reason == "no_speech"
    assert (result.raw_text, result.no_speech_prob) == ("hello", 0.9)


def test_save_wav_writes_16k_mono(tmp_path):
    path = save_wav(tmp_path / "u", "abcdef123456", np.zeros(1600, dtype=np.float32), 16000)
    assert path is not None and path.name.endswith("abcdef12.wav")
    with wave.open(str(path)) as f:
        assert (f.getnchannels(), f.getframerate(), f.getnframes()) == (1, 16000, 1600)


def test_save_wav_failure_returns_none(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert save_wav(blocker / "sub", "id", np.zeros(10, dtype=np.float32), 16000) is None


def test_short_friendly_replies_are_backchannels_but_stop_words_are_not():
    assert is_backchannel("Hi Emma.")
    assert is_backchannel("Yeah")
    assert not is_backchannel("Wait!")
    assert not is_backchannel("Sorry, what?")
    assert not is_backchannel("I have a question")
    assert not is_backchannel("")
    assert not is_backchannel("Ủa lộn")  # Vietnamese: the learner means something


def test_unclear_means_low_average_word_confidence():
    assert is_unclear([0.3, 0.4, 0.35])
    assert not is_unclear([0.8, 0.9, 0.6])
    assert not is_unclear([])


def test_long_subtitle_hallucinations_are_dropped():
    heard = "Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn"
    assert drop_reason(raw(heard), 0.6, 2.4) == "hallucination"
    assert drop_reason(raw("Thanks for watching, see you next time!"), 0.6, 2.4) == "hallucination"
    assert drop_reason(raw("I watched a video about swans"), 0.6, 2.4) == ""


def test_context_decode_wins_only_for_a_clear_repetition():
    from tutor.audio.stt import context_overlap, prefer_context

    said = 'Sure! "My bird is orange and red."'
    assert prefer_context("My purse is orange and red.", "My bird is orange and red.", said)
    assert prefer_context("My bar is D. Okay.", "My bird is dead.", "or my bird is dead.")
    teacher = "What a pretty bird! Is he a parakeet, one of those small colorful birds?"
    assert not prefer_context("Why you want a bird?", "Why are you one of those?", teacher)
    assert not prefer_context("My bird is dead.", "My birth is dead.", "Great job Helen!")
    assert context_overlap("", said) == 0.0


def test_english_with_vietnamese_place_names_stays_english():
    from tutor.audio.stt import is_vietnamese

    assert not is_vietnamese("I came to Hanoi, Đà Lạt, and Vũng Tàu.")
    assert is_vietnamese("Ý mình nói là How old are you?")
    assert is_vietnamese("Cảm ơn.")
    assert not is_vietnamese("")
    assert postprocess(raw("I came to Hanoi, Đà Lạt, and Vũng Tàu."), 0.6, 2.4).language == "en"
