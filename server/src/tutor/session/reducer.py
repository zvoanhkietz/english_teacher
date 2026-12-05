"""Pure turn-taking state machine: reduce(state, event) -> (new_state, effects)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise
from typing import Any

from tutor.audio.speech_stats import SpeechStats, speech_stats
from tutor.llm.fixed_reply import (
    AWAY_GOODBYE,
    EMPTY_LESSON_GOODBYE,
    NOT_READY_GOODBYE,
    READY_NUDGE,
    STILL_THERE,
    TIME_UP_GOODBYE,
    as_spoken,
    ready_question,
)
from tutor.llm.message_builder import TurnContext
from tutor.llm.vision_policy import VisionInputs, should_attach
from tutor.protocol import (
    BargeConfirm,
    LessonWait,
    StateMsg,
    TurnEnd,
    TurnPending,
    VisionRequest,
)
from tutor.session import effects as fx
from tutor.session import events as ev
from tutor.session.patience import cue_text, ends_on_filler, patience, wants_cue, with_pause
from tutor.session.state import Phase, SessionState, Utterance, Waiting

Result = tuple[SessionState, tuple[fx.Effect, ...]]


def reduce(state: SessionState, event: ev.Event) -> Result:
    handler = _HANDLERS.get(type(event))
    if handler is None:
        return state, ()
    if not state.lesson_active and not isinstance(event, _ALWAYS_HANDLED):
        return state, ()
    return handler(state, event)


# ---------- helpers ----------
def _phase(state: SessionState, phase: Phase) -> Result:
    if state.phase == phase:
        return state, ()
    return replace(state, phase=phase), (fx.SendClient(StateMsg(state=phase)),)


def _ctx(state: SessionState, now: float, utterances: tuple[Utterance, ...] = ()) -> TurnContext:
    results = [u.stt for u in utterances if u.stt is not None and not u.stt.is_empty]
    lang = results[-1].language if results else None
    lang_prob = results[-1].language_prob if results else None
    unclear = tuple(
        (w.w, w.p) for r in results for w in r.words if w.p < state.rules.unclear_probability
    )[:5]
    return TurnContext(
        turn=state.turn_id + 1,
        elapsed_s=now - state.started_at,
        learner_lang=lang,
        learner_lang_prob=lang_prob,
        unclear_words=unclear,
        interrupted_after=state.interrupted_after,
        resumed=state.resumed,
        profile=None if state.briefed else state.profile,
        your_look=None if state.briefed else state.look,
        mission=None if state.briefed else state.mission,
        opened=None if state.briefed else state.greeted,
        camera=_camera_line(state),
    )


def _camera_line(state: SessionState) -> str | None:
    if state.face_present is None:
        return None
    if not state.face_present:
        return "no face visible (learner away from the camera)"
    return "face present, " + (
        "looking at screen" if state.looking_at_screen else "looking away from screen"
    )


def _attach_image(
    state: SessionState, turn_id: int, learner_text: str | None, event: str | None
) -> bool:
    since = None if state.last_frame_turn is None else turn_id - state.last_frame_turn
    return should_attach(
        state.vision,
        VisionInputs(
            has_frame=state.has_frame,
            frames_sent=state.frames_sent,
            turns_since_frame=since,
            # her first turn with Claude greets them, also when it answers "I'm ready"
            is_lesson_start=event == "lesson_start" or not state.briefed,
            look_requested=state.look_requested,
            scene_changed=state.frame_scene_changed,
            learner_text=learner_text,
        ),
    )


def _start_teacher_turn(
    state: SessionState,
    now: float,
    *,
    learner_text: str | None = None,
    event: str | None = None,
    event_seconds: float | None = None,
    started_from: float | None = None,
    cut_short: bool = False,
    fixed: str | None = None,
    why: str = "",
) -> Result:
    """Her next turn. With `fixed` words Claude is not asked: no photo, and she is not yet
    told who the learner is (that goes with the first turn Claude answers)."""
    turn_id = state.turn_id + 1
    attach = fixed is None and _attach_image(state, turn_id, learner_text, event)
    ctx = replace(_ctx(state, now, state.utterances), image_attached=attach, cut_short=cut_short)
    seconds, mean_p, speech_started = _speech_stats(state.utterances if learner_text else ())
    effect = fx.RunTeacherTurn(
        turn_id=turn_id,
        ctx=ctx,
        learner_text=learner_text,
        event=event,
        event_seconds=event_seconds,
        started_from=started_from,
        attach_image=attach,
        learner_seconds=seconds,
        learner_mean_p=mean_p,
        learner_started_at=speech_started,
        utterance_ids=tuple(u.utterance_id for u in state.utterances) if learner_text else (),
        learner_speech=_fluency(state.utterances) if learner_text else None,
        fixed=fixed,
        why=why,
    )
    state = replace(
        state,
        turn_id=turn_id,
        teacher_busy=True,
        teacher_had_audio=False,
        teacher_audio_at=None,
        interrupted_after=None,
        resumed=False,
        answering=(),  # set again by _try_commit for a learner turn; events answer nothing
    )
    if attach:
        state = replace(
            state,
            frames_sent=state.frames_sent + 1,
            last_frame_turn=turn_id,
            look_requested=False,
            frame_scene_changed=False,
        )
    shown: tuple[fx.Effect, ...] = ()
    if fixed is None:  # Claude answers: she knows the learner now, and waits for nothing
        state = replace(state, briefed=True, awaiting_ready=False, greeted=None)
        state, shown = _waiting(state, None)
    state, phase_fx = _phase(state, "thinking")
    return state, (
        fx.CancelTimer(fx.SILENCE_TIMER),
        fx.CancelTimer(fx.FORCE_COMMIT_TIMER),
        effect,
        *phase_fx,
        *shown,
    )


def _waiting(state: SessionState, what: Waiting | None) -> Result:
    """Tell the learner's screen what she is waiting for (only when it changes)."""
    if state.waiting == what:
        return state, ()
    return replace(state, waiting=what), (fx.SendClient(LessonWait(what=what)),)


def _nudge_limit(state: SessionState) -> int:
    """How often she asks into the silence: once for "are you ready?", else as the rules say."""
    return 1 if state.awaiting_ready else state.rules.max_silence_nudges


def _silence_wait(state: SessionState) -> float:
    """How long the next silence may last before she does something about it."""
    rules = state.rules
    if rules.leave_after_s is not None and state.silence_nudges >= _nudge_limit(state):
        return rules.leave_after_s  # her last question is out: the wait before she leaves
    if state.awaiting_ready and state.silence_nudges == 0:
        return rules.ready_wait_s
    return rules.silence_nudge_s


def _speech_stats(utts: tuple[Utterance, ...]) -> tuple[float, float | None, float | None]:
    """Seconds spoken, mean word confidence and when the learner started (for the record)."""
    if not utts:
        return 0.0, None, None
    probs = [w.p for u in utts if u.stt is not None for w in u.stt.words]
    mean_p = round(sum(probs) / len(probs), 3) if probs else None
    seconds = round(sum(u.duration_s for u in utts), 2)
    return seconds, mean_p, utts[0].received_at - utts[0].duration_s


def _fluency(utts: tuple[Utterance, ...]) -> SpeechStats | None:
    """Pauses and runs of the turn, from the time of each word and the gaps between recordings."""
    heard = [u for u in utts if u.stt is not None and not u.stt.is_empty]
    if not heard:
        return None
    recordings = [[(w.start, w.end) for w in u.stt.words] for u in heard if u.stt is not None]
    gaps = [
        (after.received_at - after.duration_s) - before.received_at
        for before, after in pairwise(heard)
    ]
    return speech_stats(recordings, gaps)


def _turn_text(utts: tuple[Utterance, ...]) -> str:
    return " ".join(u.stt.text for u in utts if u.stt and not u.stt.is_empty).strip()


# Words a finished sentence almost never ends on (English and Vietnamese): a pause after them is
# the learner searching for the next word ("I love code and I love ... creativity").
DANGLING_WORDS = frozenset(
    (
        "and",
        "or",
        "but",
        "so",
        "because",
        "the",
        "a",
        "an",
        "to",
        "of",
        "in",
        "on",
        "at",
        "for",
        "with",
        "my",
        "your",
        "his",
        "her",
        "their",
        "our",
        "i",
        "we",
        "you",
        "they",
        "he",
        "she",
        "it",
        "is",
        "are",
        "was",
        "were",
        "am",
        "be",
        "have",
        "has",
        "had",
        "do",
        "does",
        "did",
        "can",
        "will",
        "would",
        "than",
        "that",
        "which",
        "who",
        "when",
        "if",
        "very",
        "really",
        "more",
        "love",
        "like",
        "want",
        "và",
        "nhưng",
        "vì",
        "của",
        "là",
        "thì",
        "mà",
        "để",
        "với",
        "cho",
        "những",
        "các",
        "một",
    )
)


def ends_unfinished(text: str) -> bool:
    """'I love code and I love' -> True; 'bring the value to the...' -> True (trailing off);
    'I love code.' -> False (a full stop means finished)."""
    stripped = text.strip()
    if not stripped:
        return False
    # "And two,": a comma (as the transcript writes it) means the sentence goes on
    if stripped.endswith(("...", "…", ",")) or ends_on_filler(stripped):
        return True
    if stripped[-1] in ".?!":
        return False
    last = stripped.split()[-1].strip(",;:-—'\"").lower()
    return last in DANGLING_WORDS


def _is_short(state: SessionState, text: str) -> bool:
    return 0 < len(text.split()) < state.rules.short_turn_words


def _is_whole_sentence(state: SessionState, text: str) -> bool:
    """More than `short_turn_words` words, not dangling ("I went to the"): a whole sentence.
    Three-word turns went on after a low score twice as often (7 in 46), so they keep the
    old rules (journals 2026-12-01..03)."""
    words = len(text.split())
    return words > state.rules.short_turn_words and not ends_unfinished(text)


def _threshold(state: SessionState, text: str) -> float:
    """From this Smart Turn score the turn counts as finished."""
    rules = state.rules
    return (
        rules.normal_complete_threshold
        if _is_whole_sentence(state, text)
        else rules.complete_threshold
    )


MIN_WAIT_S = 0.2


def _wait(state: SessionState, base_s: float, now: float = 0.0) -> fx.StartTimer:
    """Wait for more words: at least `base_s`, longer for a learner who pauses long.

    The wait counts from when their last recording arrived (`now` given): the second or so
    spent recognising its words was silence too, and waiting it again only made her slow
    (median 1.2 s on 6 turns in 10, journals 2026-12-02)."""
    total = patience(state.rules, state.pauses, base_s)
    if now > 0 and state.utterances:
        waited = max(0.0, now - state.utterances[-1].received_at)
        total = max(MIN_WAIT_S, total - waited)
    return fx.StartTimer(fx.FORCE_COMMIT_TIMER, round(total, 2))


def _still_talking(state: SessionState) -> bool:
    """Not their answer yet: they are talking right now, or asked her to wait."""
    return not state.forced and (state.speech_open or state.holding)


def _try_commit(state: SessionState, now: float = 0.0) -> Result:
    utts = state.utterances
    if not utts or any(u.stt is None for u in utts) or _still_talking(state):
        return state, ()
    text = _turn_text(utts)
    if not state.forced and (state.score is None or state.score < _threshold(state, text)):
        return state, ()
    if not state.forced and ends_unfinished(text):
        return state, (_wait(state, state.rules.unfinished_wait_s, now),)
    if not state.forced and _is_short(state, text):
        # "And", "So I": probably a pause mid-thought. Commit only if nothing follows soon.
        return state, (_wait(state, state.rules.short_turn_wait_s, now),)
    ids = tuple(u.utterance_id for u in utts)
    last_at = utts[-1].received_at
    if not text:
        cleared = replace(state, utterances=(), score=None, forced=False)
        return cleared, (fx.DropAudio(ids), fx.CancelTimer(fx.FORCE_COMMIT_TIMER))
    # answered after "Go on." and more silence: they stopped mid-thought
    cut_short = state.cued
    committed = replace(
        state, learner_turns=state.learner_turns + 1, silence_nudges=0, cued=False, holding=False
    )
    committed, effects = _start_teacher_turn(
        committed, last_at, learner_text=text, started_from=last_at, cut_short=cut_short
    )
    return (
        replace(committed, utterances=(), score=None, forced=False, answering=utts),
        (fx.DropAudio(ids), *effects),
    )


def _back_to_listening(state: SessionState) -> Result:
    state = replace(state, teacher_busy=False)
    if state.ending:
        state = replace(state, lesson_active=False, ending=False)
        state, phase_fx = _phase(state, "idle")
        return state, (fx.CloseLlm(), fx.CancelTimer(fx.SILENCE_TIMER), *phase_fx)
    state, phase_fx = _phase(state, "listening")
    if state.holding:
        return state, phase_fx
    return state, (*phase_fx, fx.StartTimer(fx.SILENCE_TIMER, _silence_wait(state)))


# ---------- handlers ----------
def _lesson_started(state: SessionState, e: ev.LessonStarted) -> Result:
    if state.lesson_active:
        return state, ()
    fresh = SessionState(
        rules=state.rules,
        lesson_active=True,
        started_at=e.now,
        profile=e.profile if e.profile is not None else state.profile,
        mission=e.mission,
        short_answers=e.short_answers,
        look=e.look,
        vision=state.vision,
        has_frame=state.has_frame,
        frame_scene_changed=state.frame_scene_changed,
        face_present=state.face_present,
        looking_at_screen=state.looking_at_screen,
    )
    if not state.rules.ready_check:
        fresh, effects = _start_teacher_turn(fresh, e.now, event="lesson_start")
        return fresh, (fx.StartLlm(), *effects)
    # fixed words first: Claude is asked nothing until somebody answers
    question = ready_question(e.name)
    fresh = replace(fresh, awaiting_ready=True, greeted=question)
    fresh, effects = _start_teacher_turn(
        fresh, e.now, event="ready", fixed=as_spoken(question), why="ready"
    )
    fresh, shown = _waiting(fresh, "ready")
    return fresh, (fx.StartLlm(), *effects, *shown)


# stop pressed again this long after the first press: end now, without the goodbye being heard
# (on a phone whose audio never started the goodbye never finishes playing)
END_AGAIN_AFTER_S = 3.0


def _lesson_end(state: SessionState, e: ev.LessonEndRequested) -> Result:
    if state.disconnected:
        return _close_now(state)  # ended while they were away (time limit): nobody hears it
    if state.ending:
        if e.now - state.ending_since < END_AGAIN_AFTER_S:
            return state, ()  # a double tap
        cancel_goodbye: tuple[fx.Effect, ...] = (
            (fx.CancelTeacherTurn(state.turn_id),) if state.teacher_busy else ()
        )
        state, effects = _back_to_listening(state)
        return state, (*cancel_goodbye, *effects)
    cancel: tuple[fx.Effect, ...] = (
        (fx.CancelTeacherTurn(state.turn_id),) if state.teacher_busy else ()
    )
    ids = tuple(u.utterance_id for u in state.utterances)
    state = replace(
        state,
        ending=True,
        ending_since=e.now,
        utterances=(),
        score=None,
        forced=False,
        holding=False,
        cued=False,
    )
    # nobody spoke: nothing to recap, so the goodbye is fixed words (Claude is not asked)
    nobody = state.learner_turns == 0
    state, effects = _start_teacher_turn(
        state,
        e.now,
        event="lesson_end",
        fixed=EMPTY_LESSON_GOODBYE if nobody else None,
        why="nobody spoke" if nobody else "",
    )
    return state, (*cancel, fx.DropAudio(ids), *effects)


def _leave(state: SessionState, now: float, words: str, why: str) -> Result:
    """Nobody answers: she says goodbye in fixed words and the lesson closes once they have
    played, as if stop had been pressed."""
    ids = tuple(u.utterance_id for u in state.utterances)
    state = replace(
        state,
        ending=True,
        ending_since=now,
        utterances=(),
        score=None,
        forced=False,
        holding=False,
        cued=False,
    )
    state, effects = _start_teacher_turn(state, now, event="lesson_end", fixed=words, why=why)
    state, shown = _waiting(state, "bye")
    return state, (fx.DropAudio(ids), *effects, *shown)


def _teacher_said_goodbye(state: SessionState, e: ev.TeacherSaidGoodbye) -> Result:
    """Her reply was the goodbye: from here the lesson only waits for it to be heard."""
    if not state.lesson_active or state.ending or e.turn_id != state.turn_id:
        return state, ()
    ids = tuple(u.utterance_id for u in state.utterances)
    state = replace(
        state,
        ending=True,
        ending_since=e.now,
        utterances=(),
        score=None,
        forced=False,
        holding=False,
        cued=False,
    )
    return state, (
        fx.DropAudio(ids),
        fx.CancelTimer(fx.FORCE_COMMIT_TIMER),
        fx.CancelTimer(fx.SILENCE_TIMER),
    )


def _utterance(state: SessionState, e: ev.UtteranceReceived) -> Result:
    # ending, or still being checked when the device dropped: nobody is there to answer
    if state.ending or state.disconnected:
        return state, (fx.DropAudio((e.utterance_id,)),)
    if e.duration_s < state.rules.min_utterance_s:
        return state, (fx.DropAudio((e.utterance_id,)),)
    effects: list[fx.Effect] = []
    state = _note_pause(state, e)
    if _still_thinking_about(state) or _yielding_to(state, e):
        # The learner kept talking before the teacher said anything, or just as she began:
        # drop that reply and treat everything as one turn, instead of answering half a sentence.
        if state.phase == "speaking":
            effects.append(fx.SendClient(BargeConfirm(turn_id=state.turn_id)))
        effects.append(fx.CancelTeacherTurn(state.turn_id, resend=True))
        state = replace(state, utterances=state.answering, teacher_busy=False, resumed=True)
        state, phase_fx = _phase(state, "listening")
        effects.extend(phase_fx)
    elif _talking_over_teacher(state):
        # Real words (already screened for noise and echo) while the teacher talks: she stops.
        effects.append(fx.SendClient(BargeConfirm(turn_id=state.turn_id)))
        if state.teacher_busy:
            effects.append(fx.CancelTeacherTurn(state.turn_id))
        state = replace(state, teacher_busy=False)
    utts = (*state.utterances, Utterance(e.utterance_id, e.duration_s, e.now))
    # speaking again ends a "wait" and makes a new "Go on." possible after the next pause
    state = replace(state, utterances=utts, score=None, answering=(), holding=False, cued=False)
    ids = tuple(u.utterance_id for u in utts)
    effects += [
        fx.CancelTimer(fx.SILENCE_TIMER),
        fx.CancelTimer(fx.FORCE_COMMIT_TIMER),
        fx.RunStt(e.utterance_id),
        fx.ScoreTurn(ids),
    ]
    if not state.teacher_busy:
        state, phase_fx = _phase(state, "listening")
        effects.extend(phase_fx)
    return state, tuple(effects)


def _note_pause(state: SessionState, e: ev.UtteranceReceived) -> SessionState:
    """A silence inside the learner's turn: how long they pause to think."""
    resuming = _still_thinking_about(state) or _yielding_to(state, e)
    before = state.utterances or (state.answering if resuming else ())
    if not before:
        return state
    gap = e.now - e.duration_s - before[-1].received_at
    return replace(state, pauses=with_pause(state.pauses, gap))


def _yielding_to(state: SessionState, e: ev.UtteranceReceived) -> bool:
    """Her reply to their last words has only just begun to be heard, and they started talking
    again: they had not finished. She stops and answers the whole message."""
    if not state.answering or state.phase != "speaking" or state.teacher_audio_at is None:
        return False
    if not state.teacher_busy:  # her reply is already complete (and recorded): a barge-in
        return False
    started = e.now - e.duration_s
    return started - state.teacher_audio_at < state.rules.yield_window_s


def _talking_over_teacher(state: SessionState) -> bool:
    if state.phase == "speaking":
        return True
    return state.teacher_busy and not _still_thinking_about(state)


def _still_thinking_about(state: SessionState) -> bool:
    return (
        bool(state.answering)
        and state.teacher_busy
        and not state.teacher_had_audio
        and state.phase == "thinking"
    )


def _stt_done(state: SessionState, e: ev.SttDone) -> Result:
    utts = tuple(
        replace(u, stt=e.result) if u.utterance_id == e.utterance_id else u
        for u in state.utterances
    )
    if utts == state.utterances:
        return state, ()
    return _try_commit(replace(state, utterances=utts), e.now)


def _scored(state: SessionState, e: ev.TurnScored) -> Result:
    current = tuple(u.utterance_id for u in state.utterances)
    if e.utterance_ids != current:
        return state, ()  # learner kept talking; a newer score is coming
    state = replace(state, score=e.probability)
    committed, effects = _try_commit(state, e.now)
    text = _turn_text(committed.utterances)
    if committed.utterances and e.probability < _threshold(state, text):
        others = tuple(x for x in effects if not isinstance(x, fx.StartTimer))
        if _still_talking(committed):
            return committed, (*others, fx.SendClient(TurnPending()))
        # "I have experience in": mid-sentence, give them time to find the next word
        if ends_unfinished(text):
            base = state.rules.unfinished_wait_s
        elif _is_whole_sentence(state, text):
            base = state.rules.low_score_wait_s  # see TurnRules.normal_complete_threshold
        else:
            base = state.rules.force_commit_s
        return committed, (*others, fx.SendClient(TurnPending()), _wait(committed, base, e.now))
    return committed, effects


def _force_end(state: SessionState, e: ev.ForceEnd) -> Result:
    if not state.utterances:
        return replace(state, holding=False) if e.by_learner else state, ()
    if e.by_learner:  # "I'm done": answer now, whatever it looks like
        return _try_commit(replace(state, forced=True, holding=False, cued=False))
    if state.speech_open or state.holding:
        return state, ()  # a timer from before they started talking again (or asked to wait)
    if any(u.stt is None for u in state.utterances):
        return replace(state, forced=True), ()  # answered as soon as the words are known
    unfinished = ends_unfinished(_turn_text(state.utterances))
    if wants_cue(state, unfinished):
        # quiet in the middle of a sentence: a short "Go on." and a little more time
        return replace(state, cued=True), (
            fx.SpeakCue(cue_text(state.turn_id)),
            fx.StartTimer(fx.FORCE_COMMIT_TIMER, state.rules.cue_wait_s),
        )
    return _try_commit(replace(state, forced=True))


def _speech_started(state: SessionState, _: ev.SpeechStarted) -> Result:
    # Only pause the timers: a sound is not yet words. The reply being prepared is cancelled
    # only when a screened utterance arrives (see _utterance).
    state = replace(state, speech_open=True)
    return state, (
        fx.CancelTimer(fx.SILENCE_TIMER),
        fx.CancelTimer(fx.FORCE_COMMIT_TIMER),
        fx.StartTimer(fx.SPEECH_TIMER, state.rules.speech_open_max_s),
    )


def _speech_ended(state: SessionState, _: ev.SpeechEnded) -> Result:
    return replace(state, speech_open=False), (fx.CancelTimer(fx.SPEECH_TIMER),)


def _speech_stale(state: SessionState, e: ev.SpeechStale) -> Result:
    """The speech that started never arrived (a phone stopped the microphone): carry on as if
    it had been noise, so that a turn waiting for it is answered and silence is noticed."""
    if not state.speech_open:
        return state, ()
    state = replace(state, speech_open=False)
    committed, effects = _try_commit(state)
    if effects:
        return committed, effects
    return _speech_discarded(committed, ev.SpeechDiscarded(now=e.now))


def _speech_discarded(state: SessionState, e: ev.SpeechDiscarded) -> Result:
    # speech.started paused the timers; that sound was not words, so resume waiting
    # (unless the learner has already started talking again).
    if not state.lesson_active or state.ending or state.speech_open or state.holding:
        return state, ()
    if state.utterances:
        # Wait at most force_commit_s after the learner's last real words: a child playing or
        # a noisy room must not keep pushing the reply back.
        waited = max(0.0, e.now - state.utterances[-1].received_at)
        left = max(0.3, min(state.rules.short_turn_wait_s, state.rules.force_commit_s - waited))
        return state, (fx.StartTimer(fx.FORCE_COMMIT_TIMER, round(left, 2)),)
    if state.phase == "listening" and not state.teacher_busy:
        return state, (fx.StartTimer(fx.SILENCE_TIMER, _silence_wait(state)),)
    return state, ()


def _audio_started(state: SessionState, e: ev.TeacherAudioStarted) -> Result:
    if e.turn_id != state.turn_id or not state.teacher_busy:
        return state, ()
    return _phase(replace(state, teacher_had_audio=True, teacher_audio_at=e.now), "speaking")


def _teacher_finished(state: SessionState, e: ev.TeacherTurnFinished) -> Result:
    if e.turn_id != state.turn_id:
        return state, ()
    end_msg = fx.SendClient(TurnEnd(turn_id=e.turn_id, interrupted=e.interrupted))
    if e.interrupted:
        spoken = e.spoken_text.strip() or None
        state = replace(state, interrupted_after=spoken, teacher_busy=False)
        if state.utterances:
            return state, (end_msg,)
        state, effects = _back_to_listening(state)
        return state, (end_msg, *effects)
    if e.had_audio:
        return replace(state, teacher_busy=False), (end_msg,)  # wait for PlaybackIdle
    state, effects = _back_to_listening(state)
    return state, (end_msg, *effects)


def _playback_idle(state: SessionState, e: ev.PlaybackIdle) -> Result:
    if e.turn_id != state.turn_id or state.teacher_busy or state.phase != "speaking":
        return state, ()
    return _back_to_listening(state)


def _barge_in(state: SessionState, e: ev.BargeIn) -> Result:
    if e.turn_id != state.turn_id or state.phase not in ("thinking", "speaking"):
        return state, ()
    if state.ending:
        return state, ()
    state, phase_fx = _phase(state, "listening")
    return state, (fx.CancelTeacherTurn(e.turn_id), *phase_fx)


def _hint(state: SessionState, e: ev.HintRequested) -> Result:
    # Only when it is the learner's turn: not while the teacher talks or a turn is in progress.
    if (
        not state.lesson_active
        or state.ending
        or state.teacher_busy
        or state.utterances
        or state.phase != "listening"
    ):
        return state, ()
    # pressed instead of answering "are you ready?": they are there, so she begins
    event = "lesson_start" if state.awaiting_ready else "hint"
    return _start_teacher_turn(replace(state, silence_nudges=0), e.now, event=event)


def _hold(state: SessionState, e: ev.HoldChanged) -> Result:
    """ "Wait, I'm thinking": no reply and no nudge until they speak, release or say done."""
    if state.ending or state.teacher_busy or state.holding == e.on:
        return state, ()
    if e.on:
        state = replace(state, holding=True)
        return state, (fx.CancelTimer(fx.FORCE_COMMIT_TIMER), fx.CancelTimer(fx.SILENCE_TIMER))
    state = replace(state, holding=False)
    if state.utterances:
        committed, effects = _try_commit(state)
        if committed.utterances and not any(isinstance(x, fx.StartTimer) for x in effects):
            return committed, (*effects, _wait(committed, state.rules.force_commit_s))
        return committed, effects
    return state, (fx.StartTimer(fx.SILENCE_TIMER, _silence_wait(state)),)


def _practice(state: SessionState, e: ev.PracticeChanged) -> Result:
    return replace(state, practicing=e.on), ()


def _silence(state: SessionState, e: ev.SilenceTimeout) -> Result:
    """Nobody speaks. First she helps (Claude: a simpler question), then she asks whether they
    are still there (fixed words), and after one more wait she says goodbye and the lesson
    closes. Before anybody has answered "are you ready?" it is all fixed words."""
    if (
        state.holding
        or state.disconnected
        or state.phase != "listening"
        or state.utterances
        or state.teacher_busy
    ):
        return state, ()
    leaves = state.rules.leave_after_s is not None
    if state.silence_nudges >= _nudge_limit(state):
        if not leaves:
            return state, ()
        if state.awaiting_ready:
            return _leave(state, e.now, NOT_READY_GOODBYE, "not ready")
        return _leave(state, e.now, AWAY_GOODBYE, "away")
    asked = state.silence_nudges + 1
    state = replace(state, silence_nudges=asked)
    seconds = state.rules.silence_nudge_s
    if state.awaiting_ready:
        return _start_teacher_turn(
            state, e.now, event="silence", event_seconds=seconds, fixed=READY_NUDGE, why="ready"
        )
    if leaves and asked == _nudge_limit(state) and asked > 1:
        state, effects = _start_teacher_turn(
            state, e.now, event="silence", event_seconds=seconds, fixed=STILL_THERE, why="silent"
        )
        state, shown = _waiting(state, "answer")
        return state, (*effects, *shown)
    return _start_teacher_turn(state, e.now, event="silence", event_seconds=seconds)


def _time_up(state: SessionState, e: ev.TimeUp) -> Result:
    """The free talk's time is up: she says goodbye in fixed words once nobody is talking and
    she has finished her turn (the orchestrator asks again each second until she can)."""
    if state.disconnected:
        return _close_now(state)  # the time ran out while they were away: no goodbye to hear
    if not _idle_for_event(state) or state.holding:
        return state, ()
    return _leave(state, e.now, TIME_UP_GOODBYE, "time up")


def _camera_off(state: SessionState, _: ev.CameraOff) -> Result:
    # no photo and no face observation: the teacher must not describe a stale view
    return (
        replace(state, has_frame=False, frame_scene_changed=False, face_present=None),
        (),
    )


def _frame(state: SessionState, e: ev.FrameReceived) -> Result:
    changed = state.frame_scene_changed or e.scene_changed
    return replace(state, has_frame=True, frame_scene_changed=changed), ()


def _idle_for_event(state: SessionState) -> bool:
    return (
        state.lesson_active
        and not state.ending
        and state.phase == "listening"
        and not state.teacher_busy
        and not state.utterances
    )


def _face(state: SessionState, e: ev.FaceObserved) -> Result:
    was_present = state.face_present
    state = replace(state, face_present=e.present, looking_at_screen=e.looking_at_screen)
    if not state.lesson_active or was_present == e.present:
        return state, ()
    if not e.present:
        return state, (fx.StartTimer(fx.FACE_AWAY_TIMER, state.rules.face_away_s),)
    effects: tuple[fx.Effect, ...] = (fx.CancelTimer(fx.FACE_AWAY_TIMER),)
    if state.face_left_reported:
        state = replace(state, face_left_reported=False)
        if _idle_for_event(state) and not state.awaiting_ready:
            state, turn = _start_teacher_turn(state, e.now, event="face_returned")
            return state, (*effects, *turn)
    return state, effects


def _face_away(state: SessionState, e: ev.FaceAwayTimeout) -> Result:
    if state.disconnected:
        return state, ()
    if state.face_present is not False or state.face_left_reported or not _idle_for_event(state):
        return state, ()
    if state.awaiting_ready:  # she has not begun: the question "are you ready?" covers it
        return state, ()
    state = replace(state, face_left_reported=True)
    return _start_teacher_turn(state, e.now, event="face_left")


def _look(state: SessionState, _: ev.LookRequested) -> Result:
    return replace(state, look_requested=True), (fx.SendClient(VisionRequest()),)


# timers that would make her speak or commit a turn while nobody hears her
_PAUSED_TIMERS = (fx.SILENCE_TIMER, fx.FORCE_COMMIT_TIMER, fx.FACE_AWAY_TIMER, fx.SPEECH_TIMER)


def _close_now(state: SessionState) -> Result:
    """End the lesson at once, without a goodbye nobody would hear."""
    cancel: tuple[fx.Effect, ...] = (
        (fx.CancelTeacherTurn(state.turn_id),) if state.teacher_busy else ()
    )
    state, effects = _back_to_listening(replace(state, ending=True, utterances=()))
    return state, (*cancel, *effects)


def _connection_lost(state: SessionState, e: ev.ConnectionLost) -> Result:
    """The device dropped: her reply in progress and what they were saying are lost with it;
    she says nothing until they are back. A goodbye cut off this way closes the lesson."""
    if state.disconnected:
        return state, ()
    ids = tuple(u.utterance_id for u in state.utterances)
    drop: tuple[fx.Effect, ...] = (fx.DropAudio(ids),) if ids else ()
    if state.ending:
        state, effects = _close_now(state)
        return state, (*drop, *effects)
    busy = state.teacher_busy or state.phase in ("thinking", "speaking")
    cancel: tuple[fx.Effect, ...] = (fx.CancelTeacherTurn(state.turn_id),) if busy else ()
    state = replace(
        state,
        disconnected=True,
        utterances=(),
        score=None,
        forced=False,
        holding=False,
        cued=False,
        teacher_busy=False,
        answering=(),
        speech_open=False,  # words begun before the drop never end: they must not hold her
    )
    state, phase_fx = _phase(state, "listening")
    timers = tuple(fx.CancelTimer(name) for name in _PAUSED_TIMERS)
    return state, (*cancel, *drop, *timers, *phase_fx)


def _connection_back(state: SessionState, e: ev.ConnectionBack) -> Result:
    """They are back: she welcomes them in a few words and goes on where they were."""
    if not state.disconnected:
        return state, ()
    # a reply that began just before the drop is not heard twice beside the welcome back
    cancel: tuple[fx.Effect, ...] = (
        (fx.CancelTeacherTurn(state.turn_id),) if state.teacher_busy else ()
    )
    state = replace(state, disconnected=False, silence_nudges=0, teacher_busy=False)
    if state.awaiting_ready and state.greeted:
        # Claude is asked nothing until somebody answers "are you ready?": ask it again
        state, turn = _start_teacher_turn(
            state, e.now, event="ready", fixed=as_spoken(state.greeted), why="ready"
        )
        return state, (*cancel, *turn)
    state, turn = _start_teacher_turn(state, e.now, event="reconnected", event_seconds=e.away_s)
    return state, (*cancel, *turn)


_ALWAYS_HANDLED = (ev.LessonStarted, ev.FrameReceived, ev.FaceObserved)

_HANDLERS: dict[type[Any], Callable[[SessionState, Any], Result]] = {
    ev.LessonStarted: _lesson_started,
    ev.LessonEndRequested: _lesson_end,
    ev.TeacherSaidGoodbye: _teacher_said_goodbye,
    ev.UtteranceReceived: _utterance,
    ev.SttDone: _stt_done,
    ev.TurnScored: _scored,
    ev.ForceEnd: _force_end,
    ev.SpeechStarted: _speech_started,
    ev.SpeechDiscarded: _speech_discarded,
    ev.SpeechEnded: _speech_ended,
    ev.SpeechStale: _speech_stale,
    ev.HintRequested: _hint,
    ev.CameraOff: _camera_off,
    ev.TeacherAudioStarted: _audio_started,
    ev.TeacherTurnFinished: _teacher_finished,
    ev.PlaybackIdle: _playback_idle,
    ev.BargeIn: _barge_in,
    ev.SilenceTimeout: _silence,
    ev.TimeUp: _time_up,
    ev.HoldChanged: _hold,
    ev.PracticeChanged: _practice,
    ev.FrameReceived: _frame,
    ev.FaceObserved: _face,
    ev.FaceAwayTimeout: _face_away,
    ev.LookRequested: _look,
    ev.ConnectionLost: _connection_lost,
    ev.ConnectionBack: _connection_back,
}
