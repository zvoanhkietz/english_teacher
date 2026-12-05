"""Streaming parser for TutorScript: spoken text with inline control tags.

Plain text is English speech, <vi>…</vi> is Vietnamese speech, <ask>…</ask> is the main
request of the turn (said after a beat, a little slower, and highlighted on screen),
self-closing tags such as <fix …/> are controls that are never spoken. Deltas may split a tag
anywhere.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import structlog

log = structlog.get_logger(__name__)

# <fix why_vi="…"/> explanations in Vietnamese can be long; a tag is never spoken
MAX_PENDING_TAG = 2000
_ATTR = re.compile(r'([a-zA-Z_]+)="([^"]*)"')
_TAG = re.compile(r'^<(/?)([a-zA-Z_]+)((?:\s+[a-zA-Z_]+="[^"]*")*)\s*/?>$')
_INNER_TAG = re.compile(r"</?[a-zA-Z_]+\s*/?>")


def tag_end(text: str) -> int:
    """Index of the '>' closing the tag that starts `text`; a '>' inside a quoted attribute value
    (the model sometimes writes why_vi="<vi>…</vi>") does not count. -1 if not closed yet."""
    quoted = False
    for i, ch in enumerate(text):
        if ch == '"':
            quoted = not quoted
        elif ch == ">" and not quoted:
            return i
    return -1


def clean_attr(value: str) -> str:
    return _INNER_TAG.sub("", value)


@dataclass(frozen=True, slots=True)
class TagSpec:
    required: tuple[str, ...] = ()
    enums: tuple[tuple[str, tuple[str, ...]], ...] = ()


# The avatar draws exactly these (web/src/avatar/live2d-face.ts and live2d-gestures.ts): the
# first rows are what the prompt teaches, the last row is older names still understood.
MOODS = (
    *("neutral", "happy", "love", "surprised", "curious", "thinking", "sad"),
    *("angry", "fear"),
)
GESTURES = (
    *("wave", "nod", "shake", "think", "lean", "index", "open", "thumbup", "ok", "shrug"),
    *("handup", "thumbdown", "side"),
)

ALERT_KINDS = ("harm", "abuse", "bullying", "danger")

CONTROL_TAGS: dict[str, TagSpec] = {
    "mood": TagSpec(
        ("name",),
        (("name", MOODS),),
    ),
    "gesture": TagSpec(("name",), (("name", GESTURES),)),
    "pace": TagSpec(("value",), (("value", ("slow", "normal")),)),
    "fix": TagSpec(("kind", "better"), (("kind", ("grammar", "vocab", "phrasing", "pron")),)),
    "level": TagSpec(("cefr",), (("cefr", ("A1", "A2", "B1", "B2", "C1", "C2")),)),
    "drill": TagSpec(("text",)),
    # the word the learner is guessing now (never spoken; helps speech recognition hear it)
    "word": TagSpec(("text",)),
    "note": TagSpec(("text",)),  # a lasting fact about the learner, kept for later lessons
    # a sign of danger (prompts.py SAFETY): the admin is told at once (learner/feedback_service.py)
    "alert": TagSpec(("kind",), (("kind", ALERT_KINDS),)),
    # one finished challenge round; the app computes its points (learner/challenges.py)
    "round": TagSpec(("kind",), (("kind", ("vocab", "quick", "question", "story", "clarify")),)),
    "look": TagSpec(),
    # the learner asked to stop and she said goodbye: the lesson closes after her words
    "end": TagSpec(),
}


@dataclass(frozen=True, slots=True)
class Speech:
    lang: str
    text: str
    ask: bool = False  # the turn's main request (<ask>…</ask>)


@dataclass(frozen=True, slots=True)
class Control:
    name: str
    attrs: tuple[tuple[str, str], ...] = ()

    def get(self, key: str, default: str = "") -> str:
        return dict(self.attrs).get(key, default)


ScriptEvent = Speech | Control


def is_valid_control(name: str, attrs: dict[str, str]) -> bool:
    spec = CONTROL_TAGS.get(name)
    if spec is None or any(not attrs.get(k) for k in spec.required):
        return False
    return all(attrs.get(k, allowed[0]) in allowed for k, allowed in spec.enums)


class TutorScriptParser:
    """Feed text deltas; get back immutable ScriptEvents in order."""

    def __init__(self) -> None:
        self._buf = ""
        self._in_vi = False
        self._in_ask = False
        self._skipping = False  # inside an over-long tag: discard until its closing '>'

    @property
    def lang(self) -> str:
        return "vi" if self._in_vi else "en"

    def feed(self, delta: str) -> tuple[ScriptEvent, ...]:
        self._buf += delta
        return self._drain(final=False)

    def flush(self) -> tuple[ScriptEvent, ...]:
        events = self._drain(final=True)
        self._in_vi = False
        self._in_ask = False
        self._skipping = False
        return events

    def _drain(self, final: bool) -> tuple[ScriptEvent, ...]:
        out: list[ScriptEvent] = []
        while self._buf:
            if self._skipping:
                gt = self._buf.find(">")
                if gt == -1:
                    self._buf = ""
                    break
                self._skipping = False
                self._buf = self._buf[gt + 1 :]
                continue
            lt = self._buf.find("<")
            if lt == -1:
                self._emit_text(self._buf, out)
                self._buf = ""
                break
            self._emit_text(self._buf[:lt], out)
            rest = self._buf[lt:]
            if len(rest) == 1:
                if final:
                    self._emit_text(rest, out)
                    rest = ""
                self._buf = rest
                break
            if not (rest[1].isalpha() or rest[1] == "/"):
                self._emit_text("<", out)  # e.g. "3 < 5": a literal, not a tag
                self._buf = rest[1:]
                continue
            gt = tag_end(rest)
            if gt == -1:
                if final or len(rest) > MAX_PENDING_TAG:
                    log.warning("tutor_script.unclosed_tag", chars=len(rest))
                    self._skipping = not final  # the rest of this tag must not be spoken
                    rest = ""
                self._buf = rest
                break
            self._handle_tag(rest[: gt + 1], out)
            self._buf = rest[gt + 1 :]
        return tuple(out)

    def _emit_text(self, text: str, out: list[ScriptEvent]) -> None:
        if not text:
            return
        last = out[-1] if out else None
        if isinstance(last, Speech) and (last.lang, last.ask) == (self.lang, self._in_ask):
            out[-1] = Speech(self.lang, last.text + text, self._in_ask)
        else:
            out.append(Speech(self.lang, text, self._in_ask))

    def _handle_tag(self, tag: str, out: list[ScriptEvent]) -> None:
        m = _TAG.match(tag)
        if m is None:
            log.warning("tutor_script.bad_tag", tag=tag[:60])
            return
        closing, raw_name, raw_attrs = m.groups()
        name = raw_name.lower()
        if name == "vi":
            self._in_vi = not closing
            return
        if name == "ask":
            self._in_ask = not closing
            return
        if closing:
            return
        attrs = {k: clean_attr(v) for k, v in _ATTR.findall(raw_attrs)}
        if is_valid_control(name, attrs):
            out.append(Control(name, tuple(sorted(attrs.items()))))
        else:
            log.warning("tutor_script.dropped_tag", tag=name)
