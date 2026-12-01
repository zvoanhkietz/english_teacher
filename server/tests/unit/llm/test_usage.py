"""What a call to Claude used: tokens from a ResultMessage, added up, recorded."""

import pytest

from tutor.learner.sqlite_ai_usage import SqliteAiUsageRepository
from tutor.llm.usage import Usage, usage_from
from tutor.store.db import Database


def test_tokens_are_read_from_the_result_and_odd_values_are_zero():
    raw = {
        "input_tokens": 2,
        "output_tokens": 15,
        "cache_read_input_tokens": 22_080,
        "cache_creation_input_tokens": 25_628,
        "server_tool_use": {"web_search_requests": 0},
    }
    assert usage_from(raw, 0.0054) == Usage(2, 15, 22_080, 25_628, 0.0054)
    assert usage_from(None, -1) == Usage() and usage_from({}, 0).empty
    assert usage_from({"input_tokens": "7", "output_tokens": -3}, 0) == Usage()


def test_usage_adds_up():
    total = Usage(1, 2, 3, 4, 0.5) + Usage(10, 20, 30, 40, 0.25)
    assert total == Usage(11, 22, 33, 44, 0.75) and not total.empty


async def test_a_call_with_nothing_used_is_not_stored_and_a_made_up_purpose_is_refused():
    db = Database(None)
    await db.migrate()
    repo = SqliteAiUsageRepository(db)
    await repo.record("digest", Usage(), "2026-12-01T00:00:00+00:00")
    report = await repo.report("2026-11-01T00:00:00+00:00")
    assert report.counted_since is None and report.system == Usage()
    await repo.record("digest", Usage(5, 6, 0, 0, 0.01), "2026-12-01T00:00:00+00:00")
    report = await repo.report("2026-11-01T00:00:00+00:00")
    assert report.system == Usage(5, 6, 0, 0, 0.01) and report.learners == ()
    assert (await repo.report("2026-12-02T00:00:00+00:00")).system == Usage()  # outside
    with pytest.raises(ValueError):
        await repo.record("lunch", Usage(1, 1, 0, 0, 0.1), "2026-12-01T00:00:00+00:00")
    db.close()
