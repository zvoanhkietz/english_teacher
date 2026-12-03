"""Before a lesson costs anything Emma asks whether the learner is there, and a lesson nobody
answers in closes by itself."""

from dataclasses import replace

from tutor.audio.stt import SttResult
from tutor.llm.fixed_reply import (
    AWAY_GOODBYE,
    EMPTY_LESSON_GOODBYE,
    NOT_READY_GOODBYE,
    READY_NUDGE,
    STILL_THERE,
    TIME_UP_GOODBYE,
    ready_question,
)
from tutor.protocol import LessonWait, StateMsg
from tutor.session import effects as fx
from tutor.session import events as ev
from tutor.session.reducer import reduce
from tutor.session.state import SessionState, TurnRules

RULES = TurnRules(ready_check=True, ready_wait_s=15.0, leave_after_s=30.0)


def run(state, *events):
    effects = []
    for e in events:
        state, out = reduce(state, e)
        effects.extend(out)
    return state, effects


def of(effects, kind):
    return [e for e in effects if isinstance(e, kind)]


def shown(effects):
    return [e.msg.what for e in of(effects, fx.SendClient) if isinstance(e.msg, LessonWait)]


def played(state):
    """Her current turn was said and heard to the end."""
    return run(
        state,
        ev.TeacherAudioStarted(state.turn_id),
        ev.TeacherTurnFinished(state.turn_id, False, "…", True),
        ev.PlaybackIdle(state.turn_id),
    )


def says(state, text, uid="u1"):
    return run(
        state,
        ev.UtteranceReceived(uid, 1.0, 1.0),
        ev.SttDone(uid, SttResult(text, "en", 0.9, ())),
        ev.TurnScored((uid,), 0.9),
    )


def opened(name="Helen", **state):
    start = SessionState(rules=RULES, **state)
    return run(start, ev.LessonStarted(now=0.0, name=name, profile="name: Helen | child"))


def asked():
    """The question "are you ready?" has played; nobody has answered yet."""
    state, _ = opened()
    state, effects = played(state)
    return state, effects


def in_lesson():
    """They answered, and her first real reply has played."""
    state, _ = asked()
    state, _ = says(state, "Yes, I am ready.")
    state, _ = played(state)
    return state


# ---------- the opening ----------
def test_she_opens_with_fixed_words_and_claude_is_asked_nothing():
    state, effects = opened(has_frame=True)
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.fixed is not None and "Hi Helen! Are you ready to start?" in turn.fixed
    assert (turn.event, turn.why, turn.attach_image) == ("ready", "ready", False)
    assert isinstance(effects[0], fx.StartLlm) and shown(effects) == ["ready"]
    assert state.awaiting_ready and not state.briefed and state.frames_sent == 0


def test_a_learner_without_a_name_is_greeted_plainly():
    assert ready_question(None) == "Hi! Are you ready to start?"
    assert ready_question("  Minh   Anh ") == "Hi Minh Anh! Are you ready to start?"
    assert len(ready_question("x" * 200)) < 60


def test_she_waits_longer_for_the_first_answer_than_for_a_later_one():
    _, effects = asked()
    assert fx.StartTimer(fx.SILENCE_TIMER, RULES.ready_wait_s) in effects


def test_their_answer_starts_the_lesson_with_everything_claude_needs():
    state, _ = asked()
    state = replace(state, has_frame=True)
    state, effects = says(state, "Yes, I am ready.")
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.fixed is None and turn.learner_text == "Yes, I am ready."
    assert turn.ctx.profile == "name: Helen | child"
    assert turn.ctx.opened == "Hi Helen! Are you ready to start?"
    assert turn.attach_image  # her first look at them, as at any lesson start
    assert shown(effects) == [None]
    assert state.briefed and not state.awaiting_ready and state.learner_turns == 1


def test_later_turns_carry_neither_the_profile_nor_her_opening_words():
    state, effects = says(in_lesson(), "I like dogs.", "u2")
    ctx = of(effects, fx.RunTeacherTurn)[0].ctx
    assert ctx.profile is None and ctx.opened is None and ctx.mission is None


def test_the_hint_button_counts_as_being_there():
    state, _ = asked()
    state, effects = run(state, ev.HintRequested(now=5.0))
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.event == "lesson_start" and turn.fixed is None and state.briefed


def test_a_face_coming_or_going_asks_nothing_of_claude_before_the_lesson_began():
    state, _ = asked()
    state, effects = run(
        replace(state, face_present=True),
        ev.FaceObserved(False, False, 5.0),
        ev.FaceAwayTimeout(now=11.0),
        ev.FaceObserved(True, True, 12.0),
    )
    assert not of(effects, fx.RunTeacherTurn)


# ---------- nobody answers the opening ----------
def test_nobody_answers_she_asks_once_more_then_says_goodbye_and_the_lesson_closes():
    state, _ = asked()
    state, first = run(state, ev.SilenceTimeout(now=20.0))
    nudge = of(first, fx.RunTeacherTurn)[0]
    assert (nudge.fixed, nudge.event) == (READY_NUDGE, "silence")

    state, after = played(state)
    assert fx.StartTimer(fx.SILENCE_TIMER, RULES.leave_after_s) in after

    state, second = run(state, ev.SilenceTimeout(now=55.0))
    bye = of(second, fx.RunTeacherTurn)[0]
    assert (bye.fixed, bye.event, bye.why) == (NOT_READY_GOODBYE, "lesson_end", "not ready")
    assert state.ending and shown(second) == ["bye"]

    state, closed = played(state)
    assert of(closed, fx.CloseLlm) and not state.lesson_active
    assert fx.SendClient(StateMsg(state="idle")) in closed


def test_an_answer_after_she_asked_again_still_starts_the_lesson():
    state, _ = asked()
    state, _ = run(state, ev.SilenceTimeout(now=20.0))
    state, _ = played(state)
    state, effects = says(state, "Sorry, I am here.")
    assert of(effects, fx.RunTeacherTurn)[0].fixed is None
    assert state.silence_nudges == 0 and not state.ending


# ---------- silence in the middle of a lesson ----------
def test_silence_in_a_lesson_claude_helps_then_she_asks_then_she_leaves():
    state = in_lesson()
    state, first = run(state, ev.SilenceTimeout(now=40.0))
    help_ = of(first, fx.RunTeacherTurn)[0]
    assert help_.fixed is None and help_.event == "silence"  # a simpler question, from Claude

    state, after = played(state)
    assert fx.StartTimer(fx.SILENCE_TIMER, RULES.silence_nudge_s) in after
    state, second = run(state, ev.SilenceTimeout(now=55.0))
    assert of(second, fx.RunTeacherTurn)[0].fixed == STILL_THERE and shown(second) == ["answer"]

    state, after = played(state)
    assert fx.StartTimer(fx.SILENCE_TIMER, RULES.leave_after_s) in after
    state, third = run(state, ev.SilenceTimeout(now=90.0))
    bye = of(third, fx.RunTeacherTurn)[0]
    assert (bye.fixed, bye.event, bye.why) == (AWAY_GOODBYE, "lesson_end", "away")
    assert state.ending and shown(third) == ["bye"]


def test_speaking_again_after_are_you_still_there_carries_on():
    state = in_lesson()
    for now in (40.0, 55.0):
        state, _ = run(state, ev.SilenceTimeout(now=now))
        state, _ = played(state)
    state, effects = says(state, "Sorry, I was thinking.", "u2")
    assert of(effects, fx.RunTeacherTurn)[0].fixed is None and shown(effects) == [None]
    assert state.silence_nudges == 0 and not state.ending


def test_waiting_on_purpose_is_not_leaving():
    state = in_lesson()
    state, _ = run(state, ev.HoldChanged(True, 30.0))
    state, effects = run(state, ev.SilenceTimeout(now=200.0))
    assert not of(effects, fx.RunTeacherTurn) and not state.ending


def test_without_the_rule_a_silent_lesson_stays_open():
    rules = TurnRules(ready_check=False, leave_after_s=None)
    state, effects = run(SessionState(rules=rules), ev.LessonStarted(now=0.0))
    assert of(effects, fx.RunTeacherTurn)[0].event == "lesson_start"
    state, _ = played(state)
    for now in (20.0, 40.0):
        state, _ = run(state, ev.SilenceTimeout(now=now))
        state, _ = played(state)
    state, effects = run(state, ev.SilenceTimeout(now=60.0))
    assert not of(effects, fx.RunTeacherTurn) and not state.ending


# ---------- stop pressed ----------
def test_stop_before_anyone_spoke_gets_a_fixed_goodbye():
    state, _ = asked()
    state, effects = run(state, ev.LessonEndRequested(now=8.0))
    bye = of(effects, fx.RunTeacherTurn)[0]
    assert (bye.fixed, bye.event, bye.why) == (EMPTY_LESSON_GOODBYE, "lesson_end", "nobody spoke")


def test_stop_after_talking_gets_claudes_goodbye():
    state, effects = run(in_lesson(), ev.LessonEndRequested(now=60.0))
    assert of(effects, fx.RunTeacherTurn)[0].fixed is None


# ---------- a free talk whose time is up ----------
def test_when_the_chat_time_is_up_she_waits_for_a_quiet_moment_then_says_goodbye():
    state = in_lesson()
    talking, _ = run(state, ev.UtteranceReceived("u9", 1.0, 1.0))
    talking, waited = run(talking, ev.TimeUp(now=900.0))
    assert waited == [] and not talking.ending  # the learner is speaking: not now

    state, effects = run(state, ev.TimeUp(now=901.0))
    bye = of(effects, fx.RunTeacherTurn)[0]
    assert (bye.fixed, bye.event, bye.why) == (TIME_UP_GOODBYE, "lesson_end", "time up")
    assert state.ending and shown(effects) == ["bye"]
    state, again = run(state, ev.TimeUp(now=902.0))
    assert again == []  # once
    state, closed = played(state)
    assert not state.lesson_active
