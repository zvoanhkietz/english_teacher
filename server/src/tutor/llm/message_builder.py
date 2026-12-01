"""Pure builders for the per-turn message sent to the teacher."""

from __future__ import annotations

from dataclasses import dataclass

from tutor.llm.base import UserTurn

EVENT_TYPES = ("lesson_start", "silence", "lesson_end", "face_left", "face_returned", "hint")


@dataclass(frozen=True, slots=True)
class TurnContext:
    turn: int
    elapsed_s: float
    learner_lang: str | None = None
    learner_lang_prob: float | None = None
    unclear_words: tuple[tuple[str, float], ...] = ()
    # how clearly they said the sentence you asked for (tutor.audio.pron_feedback.teacher_line)
    pron: str | None = None
    interrupted_after: str | None = None
    resumed: bool = False
    your_look: str | None = None
    mission: str | None = None
    profile: str | None = None
    fluency: str | None = None
    camera: str | None = None
    image_attached: bool = False


def escape(text: str) -> str:
    """Learner speech must never be able to open or close a tag."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_elapsed(seconds: float) -> str:
    total = max(0, int(seconds))
    return f"{total // 60:02d}:{total % 60:02d}"


def render_ctx(ctx: TurnContext) -> str:
    lines = [f"turn: {ctx.turn} | elapsed: {format_elapsed(ctx.elapsed_s)}"]
    if ctx.learner_lang:
        prob = f" ({ctx.learner_lang_prob:.2f})" if ctx.learner_lang_prob is not None else ""
        lines[0] += f" | learner_lang: {ctx.learner_lang}{prob}"
    if ctx.image_attached:
        lines[0] += " | image: attached"
    if ctx.camera:
        lines.append(f"camera: {ctx.camera}")
    if ctx.unclear_words:
        lines.append(
            "unclear_words: " + ", ".join(f"{escape(w)}({p:.2f})" for w, p in ctx.unclear_words)
        )
    if ctx.pron:
        lines.append(f"pron: {escape(ctx.pron)}")
    if ctx.fluency:
        lines.append(f"fluency: {ctx.fluency}")
    if ctx.interrupted_after is not None:
        lines.append(f'interrupted_after: "{escape(ctx.interrupted_after)}"')
    if ctx.resumed:
        lines.append(
            "resumed: the learner kept talking before you replied; your previous reply was"
            " discarded unheard. This is their whole message: answer it once."
        )
    if ctx.your_look:
        lines.append(f"your_look: {escape(ctx.your_look)}")
    if ctx.profile:
        lines.append(f"learner_profile: {escape(ctx.profile)}")
    if ctx.mission:
        lines.append(f"mission: {escape(ctx.mission)}")
    return "<ctx>\n" + "\n".join(lines) + "\n</ctx>"


def learner_turn(ctx: TurnContext, text: str, jpeg: bytes | None = None) -> UserTurn:
    return UserTurn(f"{render_ctx(ctx)}\n<learner>{escape(text)}</learner>", jpeg)


def event_turn(
    ctx: TurnContext, event: str, seconds: float | None = None, jpeg: bytes | None = None
) -> UserTurn:
    if event not in EVENT_TYPES:
        raise ValueError(f"unknown event {event!r}")
    extra = f' seconds="{int(seconds)}"' if seconds is not None else ""
    return UserTurn(f'{render_ctx(ctx)}\n<event type="{event}"{extra}/>', jpeg)
