"""Lessons whose device dropped wait a while for it (session/parking.py)."""

import asyncio

from tutor.session.parking import ParkedLessons


class Lesson:
    def __init__(self, live=True):
        self.in_lesson = live
        self.closed: list[bool] = []  # one entry per close: was it dropped?


def closer(lesson, fails=False):
    async def close(dropped):
        lesson.closed.append(dropped)
        if fails:
            raise RuntimeError("storage down")

    return close


async def test_a_lesson_taken_back_in_time_is_not_closed():
    parked = ParkedLessons(grace_s=0.05)
    lesson = Lesson()
    parked.park("kiet", lesson, closer(lesson))
    assert parked.take("kiet") is lesson
    await asyncio.sleep(0.08)
    assert lesson.closed == [] and parked.take("kiet") is None


async def test_a_lesson_nobody_comes_back_for_closes_as_dropped():
    parked = ParkedLessons(grace_s=0.02)
    lesson = Lesson()
    parked.park("kiet", lesson, closer(lesson))
    await asyncio.sleep(0.06)
    assert lesson.closed == [True] and parked.take("kiet") is None


async def test_a_new_lesson_of_the_account_closes_the_waiting_one_on_purpose():
    parked = ParkedLessons(grace_s=60)
    lesson = Lesson()
    parked.park("kiet", lesson, closer(lesson))
    await parked.finish("kiet")
    assert lesson.closed == [False] and parked.take("kiet") is None
    await parked.finish("kiet")  # nothing waits: nothing happens
    assert lesson.closed == [False]


async def test_a_lesson_that_ended_while_waiting_cannot_be_taken_back():
    parked = ParkedLessons(grace_s=60)
    lesson = Lesson()
    parked.park("kiet", lesson, closer(lesson))
    lesson.in_lesson = False  # its time ran out meanwhile
    assert parked.take("kiet") is None
    await asyncio.sleep(0)
    assert lesson.closed == [False]


async def test_a_lesson_parked_a_moment_later_is_still_taken_back():
    parked = ParkedLessons(grace_s=60)
    lesson = Lesson()

    async def park_soon():
        await asyncio.sleep(0.1)  # its old socket is being let go
        parked.park("kiet", lesson, closer(lesson))

    task = asyncio.create_task(park_soon())
    assert await parked.take_when_parked("kiet", timeout_s=1.0) is lesson
    await task
    assert await parked.take_when_parked("lan", timeout_s=0.1) is None


async def test_shutdown_closes_every_waiting_lesson_even_when_one_fails():
    parked = ParkedLessons(grace_s=60)
    first, second, other = Lesson(), Lesson(), Lesson()
    parked.park("kiet", first, closer(first))
    parked.park("kiet", second, closer(second, fails=True))  # the older one closes
    parked.park("lan", other, closer(other))
    await asyncio.sleep(0)
    assert first.closed == [True] and len(parked) == 2
    await parked.close_all()
    assert second.closed == [True] and other.closed == [True] and len(parked) == 0


async def test_shutdown_waits_for_an_expiry_already_closing():
    parked = ParkedLessons(grace_s=0.01)
    lesson = Lesson()
    done = asyncio.Event()

    async def slow_close(dropped):
        await asyncio.sleep(0.1)
        lesson.closed.append(dropped)
        done.set()

    parked.park("kiet", lesson, slow_close)
    await asyncio.sleep(0.03)  # expired, closing
    await parked.close_all()
    assert done.is_set() and lesson.closed == [True]
