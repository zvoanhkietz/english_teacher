from dataclasses import replace

from tutor.audio.stt import SttResult
from tutor.llm.vision_policy import VisionBudget
from tutor.protocol import VisionRequest
from tutor.session import effects as fx
from tutor.session import events as ev
from tutor.session.reducer import reduce
from tutor.session.state import SessionState


def run(state, *events):
    effects = []
    for e in events:
        state, out = reduce(state, e)
        effects.extend(out)
    return state, effects


def turns(effects):
    return [e for e in effects if isinstance(e, fx.RunTeacherTurn)]


def stt(text):
    return SttResult(text, "en", 0.9, ())


def listening(state):
    """Finish whatever teacher turn is running so the session is idle and listening."""
    return run(
        state,
        ev.TeacherAudioStarted(state.turn_id),
        ev.TeacherTurnFinished(state.turn_id, False, "x", True),
        ev.PlaybackIdle(state.turn_id),
    )[0]


def learner_says(state, text, uid):
    return run(
        state,
        ev.UtteranceReceived(uid, 1.0, 10.0),
        ev.SttDone(uid, stt(text)),
        ev.TurnScored((uid,), 0.9),
    )


def test_frame_before_lesson_is_kept_and_greeting_gets_photo():
    state, _ = run(SessionState(), ev.FrameReceived(scene_changed=False))
    assert state.has_frame
    state, effects = run(state, ev.LessonStarted(now=0.0))
    greeting = turns(effects)[0]
    assert greeting.attach_image and greeting.ctx.image_attached
    assert state.frames_sent == 1 and state.last_frame_turn == 1


def test_no_photo_without_camera():
    state, effects = run(SessionState(), ev.LessonStarted(now=0.0))
    assert not turns(effects)[0].attach_image


def test_ordinary_turn_text_only_but_look_words_attach():
    state, _ = run(SessionState(), ev.FrameReceived(False), ev.LessonStarted(now=0.0))
    state = listening(state)
    state, effects = learner_says(state, "I like cooking.", "u1")
    assert not turns(effects)[0].attach_image
    state = listening(state)
    state, effects = learner_says(state, "Look at this cup!", "u2")
    assert turns(effects)[0].attach_image
    assert state.frames_sent == 2


def test_scene_change_attaches_only_after_min_gap_then_flag_clears():
    # greeting (turn 1) took a photo; the scene changes right after it
    state, _ = run(SessionState(), ev.FrameReceived(False), ev.LessonStarted(now=0.0))
    state, _ = run(state, ev.FrameReceived(scene_changed=True))
    attached = []
    for i in range(5):  # turns 2..6
        state = listening(state)
        state, effects = learner_says(state, "ok sounds good", f"a{i}")
        attached.append(turns(effects)[0].attach_image)
    assert attached == [False, False, False, False, True]  # 5-turn gap reached at turn 6
    assert not state.frame_scene_changed


def test_budget_cap_per_lesson_and_off_mode():
    state, _ = run(SessionState(), ev.FrameReceived(False), ev.LessonStarted(now=0.0))
    state = replace(listening(state), frames_sent=15)
    _, effects = learner_says(state, "look at this", "u1")
    assert not turns(effects)[0].attach_image
    # a new lesson gets a fresh budget
    state, _ = run(replace(state, lesson_active=False), ev.LessonStarted(now=100.0))
    assert state.frames_sent == 1
    off = replace(SessionState(), vision=VisionBudget(mode="off"), has_frame=True)
    _, effects = run(off, ev.LessonStarted(now=0.0))
    assert not turns(effects)[0].attach_image


def test_look_request_asks_client_and_attaches_next_turn():
    state, _ = run(SessionState(), ev.FrameReceived(False), ev.LessonStarted(now=0.0))
    state, effects = run(state, ev.LookRequested())
    assert fx.SendClient(VisionRequest()) in effects and state.look_requested
    state = listening(state)
    state, effects = learner_says(state, "hmm let me think", "u1")
    assert turns(effects)[0].attach_image and not state.look_requested


def test_camera_line_in_context():
    state, _ = run(
        SessionState(),
        ev.FaceObserved(present=True, looking_at_screen=False, now=0.0),
        ev.LessonStarted(now=0.0),
    )
    _, no_camera = run(SessionState(), ev.LessonStarted(now=0.0))
    assert turns(no_camera)[0].ctx.camera is None
    state = listening(state)
    _, effects = learner_says(state, "hi there teacher", "u1")
    assert turns(effects)[0].ctx.camera == "face present, looking away from screen"


def test_face_left_and_returned_events():
    state, _ = run(SessionState(), ev.FaceObserved(True, True, 0.0), ev.LessonStarted(now=0.0))
    state = listening(state)
    state, effects = run(state, ev.FaceObserved(False, False, 5.0))
    assert fx.StartTimer(fx.FACE_AWAY_TIMER, 5.0) in effects and not turns(effects)
    state, effects = run(state, ev.FaceAwayTimeout(now=10.0))
    assert turns(effects)[0].event == "face_left"
    assert turns(effects)[0].ctx.camera.startswith("no face")
    state, _ = run(state, ev.FaceAwayTimeout(now=11.0))  # reported only once
    state = listening(state)
    state, effects = run(state, ev.FaceObserved(True, True, 20.0))
    assert fx.CancelTimer(fx.FACE_AWAY_TIMER) in effects
    assert turns(effects)[0].event == "face_returned"


def test_short_absence_triggers_nothing():
    state, _ = run(SessionState(), ev.FaceObserved(True, True, 0.0), ev.LessonStarted(now=0.0))
    state = listening(state)
    state, _ = run(state, ev.FaceObserved(False, False, 1.0))
    state, effects = run(state, ev.FaceObserved(True, True, 2.0))
    assert fx.CancelTimer(fx.FACE_AWAY_TIMER) in effects and not turns(effects)


def test_face_away_ignored_while_teacher_busy():
    state, _ = run(SessionState(), ev.FaceObserved(False, False, 0.0), ev.LessonStarted(now=0.0))
    _, effects = run(state, ev.FaceAwayTimeout(now=6.0))  # greeting still running
    assert not turns(effects)


def test_observation_outside_lesson_updates_state_only():
    state, effects = run(SessionState(), ev.FaceObserved(False, False, 0.0))
    assert state.face_present is False and effects == []
