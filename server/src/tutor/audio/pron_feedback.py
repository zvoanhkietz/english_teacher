"""What to tell the learner about one scored sentence (pure).

A result can hold a dozen weak sounds; a learner can work on one. `focus` picks the one sound
worth another try (errors Vietnamese speakers typically make come first, because they are the
ones the detector is most often right about) and gives a short tip in Vietnamese on how to make
it. `teacher_line` is what Emma is told, in English.
"""

from __future__ import annotations

from dataclasses import dataclass

from tutor.audio.pronunciation import PhoneScore, PronResult, WordScore

VOWELS = frozenset(
    {
        *("aɪ", "aɪə", "aɪɚ", "aʊ", "eɪ", "i", "iə", "iː", "oʊ", "uː", "æ", "ɐ", "ɑː", "ɑːɹ"),
        *("ɔ", "ɔɪ", "ɔː", "ɔːɹ", "ə", "əl", "ɚ", "ɛ", "ɛɹ", "ɜː", "ɪ", "ɪɹ", "ʊ", "ʊɹ", "ʌ", "ᵻ"),
    }
)

CLEAR_PERCENT = 85  # at or above, with no plainly wrong sound: said clearly
MAX_WEAK_WORDS = 3  # how many weak words Emma is told about


@dataclass(frozen=True, slots=True)
class Tip:
    targets: frozenset[str]
    heard: frozenset[str]  # empty: whatever was heard
    tip_vi: str


def _tip(targets: str, heard: str, tip_vi: str) -> Tip:
    return Tip(frozenset(targets.split()), frozenset(heard.split()), tip_vi)


# Swaps worth teaching, most typical for Vietnamese speakers first.
TIPS: tuple[Tip, ...] = (
    _tip(
        "θ", "t d ɾ", "Âm /θ/ (th): đặt đầu lưỡi giữa hai hàm răng rồi thổi hơi, đừng bật ra /t/."
    ),
    _tip("θ", "s f", "Âm /θ/ (th): đầu lưỡi ló ra giữa hai hàm răng, không phải /s/."),
    _tip("ð", "d t ɾ z", "Âm /ð/ (th của “this”): lưỡi giữa hai hàm răng và rung cổ họng."),
    _tip("ʃ", "s", "Âm /ʃ/ (sh): chu môi ra, lưỡi lùi về sau hơn /s/."),
    _tip("s", "ʃ", "Âm /s/: môi dẹt, đầu lưỡi sát chân răng, không chu môi như /ʃ/."),
    _tip("ɹ", "l n", "Âm /r/: cong lưỡi lên nhưng không chạm vòm miệng, môi hơi tròn."),
    _tip("l", "n ɹ", "Âm /l/: đầu lưỡi chạm hẳn vào chân răng trên."),
    _tip("v", "b w f", "Âm /v/: răng trên chạm nhẹ môi dưới và rung cổ họng."),
    _tip("z", "s", "Âm /z/: giống /s/ nhưng rung cổ họng."),
    _tip("ŋ", "n", "Âm /ŋ/ (ng): cuống lưỡi chạm vòm mềm, đầu lưỡi không chạm răng."),
    _tip("tʃ", "t ʃ s", "Âm /tʃ/ (ch): bật /t/ rồi thả ngay thành /ʃ/, chu môi."),
    _tip("dʒ", "z j tʃ d ʒ", "Âm /dʒ/ (j): như /tʃ/ nhưng rung cổ họng."),
    _tip("p", "b", "Âm /p/: bật hơi mạnh, không rung cổ họng."),
    _tip("ɪ", "iː", "Âm /ɪ/ ngắn và lỏng, miệng thả lỏng (“live” khác “leave”)."),
    _tip("iː", "ɪ ɛ", "Âm /iː/ dài, kéo môi sang hai bên như đang cười."),
    _tip("eɪ", "ɛ æ", "Âm /eɪ/ là âm đôi: trượt từ “e” sang “i”."),
    _tip("oʊ", "ɔ ɔː ɑː ʌ", "Âm /oʊ/ là âm đôi: trượt từ “ô” sang “u”, tròn môi dần."),
    _tip("æ", "ɛ ʌ ɑː", "Âm /æ/: há miệng rộng và kéo sang hai bên."),
    _tip("aɪ", "ʌ ɑː æ", "Âm /aɪ/ là âm đôi: trượt từ “a” sang “i”."),
)


@dataclass(frozen=True, slots=True)
class Focus:
    """The one sound to try again."""

    word: str
    ipa: str
    heard: str  # "" when the sound was left out
    kind: str  # swap | final | missing | unclear
    tip_vi: str


def _final(word: WordScore, at: int) -> bool:
    return at == len(word.phones) - 1 and len(word.phones) > 1 and word.phones[at].ipa not in VOWELS


def _judge(word: WordScore, at: int) -> tuple[int, Focus] | None:
    """How teachable this weak sound is (lower is better), and what to say about it."""
    phone = word.phones[at]
    if phone.credit > 0:
        return None
    for rank, known in enumerate(TIPS):
        if phone.ipa in known.targets and phone.heard in known.heard:
            return rank, Focus(word.word, phone.ipa, phone.heard, "swap", known.tip_vi)
    if not phone.heard and _final(word, at):
        text = f"Đọc rõ âm cuối /{phone.ipa}/ của từ “{word.word}”, đừng nuốt mất."
        return len(TIPS), Focus(word.word, phone.ipa, "", "final", text)
    if not phone.heard:
        text = f"Âm /{phone.ipa}/ trong từ “{word.word}” bị lướt mất, đọc chậm lại từng âm."
        return len(TIPS) + 1, Focus(word.word, phone.ipa, "", "missing", text)
    text = f"Âm /{phone.ipa}/ trong từ “{word.word}” nghe gần giống /{phone.heard}/, thử lại nhé."
    return len(TIPS) + 2, Focus(word.word, phone.ipa, phone.heard, "unclear", text)


def is_clear(result: PronResult) -> bool:
    """Said clearly: a high score and nothing worth another try."""
    return result.percent >= CLEAR_PERCENT and focus(result) is None


def focus(result: PronResult) -> Focus | None:
    """The sound most worth another try, or None when there is none.

    In a sentence that was clear overall only a typical swap or a dropped ending is named: one
    odd low sound there is more often the detector's mistake than the learner's.
    """
    known = len(TIPS) if result.percent >= CLEAR_PERCENT else len(TIPS) + 2
    found = [
        (judged[0], word.phones[at].score, n, judged[1])
        for n, word in enumerate(result.words)
        for at in range(len(word.phones))
        if (judged := _judge(word, at)) is not None and judged[0] <= known
    ]
    return min(found, key=lambda f: f[:3])[3] if found else None


def _why(word: WordScore) -> str:
    """The same sound `focus` would pick in this word, so Emma and the card agree."""
    judged = [
        (j[0], word.phones[at].score, at)
        for at in range(len(word.phones))
        if (j := _judge(word, at))
    ]
    worst = word.phones[min(judged)[2]] if judged else min(word.phones, key=lambda p: p.score)
    return _phone_note(word, worst)


def _phone_note(word: WordScore, phone: PhoneScore) -> str:
    if phone.credit > 0:
        return "a little unclear"
    if not phone.heard:
        place = "final " if word.phones[-1] is phone and phone.ipa not in VOWELS else ""
        return f"{place}/{phone.ipa}/ missing"
    return f"/{phone.ipa}/ sounded like /{phone.heard}/"


def teacher_line(result: PronResult) -> str:
    """One line for Emma: the sentence, how clearly it was said, and the weakest words."""
    head = f'asked "{result.text}", clarity {result.percent}%'
    chosen = focus(result)
    if result.percent >= CLEAR_PERCENT and chosen is None:
        return head + " (clear)"
    weak = sorted((w for w in result.words if w.phones and w.score < 1), key=lambda w: w.score)
    if chosen is not None:  # the word the learner is shown comes first: she works on that one
        weak.sort(key=lambda w: w.word != chosen.word)
    notes = [f"{w.word}: {_why(w)}" for w in weak[:MAX_WEAK_WORDS]]
    return " | ".join([head, *notes])
