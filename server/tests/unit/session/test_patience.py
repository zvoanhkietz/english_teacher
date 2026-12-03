"""Letting a learner finish: waits that grow with how they pause, "Go on." instead of an answer
to half a sentence, stopping when they carry on, a short helping reply, and "wait" (pure)."""

from tutor.audio.stt import SttResult
from tutor.llm.message_builder import TurnContext, render_ctx
from tutor.protocol import BargeConfirm
from tutor.session import effects as fx
from tutor.session import events as ev
from tutor.session.patience import ends_on_filler, patience, usual_pause, with_pause
from tutor.session.reducer import ends_unfinished, reduce
from tutor.session.state import SessionState, TurnRules

RULES = TurnRules()


def run(state, *events):
    effects = []
    for e in events:
        state, out = reduce(state, e)
        effects.extend(out)
    return state, effects


def of(effects, kind):
    return [e for e in effects if isinstance(e, kind)]


def stt(text):
    return SttResult(text, "en", 0.9, ())


def started(**more):
    state, _ = run(SessionState(rules=RULES), ev.LessonStarted(now=100.0, **more))
    state, _ = run(
        state,
        ev.TeacherAudioStarted(1, 100.5),
        ev.TeacherTurnFinished(1, False, "Hi!", True),
        ev.PlaybackIdle(1),
    )
    return state


def said(state, uid, text, at, score, seconds=2.0):
    return run(
        state,
        ev.UtteranceReceived(uid, seconds, at),
        ev.SttDone(uid, stt(text)),
        ev.TurnScored((*(u.utterance_id for u in state.utterances), uid), score),
    )


def force_wait(effects):
    return [e.seconds for e in of(effects, fx.StartTimer) if e.name == fx.FORCE_COMMIT_TIMER]


# ---------- 1. the wait follows the learner's own pauses ----------
def test_the_wait_grows_with_the_pauses_this_learner_makes():
    assert usual_pause((1.0, 2.0)) is None  # too little to tell
    pauses = with_pause(with_pause(with_pause((), 1.5), 1.8), 1.6)
    assert with_pause(pauses, 30.0) == pauses and with_pause(pauses, -1.0) == pauses
    assert patience(RULES, (), 1.2) == 1.2
    assert patience(RULES, pauses, 1.2) == 2.2  # 1.8 usual + 0.4
    assert patience(RULES, (5.0, 6.0, 7.0), 1.2) == RULES.max_wait_s
    assert patience(RULES, (0.2, 0.3, 0.4), 1.2) == 1.2  # never shorter than before


def test_pauses_inside_a_turn_are_learned_and_used():
    state = started()
    for i, at in enumerate((110.0, 115.0, 120.0)):
        # each part starts 3 s after the previous one arrived
        state, _ = said(state, f"u{i}", "I think", at, 0.05, seconds=2.0)
    assert len(state.pauses) == 2
    state, effects = said(state, "u9", "and then", 125.0, 0.05)
    assert state.pauses[-1] == 3.0
    assert force_wait(effects) == [RULES.max_wait_s]  # 3 s pauses: capped


def test_hesitation_sounds_mean_unfinished():
    assert ends_on_filler("I have, um") and ends_on_filler("Tôi thì ờ")
    assert ends_unfinished("My favourite food is uh...") and ends_unfinished("I like, hmm")
    assert not ends_unfinished("I like pho.")
    assert ends_unfinished("And two,")


def test_no_answer_while_the_learner_is_talking_again():
    """A wait started by a late score must not answer over words being spoken."""
    state = started()
    state, _ = run(state, ev.UtteranceReceived("u1", 2.0, 110.0), ev.SttDone("u1", stt("I am")))
    state, _ = run(state, ev.SpeechStarted())  # they carry on before the score comes in
    state, effects = run(state, ev.TurnScored(("u1",), 0.05))
    assert not force_wait(effects) and not of(effects, fx.RunTeacherTurn)
    state, effects = run(state, ev.ForceEnd())  # a timer from before
    assert not of(effects, fx.RunTeacherTurn) and not of(effects, fx.SpeakCue)
    state, _ = run(state, ev.SpeechEnded())
    state, effects = said(state, "u2", "a teacher.", 114.0, 0.95)
    assert of(effects, fx.RunTeacherTurn)[0].learner_text == "I am a teacher."


# ---------- 2. "Go on." instead of an answer to half a sentence ----------
def test_quiet_mid_sentence_gets_a_cue_then_a_short_helping_reply():
    state, _ = said(started(), "u1", "I have experience in", 110.0, 0.01)
    state, effects = run(state, ev.ForceEnd())
    assert of(effects, fx.SpeakCue) and force_wait(effects) == [RULES.cue_wait_s]
    assert not of(effects, fx.RunTeacherTurn)
    state, effects = run(state, ev.ForceEnd())  # no second cue for the same pause
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.ctx.cut_short and not of(effects, fx.SpeakCue)
    assert "cut_short" in render_ctx(turn.ctx) and "at most 8 words" in render_ctx(turn.ctx)
    assert "cut_short" not in render_ctx(TurnContext(turn=1, elapsed_s=0))


def test_carrying_on_after_the_cue_is_a_normal_turn():
    state, _ = said(started(), "u1", "I have experience in", 110.0, 0.01)
    state, _ = run(state, ev.ForceEnd())
    state, effects = said(state, "u2", "Python and Go.", 113.0, 0.95)
    turn = of(effects, fx.RunTeacherTurn)[0]
    assert turn.learner_text == "I have experience in Python and Go." and not turn.ctx.cut_short


def test_a_finished_sentence_gets_no_cue_however_unsure_smart_turn_is():
    for score in (0.5, 0.006):  # Smart Turn scores long learner sentences very low too
        state, first = said(started(), "u1", "I deployed them on AWS.", 110.0, score)
        _, then = run(state, ev.ForceEnd())  # 0.5 is already enough for a whole sentence
        effects = (*first, *then)
        assert of(effects, fx.RunTeacherTurn) and not of(effects, fx.SpeakCue)


def test_one_word_games_get_no_cue():
    state, _ = said(started(short_answers=True), "u1", "Pillow", 110.0, 0.05)
    _, effects = run(state, ev.ForceEnd())
    assert of(effects, fx.RunTeacherTurn) and not of(effects, fx.SpeakCue)


# ---------- 3. she stops when they carry on just as she starts ----------
def answered(state):
    state, effects = said(state, "u1", "I like dogs.", 110.0, 0.95)
    tid = of(effects, fx.RunTeacherTurn)[0].turn_id
    return run(state, ev.TeacherAudioStarted(tid, 112.0))[0], tid


def test_carrying_on_as_she_starts_merges_into_one_turn():
    state, tid = answered(started())
    # starts talking 0.5 s into her reply
    state, effects = run(state, ev.UtteranceReceived("u2", 1.5, 114.0))
    assert fx.CancelTeacherTurn(tid, resend=True) in effects
    assert fx.SendClient(BargeConfirm(turn_id=tid)) in effects
    assert [u.utterance_id for u in state.utterances] == ["u1", "u2"] and state.resumed


def test_talking_later_in_her_reply_is_a_normal_interruption():
    state, tid = answered(started())
    state, effects = run(state, ev.UtteranceReceived("u2", 1.5, 117.0))  # 3.5 s in
    assert fx.CancelTeacherTurn(tid) in effects
    assert [u.utterance_id for u in state.utterances] == ["u2"]


# ---------- 5. "wait, I'm thinking" ----------
def test_holding_stops_every_timer_until_they_speak_or_release():
    state, _ = said(started(), "u1", "My job is", 110.0, 0.01)
    state, effects = run(state, ev.HoldChanged(True, 111.0))
    assert fx.CancelTimer(fx.FORCE_COMMIT_TIMER) in effects
    state, effects = run(state, ev.ForceEnd(), ev.SilenceTimeout(now=130.0))
    assert not effects
    state, effects = run(state, ev.HoldChanged(False, 140.0))
    assert not state.holding and force_wait(effects)


def test_speaking_ends_the_hold_and_done_answers_now():
    state, _ = run(started(), ev.HoldChanged(True, 105.0))
    assert run(state, ev.SilenceTimeout(now=120.0))[1] == []
    state, _ = said(state, "u1", "I am a nurse.", 110.0, 0.95)
    assert not state.holding
    state, _ = said(started(), "u1", "My job is", 110.0, 0.01)
    state, _ = run(state, ev.HoldChanged(True, 111.0))
    _, effects = run(state, ev.ForceEnd(by_learner=True))
    assert of(effects, fx.RunTeacherTurn)[0].learner_text == "My job is"


def test_hold_is_ignored_while_she_is_answering():
    state, effects = said(started(), "u1", "I like dogs.", 110.0, 0.95)
    assert of(effects, fx.RunTeacherTurn)
    state, effects = run(state, ev.HoldChanged(True, 111.0))
    assert not state.holding and not effects


# ---------- a microphone that stops mid-word never freezes the lesson ----------
def test_speech_that_never_arrives_stops_being_waited_for():
    state = started()
    state, _ = run(
        state, ev.UtteranceReceived("u1", 2.0, 110.0), ev.SttDone("u1", stt("I am fine, thanks."))
    )
    state, effects = run(state, ev.SpeechStarted())  # then the phone suspends the microphone
    assert fx.StartTimer(fx.SPEECH_TIMER, RULES.speech_open_max_s) in effects
    state, effects = run(state, ev.TurnScored(("u1",), 0.95))
    assert not of(effects, fx.RunTeacherTurn)  # still waiting for that speech
    state, effects = run(state, ev.SpeechStale(now=127.0))
    assert of(effects, fx.RunTeacherTurn)[0].learner_text == "I am fine, thanks."


def test_silence_is_noticed_again_after_a_lost_speech():
    state, _ = run(started(), ev.SpeechStarted())
    state, effects = run(state, ev.SpeechStale(now=120.0))
    assert effects == [fx.StartTimer(fx.SILENCE_TIMER, RULES.silence_nudge_s)]
    assert run(state, ev.SpeechStale(now=121.0))[1] == []  # only once
    _, effects = run(started(), ev.SpeechStarted(), ev.SpeechEnded())
    assert fx.CancelTimer(fx.SPEECH_TIMER) in effects


def test_saying_the_sentence_she_gave_gets_no_cue():
    state, _ = run(started(), ev.PracticeChanged(True))
    state, _ = said(state, "u1", "security and", 110.0, 0.008)  # the word she asked for
    _, effects = run(state, ev.ForceEnd())
    assert of(effects, fx.RunTeacherTurn) and not of(effects, fx.SpeakCue)
    state, _ = run(state, ev.PracticeChanged(False))
    _, effects = run(state, ev.ForceEnd())
    assert of(effects, fx.SpeakCue)  # outside practice: "Go on." as before


# ---------- the wait counts from when the recording arrived ----------
def test_time_spent_recognising_the_words_counts_as_waiting():
    state = started()
    state, _ = run(state, ev.UtteranceReceived("u1", 2.0, 110.0))
    state, _ = run(state, ev.SttDone("u1", stt("I work in a bank."), 110.25))
    # unsure score 0.3 s after the recording arrived: a whole sentence waits 0.6 s in all
    state, effects = run(state, ev.TurnScored(("u1",), 0.05, 110.3))
    assert force_wait(effects) == [round(RULES.low_score_wait_s - 0.3, 2)]
    # recognition slower than the whole wait: a short pause, never an instant answer
    state, _ = run(started(), ev.UtteranceReceived("u1", 2.0, 110.0))
    state, _ = run(state, ev.SttDone("u1", stt("I work in a bank."), 112.0))
    _, effects = run(state, ev.TurnScored(("u1",), 0.05, 112.1))
    assert force_wait(effects) == [0.2]
    # a sentence that stops in the middle keeps its longer wait, counted the same way
    state, _ = run(started(), ev.UtteranceReceived("u1", 2.0, 110.0))
    state, _ = run(state, ev.SttDone("u1", stt("I work in a"), 110.8))
    _, effects = run(state, ev.TurnScored(("u1",), 0.9, 110.9))
    assert force_wait(effects)[-1] == round(RULES.unfinished_wait_s - 0.9, 2)
