from dataclasses import replace

from tutor.audio.stt import EMPTY, SttResult, Word
from tutor.protocol import StateMsg, TurnPending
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


def stt(text, lang="en", words=()):
    return SttResult(text, lang, 0.9, words)


def started():
    state, _ = run(SessionState(rules=TurnRules()), ev.LessonStarted(now=100.0))
    # greeting finished and played
    state, _ = run(
        state,
        ev.TeacherAudioStarted(1),
        ev.TeacherTurnFinished(1, False, "Hi!", True),
        ev.PlaybackIdle(1),
    )
    return state


def test_events_ignored_before_lesson():
    state, effects = reduce(SessionState(), ev.UtteranceReceived("u1", 1.0, 1.0))
    assert state == SessionState() and effects == ()


def test_lesson_start_starts_llm_and_greeting_turn():
    state, effects = reduce(SessionState(), ev.LessonStarted(now=5.0))
    assert isinstance(effects[0], fx.StartLlm)
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.event == "lesson_start" and turn.turn_id == 1
    assert state.phase == "thinking" and state.teacher_busy


def test_lesson_start_twice_is_noop():
    state, _ = reduce(SessionState(), ev.LessonStarted(now=5.0))
    assert reduce(state, ev.LessonStarted(now=6.0)) == (state, ())


def test_greeting_playback_returns_to_listening_with_silence_timer():
    state = started()
    assert state.phase == "listening" and not state.teacher_busy


def test_utterance_runs_stt_and_scoring():
    state, effects = run(started(), ev.UtteranceReceived("u1", 2.0, 110.0))
    assert of(effects, fx.RunStt)[0].utterance_id == "u1"
    assert of(effects, fx.ScoreTurn)[0].utterance_ids == ("u1",)
    assert fx.CancelTimer(fx.SILENCE_TIMER) in effects


def test_too_short_utterance_dropped():
    state, effects = run(started(), ev.UtteranceReceived("u1", 0.1, 110.0))
    assert state.utterances == () and of(effects, fx.DropAudio)


def test_commit_needs_both_stt_and_score():
    state, effects = run(
        started(), ev.UtteranceReceived("u1", 2.0, 110.0), ev.TurnScored(("u1",), 0.9)
    )
    assert not of(effects, fx.RunTeacherTurn)
    state, effects = run(state, ev.SttDone("u1", stt("I go to market yesterday")))
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.learner_text == "I go to market yesterday"
    assert turn.started_from == 110.0 and turn.turn_id == 2
    assert state.utterances == () and state.phase == "thinking"
    assert of(effects, fx.DropAudio)[0].utterance_ids == ("u1",)


def test_low_score_waits_and_starts_force_timer():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("I want to go home")),
        ev.TurnScored(("u1",), 0.2),
    )
    assert not of(effects, fx.RunTeacherTurn)
    assert fx.SendClient(TurnPending()) in effects
    # a whole sentence under its threshold waits the shorter time (TurnRules.low_score_wait_s)
    assert fx.StartTimer(fx.FORCE_COMMIT_TIMER, state.rules.low_score_wait_s) in effects


def test_learner_continues_then_whole_turn_committed():
    state, _ = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("I want to go to the")),
        ev.TurnScored(("u1",), 0.2),
    )
    state, effects = run(state, ev.UtteranceReceived("u2", 1.5, 113.0))
    assert fx.CancelTimer(fx.FORCE_COMMIT_TIMER) in effects
    assert of(effects, fx.ScoreTurn)[0].utterance_ids == ("u1", "u2")
    state, effects = run(state, ev.TurnScored(("u1",), 0.9))  # stale score ignored
    assert not of(effects, fx.RunTeacherTurn)
    state, effects = run(state, ev.SttDone("u2", stt("beach.")), ev.TurnScored(("u1", "u2"), 0.8))
    assert of(effects, fx.RunTeacherTurn)[0].learner_text == "I want to go to the beach."


def test_force_end_commits_without_score():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("Hello")),
        ev.ForceEnd(),
    )
    assert of(effects, fx.RunTeacherTurn)


def test_force_end_waits_for_stt():
    state, effects = run(started(), ev.UtteranceReceived("u1", 2.0, 110.0), ev.ForceEnd())
    assert not of(effects, fx.RunTeacherTurn)
    state, effects = run(state, ev.SttDone("u1", stt("Hello")))
    assert of(effects, fx.RunTeacherTurn)


def test_force_end_without_speech_is_noop():
    state = started()
    assert reduce(state, ev.ForceEnd()) == (state, ())


def test_empty_transcript_dropped_without_llm_call():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 1.0, 110.0),
        ev.TurnScored(("u1",), 0.9),
        ev.SttDone("u1", EMPTY),
    )
    assert not of(effects, fx.RunTeacherTurn)
    assert state.utterances == ()


def test_unknown_stt_result_ignored():
    state = started()
    assert reduce(state, ev.SttDone("nope", stt("x"))) == (state, ())


def test_unclear_words_and_language_in_context():
    words = (Word("sheet", 0, 1, 0.31), Word("is", 1, 2, 0.99))
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("the sheet is blue", words=words)),
        ev.TurnScored(("u1",), 0.9),
    )
    ctx = of(effects, fx.RunTeacherTurn)[0].ctx
    assert ctx.unclear_words == (("sheet", 0.31),)
    assert ctx.learner_lang == "en"
    assert ctx.elapsed_s == 10.0


def test_stale_teacher_events_ignored():
    state = started()
    assert reduce(state, ev.TeacherTurnFinished(99, False, "x", True)) == (state, ())
    assert reduce(state, ev.PlaybackIdle(99)) == (state, ())
    assert reduce(state, ev.TeacherAudioStarted(99)) == (state, ())


def test_barge_in_cancels_and_records_spoken_text():
    state, _ = run(SessionState(), ev.LessonStarted(now=0.0), ev.TeacherAudioStarted(1))
    state, effects = run(state, ev.BargeIn(1))
    assert fx.CancelTeacherTurn(1) in effects and state.phase == "listening"
    state, effects = run(state, ev.TeacherTurnFinished(1, True, "So you went to the", True))
    assert state.interrupted_after == "So you went to the"
    assert not state.teacher_busy
    state, effects = run(
        state,
        ev.UtteranceReceived("u1", 1.0, 5.0),
        ev.SttDone("u1", stt("Sorry, go on please")),
        ev.TurnScored(("u1",), 0.9),
    )
    assert of(effects, fx.RunTeacherTurn)[0].ctx.interrupted_after == "So you went to the"
    assert state.interrupted_after is None


def test_barge_in_when_listening_ignored():
    state = started()
    assert reduce(state, ev.BargeIn(state.turn_id)) == (state, ())


def test_silence_nudges_at_most_twice():
    state = started()
    state, e1 = run(state, ev.SilenceTimeout(now=120.0))
    assert of(e1, fx.RunTeacherTurn)[0].event == "silence"
    state, _ = run(state, ev.TeacherTurnFinished(state.turn_id, False, "", False))
    state, e2 = run(state, ev.SilenceTimeout(now=130.0))
    state, _ = run(state, ev.TeacherTurnFinished(state.turn_id, False, "", False))
    state, e3 = run(state, ev.SilenceTimeout(now=140.0))
    assert of(e2, fx.RunTeacherTurn) and not of(e3, fx.RunTeacherTurn)


def test_learner_turn_resets_silence_counter():
    state = replace(started(), silence_nudges=2)
    state, _ = run(
        state,
        ev.UtteranceReceived("u1", 1.0, 1.0),
        ev.SttDone("u1", stt("hi there teacher")),
        ev.TurnScored(("u1",), 0.9),
    )
    assert state.silence_nudges == 0 and state.learner_turns == 1


def test_silence_ignored_while_learner_has_pending_speech():
    state, _ = run(started(), ev.UtteranceReceived("u1", 1.0, 1.0))
    assert not of(reduce(state, ev.SilenceTimeout(now=5.0))[1], fx.RunTeacherTurn)


def test_speech_started_cancels_timers():
    _, effects = reduce(started(), ev.SpeechStarted())
    assert fx.CancelTimer(fx.SILENCE_TIMER) in effects


def test_lesson_end_says_goodbye_then_closes():
    state, effects = run(started(), ev.LessonEndRequested(now=200.0))
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.event == "lesson_end" and turn.ctx.elapsed_s == 100.0
    state, effects = run(
        state,
        ev.TeacherAudioStarted(turn.turn_id),
        ev.TeacherTurnFinished(turn.turn_id, False, "Bye", True),
        ev.PlaybackIdle(turn.turn_id),
    )
    assert fx.CloseLlm() in effects
    assert not state.lesson_active and state.phase == "idle"
    assert fx.SendClient(StateMsg(state="idle")) in effects


def test_lesson_end_cancels_running_turn_and_ignores_new_speech():
    state, _ = run(SessionState(), ev.LessonStarted(now=0.0))
    state, effects = run(state, ev.LessonEndRequested(now=10.0))
    assert fx.CancelTeacherTurn(1) in effects
    state, effects = run(state, ev.UtteranceReceived("u9", 2.0, 11.0))
    assert of(effects, fx.DropAudio) and not of(effects, fx.RunStt)
    assert reduce(state, ev.LessonEndRequested(now=12.0)) == (state, ())


def test_stop_pressed_again_closes_without_waiting_for_the_goodbye_to_play():
    # the goodbye was sent but never played (a phone whose audio did not start): no
    # PlaybackIdle comes, and pressing stop again must end the lesson anyway
    state, effects = run(started(), ev.LessonEndRequested(now=200.0))
    turn = of(effects, fx.RunTeacherTurn)[0]
    state, _ = run(
        state,
        ev.TeacherAudioStarted(turn.turn_id),
        ev.TeacherTurnFinished(turn.turn_id, False, "Bye", True),
    )
    assert state.lesson_active and state.ending  # still waiting for the goodbye to be heard
    assert reduce(state, ev.LessonEndRequested(now=201.0)) == (state, ())  # a double tap
    state, effects = run(state, ev.LessonEndRequested(now=205.0))
    assert not state.lesson_active and state.phase == "idle"
    assert fx.CloseLlm() in effects and fx.SendClient(StateMsg(state="idle")) in effects


def test_stop_pressed_again_while_the_goodbye_is_still_written_cancels_it():
    state, effects = run(started(), ev.LessonEndRequested(now=200.0))
    turn = of(effects, fx.RunTeacherTurn)[0]
    state, effects = run(state, ev.LessonEndRequested(now=210.0))
    assert fx.CancelTeacherTurn(turn.turn_id) in effects
    assert not state.lesson_active and state.phase == "idle"


def test_turn_without_audio_returns_to_listening_immediately():
    state, _ = run(SessionState(), ev.LessonStarted(now=0.0))
    state, effects = run(state, ev.TeacherTurnFinished(1, False, "", False))
    assert state.phase == "listening"
    assert fx.StartTimer(fx.SILENCE_TIMER, 10.0) in effects


def test_short_turn_waits_for_more_speech():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 0.6, 110.0),
        ev.SttDone("u1", stt("And")),
        ev.TurnScored(("u1",), 0.95),
    )
    assert not of(effects, fx.RunTeacherTurn)
    # "And" alone is mid-sentence: the longer unfinished wait applies
    assert fx.StartTimer(fx.FORCE_COMMIT_TIMER, 2.5) in effects
    # the learner goes on: one turn with both parts
    state, effects = run(
        state,
        ev.UtteranceReceived("u2", 2.0, 112.0),
        ev.SttDone("u2", stt("I take care of my family.")),
        ev.TurnScored(("u1", "u2"), 0.9),
    )
    assert of(effects, fx.RunTeacherTurn)[0].learner_text == "And I take care of my family."


def test_short_answer_is_committed_when_nothing_follows():
    state, _ = run(
        started(),
        ev.UtteranceReceived("u1", 0.6, 110.0),
        ev.SttDone("u1", stt("Yes.")),
        ev.TurnScored(("u1",), 0.95),
    )
    _, effects = reduce(state, ev.ForceEnd())  # the short-turn timer fired
    assert of(effects, fx.RunTeacherTurn)[0].learner_text == "Yes."


def test_low_score_wait_beats_short_turn_wait():
    _, effects = run(
        started(),
        ev.UtteranceReceived("u1", 0.6, 110.0),
        ev.SttDone("u1", stt("Yes sure")),
        ev.TurnScored(("u1",), 0.2),
    )
    timers = of(effects, fx.StartTimer)
    assert timers[-1] == fx.StartTimer(fx.FORCE_COMMIT_TIMER, 1.2)


def test_learner_keeps_talking_while_teacher_thinks_merges_the_turn():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("This weekend I learn English")),
        ev.TurnScored(("u1",), 0.9),
    )
    first = of(effects, fx.RunTeacherTurn)[0]
    assert state.phase == "thinking"
    state, effects = run(state, ev.UtteranceReceived("u2", 2.0, 111.0))
    assert fx.CancelTeacherTurn(first.turn_id, resend=True) in effects
    assert state.phase == "listening" and not state.teacher_busy
    state, effects = run(
        state,
        ev.TeacherTurnFinished(first.turn_id, True, "", False),  # the cancelled reply ends
        ev.SttDone("u2", stt("and take care of my family.")),
        ev.TurnScored(("u1", "u2"), 0.9),
    )
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.learner_text == "This weekend I learn English and take care of my family."
    assert turn.turn_id == first.turn_id + 1
    assert turn.ctx.interrupted_after is None


def test_real_words_over_the_teacher_stop_her():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("This weekend I learn English")),
        ev.TurnScored(("u1",), 0.9),
    )
    tid = of(effects, fx.RunTeacherTurn)[0].turn_id
    state, _ = run(state, ev.TeacherAudioStarted(tid))
    state, effects = run(state, ev.UtteranceReceived("u2", 1.0, 112.0))
    # utterances reach the reducer only after screening (real words, not echo): barge in
    assert of(effects, fx.CancelTeacherTurn) == [fx.CancelTeacherTurn(tid)]
    assert any(isinstance(e, fx.SendClient) and e.msg.type == "barge.confirm" for e in effects)
    assert [u.utterance_id for u in state.utterances] == ["u2"]


def test_more_words_while_teacher_thinks_merge_into_one_turn():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("This weekend I learn English")),
        ev.TurnScored(("u1",), 0.9),
    )
    tid = of(effects, fx.RunTeacherTurn)[0].turn_id
    state, effects = run(state, ev.SpeechStarted())
    assert not of(effects, fx.CancelTeacherTurn)  # a sound is not yet words
    state, effects = run(state, ev.SpeechEnded(), ev.UtteranceReceived("u2", 2.0, 113.0))
    assert fx.CancelTeacherTurn(tid, resend=True) in effects
    assert state.phase == "listening"
    assert [u.utterance_id for u in state.utterances] == ["u1", "u2"]
    state, effects = run(
        state,
        ev.SttDone("u2", stt("and take care of my son.")),
        ev.TurnScored(("u1", "u2"), 0.9),
    )
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.learner_text == "This weekend I learn English and take care of my son."
    assert turn.ctx.resumed


def test_speech_start_while_teacher_talks_does_not_cancel_here():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("This weekend I learn English")),
        ev.TurnScored(("u1",), 0.9),
    )
    tid = of(effects, fx.RunTeacherTurn)[0].turn_id
    state, _ = run(state, ev.TeacherAudioStarted(tid))
    _, effects = run(state, ev.SpeechStarted())
    assert not of(effects, fx.CancelTeacherTurn)  # only screened words barge in


def test_discarded_noise_resumes_waiting_for_a_pending_turn():
    state, _ = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("I'm a software engineer")),
        ev.TurnScored(("u1",), 0.05),  # sounds unfinished: wait
        ev.SpeechStarted(),  # a sound pauses the wait...
        ev.SpeechEnded(),
    )
    state, effects = run(state, ev.SpeechDiscarded(now=110.5))  # ...but it was only noise
    # waits what is left of force_commit_s since the last real words (1.2 - 0.5 s)
    assert effects == [fx.StartTimer(fx.FORCE_COMMIT_TIMER, 0.7)]
    # much later (noise kept coming): no more waiting than the minimum
    _, late = run(state, ev.SpeechDiscarded(now=125.0))
    assert late == [fx.StartTimer(fx.FORCE_COMMIT_TIMER, 0.3)]
    # a finished sentence that Smart Turn doubts: answered, no "Go on." first
    _, effects = run(state, ev.ForceEnd())
    assert of(effects, fx.RunTeacherTurn)[0].learner_text == "I'm a software engineer"
    assert not of(effects, fx.SpeakCue)


def test_discarded_noise_while_idle_listening_restarts_silence_timer():
    state, _ = run(started(), ev.SpeechStarted(), ev.SpeechEnded())
    _, effects = run(state, ev.SpeechDiscarded())
    assert effects == [fx.StartTimer(fx.SILENCE_TIMER, state.rules.silence_nudge_s)]


def test_discarded_noise_while_teacher_talks_changes_nothing():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("This weekend I learn English")),
        ev.TurnScored(("u1",), 0.9),
    )
    state, _ = run(state, ev.TeacherAudioStarted(of(effects, fx.RunTeacherTurn)[0].turn_id))
    _, effects = run(state, ev.SpeechDiscarded())
    assert effects == []


def test_hint_starts_a_teacher_turn_only_on_the_learners_turn():
    state = started()
    state, effects = run(state, ev.HintRequested(now=120.0))
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.event == "hint" and turn.learner_text is None
    _, effects = run(state, ev.HintRequested(now=121.0))  # teacher already answering
    assert not of(effects, fx.RunTeacherTurn)


def test_discarded_noise_does_not_restart_timers_while_the_learner_talks_again():
    state, _ = run(
        started(),
        ev.SpeechStarted(),
        ev.SpeechEnded(),  # a cough arrives and is screened...
        ev.SpeechStarted(),  # ...while the learner starts a real sentence
    )
    _, effects = run(state, ev.SpeechDiscarded())
    assert effects == []


def test_first_turn_tells_the_teacher_how_she_looks():
    state, effects = run(
        SessionState(rules=TurnRules()), ev.LessonStarted(now=100.0, look="a young witch")
    )
    assert of(effects, fx.RunTeacherTurn)[0].ctx.your_look == "a young witch"
    _, effects = run(started(), ev.HintRequested(now=120.0))
    assert of(effects, fx.RunTeacherTurn)[0].ctx.your_look is None  # only on the first turn


def test_an_event_turn_never_merges_an_already_answered_learner_turn():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("Are you a teacher here?")),
        ev.TurnScored(("u1",), 0.9),
    )
    tid = of(effects, fx.RunTeacherTurn)[0].turn_id
    state, _ = run(
        state,
        ev.TeacherAudioStarted(tid),
        ev.TeacherTurnFinished(tid, False, "Yes!", True),
        ev.PlaybackIdle(tid),
        ev.HintRequested(now=130.0),  # an event turn starts (like face_left or a hint)
    )
    state, _ = run(
        state,
        ev.UtteranceReceived("u2", 1.0, 131.0),
        ev.SttDone("u2", stt("Are you a witch?")),
    )
    _, effects = run(state, ev.TurnScored(("u2",), 0.9))
    assert of(effects, fx.RunTeacherTurn)[0].learner_text == "Are you a witch?"


def test_a_turn_ending_mid_sentence_waits_even_when_smart_turn_says_done():
    from tutor.session.reducer import ends_unfinished

    assert ends_unfinished("I love code and I love")
    assert ends_unfinished("creativity something and bring the")
    assert ends_unfinished("I want to bring the value to the...")
    assert not ends_unfinished("I love code.")
    assert not ends_unfinished("I build e-commerce systems")
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("I love code and I love")),
        ev.TurnScored(("u1",), 0.95),
    )
    assert not of(effects, fx.RunTeacherTurn)
    assert fx.StartTimer(fx.FORCE_COMMIT_TIMER, state.rules.unfinished_wait_s) in effects
    state, effects = run(state, ev.ForceEnd())  # quiet mid-sentence: "Go on." first
    assert of(effects, fx.SpeakCue)
    _, effects = run(state, ev.ForceEnd())  # still nothing: answer what we have, briefly
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.learner_text == "I love code and I love" and turn.ctx.cut_short


def test_low_score_and_mid_sentence_waits_the_longer_time():
    state, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("I have experience in")),
        ev.TurnScored(("u1",), 0.005),
    )
    assert fx.StartTimer(fx.FORCE_COMMIT_TIMER, state.rules.unfinished_wait_s) in effects
    _, effects = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("I work at a bank.")),
        ev.TurnScored(("u1",), 0.005),
    )
    assert fx.StartTimer(fx.FORCE_COMMIT_TIMER, state.rules.low_score_wait_s) in effects


def timed(*times: float) -> tuple:
    from tutor.audio.stt import Word

    return tuple(Word(f"w{i}", t, t + 0.3, 0.9) for i, t in enumerate(times))


def test_a_committed_turn_carries_how_fluently_it_was_spoken():
    state, _ = run(
        started(),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("I want to go to the", words=timed(0.0, 0.35, 0.7, 1.05, 1.4, 1.75))),
        ev.TurnScored(("u1",), 0.2),
    )
    # they pause, then finish the sentence: the second recording starts 1.5 s after the first
    state, _ = run(state, ev.UtteranceReceived("u2", 1.5, 113.0))
    state, effects = run(
        state,
        ev.SttDone("u2", stt("beach in the summer.", words=timed(0.0, 0.35, 0.7, 1.05))),
        ev.TurnScored(("u1", "u2"), 0.8),
    )
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.utterance_ids == ("u1", "u2")
    speech = turn.learner_speech
    assert (speech.words, speech.pauses, speech.runs) == (10, 1, 2)
    assert speech.pause_s == 1.5 and speech.mean_run_words == 5


def test_an_event_turn_has_no_speech_to_measure():
    state, effects = run(SessionState(rules=TurnRules()), ev.LessonStarted(now=100.0))
    greeting = of(effects, fx.RunTeacherTurn)[0]
    assert greeting.learner_speech is None and greeting.utterance_ids == ()


def test_a_whole_sentence_is_trusted_from_a_lower_score_short_and_dangling_ones_are_not():
    # Smart Turn hardly told these learners' finished sentences from paused ones (journals
    # 2026-12-01..03): a whole sentence counts as finished from 0.30, and waits 0.6 s below it
    def scored(text, p):
        return run(
            started(),
            ev.UtteranceReceived("u1", 2.0, 110.0),
            ev.SttDone("u1", stt(text)),
            ev.TurnScored(("u1",), p),
        )

    state, effects = scored("Yesterday I took care of my son.", 0.35)
    assert of(effects, fx.RunTeacherTurn)  # answered at once (it waited 1.2 s before)
    _, effects = scored("Yesterday I took care of my son.", 0.1)
    assert fx.StartTimer(fx.FORCE_COMMIT_TIMER, state.rules.low_score_wait_s) in effects
    _, effects = scored("I like dogs", 0.35)  # three words or fewer: the old rules
    assert not of(effects, fx.RunTeacherTurn)
    assert fx.StartTimer(fx.FORCE_COMMIT_TIMER, state.rules.force_commit_s) in effects
    _, effects = scored("Yesterday I went to the", 0.35)  # dangling: the long wait
    assert fx.StartTimer(fx.FORCE_COMMIT_TIMER, state.rules.unfinished_wait_s) in effects
    old = replace(state.rules, normal_complete_threshold=0.65, low_score_wait_s=1.2)
    _, effects = run(
        replace(started(), rules=old),
        ev.UtteranceReceived("u1", 2.0, 110.0),
        ev.SttDone("u1", stt("Yesterday I took care of my son.")),
        ev.TurnScored(("u1",), 0.35),
    )
    assert fx.StartTimer(fx.FORCE_COMMIT_TIMER, 1.2) in effects  # settings bring the old rules back
