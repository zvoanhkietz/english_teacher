from tutor.session.playback import Playback, idle_is_early, segment_played, segment_sent


def _sent(*segments: int, turn: int = 1) -> Playback:
    playback = Playback()
    for segment in segments:
        playback = segment_sent(playback, turn, segment)
    return playback


def test_idle_between_two_sentences_is_early():
    playback = segment_played(_sent(0, 1, 2), 1, 1)
    assert idle_is_early(playback, 1)


def test_idle_after_the_last_sentence_is_real():
    playback = segment_played(_sent(0, 1, 2), 1, 2)
    assert not idle_is_early(playback, 1)


def test_a_device_that_reports_no_segments_is_believed():
    assert not idle_is_early(_sent(0, 1, 2), 1)


def test_a_new_turn_starts_from_nothing():
    playback = segment_played(_sent(0, 1), 1, 0)
    playback = segment_sent(playback, 2, 0)
    assert playback == Playback(turn_id=2, sent=0)
    assert not idle_is_early(playback, 1)  # about the old turn: the reducer drops it anyway


def test_a_late_report_about_an_older_turn_changes_nothing():
    playback = segment_sent(_sent(0, 1), 2, 0)
    assert segment_played(playback, 1, 1) == playback


def test_reports_out_of_order_keep_the_furthest():
    playback = segment_played(segment_played(_sent(0, 1, 2), 1, 2), 1, 0)
    assert playback.played == 2


def test_her_audio_has_had_time_to_play_once_its_length_has_passed():
    from tutor.session.playback import audio_sent, heard_by

    assert heard_by(Playback()) is None  # nothing sent: nothing to wait for
    playback = audio_sent(Playback(), turn_id=3, seconds=2.0, now=100.0)
    playback = audio_sent(playback, turn_id=3, seconds=1.5, now=100.4)
    assert heard_by(playback) == 103.5  # from the first audio, however fast the rest was sent
    # a new turn counts from its own first audio
    assert heard_by(audio_sent(playback, turn_id=4, seconds=1.0, now=200.0)) == 201.0
