"""What Whisper heard, before any rule is applied to it, and the two questions asked of plain
text (which language, any Vietnamese letters). No model is imported here: the app reads these
types too, while the model itself runs in the speech service (tutor/speech/engines)."""

from __future__ import annotations

from dataclasses import dataclass

ALLOWED_LANGUAGES = ("en", "vi")
VIETNAMESE_DIACRITICS = set("ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ")


@dataclass(frozen=True, slots=True)
class RawWord:
    word: str
    start: float
    end: float
    probability: float


@dataclass(frozen=True, slots=True)
class RawTranscript:
    text: str
    language: str
    language_prob: float
    words: tuple[RawWord, ...]
    avg_logprob: float
    no_speech_prob: float
    compression_ratio: float


def pick_language(probs: dict[str, float]) -> tuple[str, float]:
    """Renormalise Whisper's language distribution over English and Vietnamese only."""
    en, vi = probs.get("en", 0.0), probs.get("vi", 0.0)
    total = en + vi
    if total <= 0:
        return "en", 0.5
    return ("en", en / total) if en >= vi else ("vi", vi / total)


def has_vietnamese_diacritics(text: str) -> bool:
    return any(ch in VIETNAMESE_DIACRITICS for ch in text.lower())
