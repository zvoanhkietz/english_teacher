"""Pure builders for the per-turn message sent to the teacher."""

from __future__ import annotations

from dataclasses import dataclass

from tutor.llm.base import UserTurn

EVENT_TYPES = (
    "lesson_start",
    "silence",
    "lesson_end",
    "face_left",
    "face_returned",
    "hint",
    "reconnected",
)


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
    # the learner went quiet mid-sentence and stayed quiet after "Go on.": help, do not teach
    cut_short: bool = False
    your_look: str | None = None
    mission: str | None = None
    profile: str | None = None
    fluency: str | None = None
    camera: str | None = None
    image_attached: bool = False
    # her fixed opening words, already heard by the learner (session/reducer.py ready check)
    opened: str | None = None
    # the app's count of the mission's rounds and its score (learner/mission_progress.py)
    progress: str | None = None
    # how to talk to this learner, when their level asks for more than the prompt's level
    # rules (learner/criteria.py beginner_talk); first turn only
    how: str | None = None
    # how long the lesson still has before the app ends it (None: no limit)
    time_left_s: float | None = None


def escape(text: str) -> str:
    """Learner speech must never be able to open or close a tag."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_elapsed(seconds: float) -> str:
    total = max(0, int(seconds))
    return f"{total // 60:02d}:{total % 60:02d}"


def render_ctx(ctx: TurnContext) -> str:
    lines = [f"turn: {ctx.turn} | elapsed: {format_elapsed(ctx.elapsed_s)}"]
    if ctx.time_left_s is not None:
        lines[0] += f" | time_left: {format_elapsed(ctx.time_left_s)}"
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
            "resumed: the learner kept talking before your reply was done; that reply was"
            " dropped (interrupted_after, if present, is what they heard of it). This is their"
            " whole message: answer it once."
        )
    if ctx.cut_short:
        lines.append(
            "cut_short: they stopped in the middle of their sentence and stayed quiet (searching"
            " for a word). Reply in at most 8 words, in English: help them finish (echo their last"
            " words as a question, or offer the word they may need). No correction, no new"
            " question, no <vi>."
        )
    if ctx.opened:
        lines.append(
            f'opened: you have already said "{escape(ctx.opened)}" and what follows is their'
            " answer. Do not say hello again and do not ask again whether they are ready:"
            " welcome them in a few words, then begin the lesson as for lesson_start."
        )
    if ctx.your_look:
        lines.append(f"your_look: {escape(ctx.your_look)}")
    if ctx.profile:
        lines.append(f"learner_profile: {escape(ctx.profile)}")
    if ctx.how:
        lines.append(f"for_this_learner: {escape(ctx.how)}")
    if ctx.mission:
        lines.append(f"mission: {escape(ctx.mission)}")
    if ctx.progress:
        lines.append(f"mission_progress: {escape(ctx.progress)}")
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
