def test_the_weekly_summary_is_asked_for_as_short_points():
    # one paragraph full of brackets was hard to read on the admin page (owner, 2026-12-04)
    from tutor.learner.feedback_service import DIGEST_SYSTEM

    assert "one per line" in DIGEST_SYSTEM and 'starting with "- "' in DIGEST_SYSTEM
    assert "no star tallies" in DIGEST_SYSTEM
