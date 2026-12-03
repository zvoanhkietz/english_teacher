"""Split streamed speech into TTS-sized segments as early as is natural.

- cut after . ! ? … followed by whitespace (not after abbreviations or decimals)
- cut whenever the language changes, and around the turn's main request (<ask>)
- the first segment of a turn may be cut early at , ; : — once it is >= 20 chars
- segments over 180 chars are cut at the last comma/space
- segments under 12 chars are merged with the next same-language text (unless flushing)
- a mood or gesture tag belongs to the sentence after it: `cut_sentence` ends the finished
  sentence before the tag, however short ("Well done!"), so the tag is not shown too early
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from tutor.llm.tutor_script import Speech

MIN_CHARS = 12
EARLY_CUT_CHARS = 20
MAX_CHARS = 180
ABBREVIATIONS = ("mr.", "mrs.", "ms.", "dr.", "e.g.", "i.e.", "etc.", "vs.", "st.", "a.m.", "p.m.")
_SENTENCE_END = re.compile(r"[.!?…]+[\"')\]]*(?=\s)")
_EARLY_END = re.compile(r"[,;:—](?=\s)")
_FINISHED = re.compile(r"[.!?…]+[\"')\]]*\s*$")


@dataclass(frozen=True, slots=True)
class Segment:
    lang: str
    text: str
    ask: bool = False  # the turn's main request (llm/tutor_script.py)


class SentenceChunker:
    def __init__(self) -> None:
        self._lang = "en"
        self._ask = False
        self._buf = ""
        self._emitted_any = False

    def feed(self, speech: Speech) -> tuple[Segment, ...]:
        out: list[Segment] = []
        if (speech.lang, speech.ask) != (self._lang, self._ask):
            out.extend(self._take_all())
            self._lang, self._ask = speech.lang, speech.ask
        self._buf += speech.text
        out.extend(self._cut_ready())
        return tuple(out)

    def cut_sentence(self) -> tuple[Segment, ...]:
        """Emit what is held if it is a finished sentence; half a sentence stays in one piece."""
        if not _FINISHED.search(self._buf) or self._is_abbreviation(len(self._buf.rstrip())):
            return ()
        return self._take_all()

    def flush(self) -> tuple[Segment, ...]:
        out = self._take_all()
        self._emitted_any = False
        self._lang, self._ask = "en", False
        return out

    def _cut_ready(self) -> list[Segment]:
        out: list[Segment] = []
        while True:
            cut = self._find_cut()
            if cut is None:
                break
            head, self._buf = self._buf[:cut], self._buf[cut:]
            out.extend(self._emit(head))
        return out

    def _find_cut(self) -> int | None:
        for m in _SENTENCE_END.finditer(self._buf):
            end = m.end()
            if self._is_abbreviation(end) or len(self._buf[:end].strip()) < MIN_CHARS:
                continue
            return self._include_space(end)
        if not self._emitted_any and len(self._buf) >= EARLY_CUT_CHARS:
            for m in _EARLY_END.finditer(self._buf):
                if m.end() >= EARLY_CUT_CHARS:
                    return self._include_space(m.end())
        if len(self._buf) > MAX_CHARS:
            window = self._buf[:MAX_CHARS]
            pos = max(window.rfind(", "), window.rfind(" "))
            return pos + 1 if pos > 0 else MAX_CHARS
        return None

    def _is_abbreviation(self, end: int) -> bool:
        words = self._buf[:end].lower().split()
        tail = words[-1].lstrip("\"'([“‘") if words else ""  # the whole word: "best." is not "st."
        return tail in ABBREVIATIONS or bool(re.search(r"\d\.$", self._buf[:end]))

    def _include_space(self, end: int) -> int:
        while end < len(self._buf) and self._buf[end].isspace():
            end += 1
        return end

    def _take_all(self) -> tuple[Segment, ...]:
        head, self._buf = self._buf, ""
        return tuple(self._emit(head))

    def _emit(self, text: str) -> list[Segment]:
        """Whitespace-only text carries nothing to speak and is dropped."""
        if not text.strip():
            return []
        self._emitted_any = True
        return [Segment(self._lang, text, self._ask)]
