"""The connection drops mid-lesson and comes back: the lesson waits, then she picks it up."""

from dataclasses import replace

from tutor.session import effects as fx
from tutor.session import events as ev
from tutor.session.reducer import reduce
from tutor.session.state import SessionState, TurnRules


def run(state, *events):
    effects = []
    for e in events:
        state, out = reduce(state, e)
        effects.extend(out)
    return state, effects


def of(effects, kind):
    return [e for e in effects if isinstance(e, kind)]


def listening():
    state, _ = run(
        SessionState(rules=TurnRules()),
        ev.LessonStarted(now=100.0),
        ev.TeacherAudioStarted(1),
        ev.TeacherTurnFinished(1, False, "Hi!", True),
        ev.PlaybackIdle(1),
    )
    assert state.phase == "listening"
    return state


def test_a_lost_connection_stops_the_clock_she_keeps_on_silence():
    state, effects = run(listening(), ev.ConnectionLost(now=120.0))
    assert state.disconnected and state.lesson_active
    assert fx.CancelTimer(fx.SILENCE_TIMER) in effects
    state, effects = run(state, ev.SilenceTimeout(now=135.0))
    assert of(effects, fx.RunTeacherTurn) == []  # no "Are you still there?" into the void


def test_her_reply_in_progress_is_dropped_when_the_connection_goes():
    state, _ = run(listening(), ev.HintRequested(now=110.0))
    turn = state.turn_id
    state, effects = run(state, ev.ConnectionLost(now=111.0))
    assert fx.CancelTeacherTurn(turn) in effects
    assert not state.teacher_busy and state.phase == "listening"


def test_what_the_learner_was_saying_is_dropped_with_the_connection():
    state, _ = run(listening(), ev.UtteranceReceived("u1", 2.0, 110.0))
    state, effects = run(state, ev.ConnectionLost(now=111.0))
    assert state.utterances == ()
    assert fx.DropAudio(("u1",)) in effects


def test_back_again_she_welcomes_them_and_goes_on():
    state, _ = run(listening(), ev.ConnectionLost(now=120.0))
    state, effects = run(state, ev.ConnectionBack(now=150.0, away_s=30.0))
    turn = of(effects, fx.RunTeacherTurn)
    assert len(turn) == 1 and turn[0].event == "reconnected" and turn[0].event_seconds == 30.0
    assert not state.disconnected and state.teacher_busy


def test_a_late_end_of_the_dropped_reply_does_not_disturb_the_new_one():
    state, _ = run(listening(), ev.HintRequested(now=110.0))
    old = state.turn_id
    state, _ = run(state, ev.ConnectionLost(now=111.0), ev.ConnectionBack(now=120.0, away_s=9.0))
    state, effects = run(state, ev.TeacherTurnFinished(old, True, "", False))
    assert state.teacher_busy and effects == []


def test_a_goodbye_cut_by_the_connection_closes_the_lesson():
    state, _ = run(listening(), ev.LessonEndRequested(now=130.0))
    assert state.ending
    state, effects = run(state, ev.ConnectionLost(now=131.0))
    assert not state.lesson_active
    assert of(effects, fx.CloseLlm)


def test_a_word_begun_before_the_drop_does_not_hold_her_welcome_back():
    state, _ = run(listening(), ev.SpeechStarted())
    assert state.speech_open
    state, _ = run(state, ev.ConnectionLost(now=111.0))
    assert not state.speech_open  # else her reply would wait for words that never end


def test_a_recording_that_lands_while_away_is_dropped_not_answered():
    state, _ = run(listening(), ev.ConnectionLost(now=111.0))
    state, effects = run(state, ev.UtteranceReceived("late", 2.0, 112.0))
    assert effects == [fx.DropAudio(("late",))]
    assert state.utterances == () and not state.teacher_busy


def test_a_reply_still_running_is_cancelled_before_the_welcome_back():
    state, _ = run(listening(), ev.ConnectionLost(now=111.0))
    state = replace(state, teacher_busy=True)  # a turn that started just before the drop
    busy = state.turn_id
    state, effects = run(state, ev.ConnectionBack(now=120.0, away_s=9.0))
    assert fx.CancelTeacherTurn(busy) in effects
    assert of(effects, fx.RunTeacherTurn)[0].turn_id == busy + 1


def test_dropped_before_answering_are_you_ready_she_asks_it_again():
    state, _ = run(
        SessionState(rules=TurnRules(ready_check=True)),
        ev.LessonStarted(now=100.0, name="Lan"),
        ev.TeacherAudioStarted(1),
        ev.TeacherTurnFinished(1, False, "Ready?", True),
        ev.PlaybackIdle(1),
    )
    assert state.awaiting_ready
    state, _ = run(state, ev.ConnectionLost(now=105.0))
    state, effects = run(state, ev.ConnectionBack(now=110.0, away_s=5.0))
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.fixed is not None and turn.event == "ready"  # the fixed question, not Claude
    assert state.awaiting_ready


def test_nothing_happens_outside_a_lesson():
    state = SessionState(rules=TurnRules())
    assert run(state, ev.ConnectionLost(now=1.0)) == (state, [])
    assert run(state, ev.ConnectionBack(now=2.0, away_s=1.0)) == (state, [])
