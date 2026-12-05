"""Lessons whose device dropped wait a while for it (session/parking.py)."""

import asyncio

from tutor.session.parking import ParkedLessons


class Lesson:
    def __init__(self, live=True):
        self.in_lesson = live
        self.closed = 0


def closer(lesson):
    async def close():
        lesson.closed += 1

    return close


async def test_a_lesson_taken_back_in_time_is_not_closed():
    parked = ParkedLessons(grace_s=0.05)
    lesson = Lesson()
    parked.park("kiet", lesson, closer(lesson))
    assert parked.take("kiet") is lesson
    await asyncio.sleep(0.08)
    assert lesson.closed == 0 and parked.take("kiet") is None


async def test_a_lesson_nobody_comes_back_for_closes_after_the_grace():
    parked = ParkedLessons(grace_s=0.02)
    lesson = Lesson()
    parked.park("kiet", lesson, closer(lesson))
    await asyncio.sleep(0.06)
    assert lesson.closed == 1 and parked.take("kiet") is None


async def test_a_fresh_page_closes_the_waiting_lesson_at_once():
    parked = ParkedLessons(grace_s=60)
    lesson = Lesson()
    parked.park("kiet", lesson, closer(lesson))
    await parked.finish("kiet")
    assert lesson.closed == 1 and parked.take("kiet") is None
    await parked.finish("kiet")  # nothing waits: nothing happens
    assert lesson.closed == 1


async def test_a_lesson_that_ended_while_waiting_cannot_be_taken_back():
    parked = ParkedLessons(grace_s=60)
    lesson = Lesson()
    parked.park("kiet", lesson, closer(lesson))
    lesson.in_lesson = False  # its time ran out meanwhile
    assert parked.take("kiet") is None
    await asyncio.sleep(0)
    assert lesson.closed == 1


async def test_one_waiting_lesson_per_account_and_all_close_at_shutdown():
    parked = ParkedLessons(grace_s=60)
    first, second, other = Lesson(), Lesson(), Lesson()
    parked.park("kiet", first, closer(first))
    parked.park("kiet", second, closer(second))  # the older one closes
    parked.park("lan", other, closer(other))
    await asyncio.sleep(0)
    assert first.closed == 1 and len(parked) == 2
    await parked.close_all()
    assert second.closed == 1 and other.closed == 1 and len(parked) == 0
