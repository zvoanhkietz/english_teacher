"""Accounts: who owns a profile, and the live-lesson rule."""

from tutor.api.accounts import Account, owns
from tutor.learner.models import Profile
from tutor.session.live import LiveLessons


def profile(owner=None):
    return Profile("p", "Kiet", "adult", "t", owner_email=owner)


def test_a_profile_belongs_to_its_account_and_old_ones_to_the_owner():
    lan = Account("lan@x.com", local=False)
    assert owns(lan, profile("lan@x.com"), None)
    assert owns(lan, profile("LAN@x.com"), None)
    assert not owns(lan, profile("minh@x.com"), None)
    assert not owns(lan, profile(None), None)  # made before accounts: the owner's
    assert owns(Account("kiet@x.com", False), profile(None), "kiet@x.com")
    assert owns(Account(None, local=True), profile("lan@x.com"), None)  # the Mac sees all
    mac_with_owner = Account("kiet@x.com", local=True)
    assert owns(mac_with_owner, profile(None), "kiet@x.com")
    assert not owns(mac_with_owner, profile("lan@x.com"), "kiet@x.com")


class Conn:
    def __init__(self, live=False):
        self.in_lesson = live


def test_one_live_lesson_per_account_and_a_few_on_the_mac():
    live = LiveLessons(limit=2)
    mac, phone, other, third = Conn(True), Conn(), Conn(), Conn()
    live.join("kiet", mac)
    live.join("kiet", phone)
    live.join("lan", other)
    assert live.refusal("kiet", phone) == "lesson_busy"
    assert live.refusal("kiet", mac) is None  # its own lesson
    assert live.refusal("lan", other) is None
    other.in_lesson = True
    live.join("minh", third)
    assert live.refusal("minh", third) == "server_busy"
    live.leave(mac)
    assert live.refusal("kiet", phone) is None


class Learning:
    """A connection in a lesson for one profile (what the orchestrator reports)."""

    def __init__(self, profile, since, live=True):
        self.in_lesson = live
        self.live_profile = (profile, since) if profile else None


def test_who_is_learning_now_for_the_admin_page():
    live = LiveLessons(limit=3)
    live.join("lan", Learning("p-lan", "2026-12-03T08:00:00+00:00"))
    live.join("lan", Learning("p-lan", "2026-12-03T07:50:00+00:00", live=False))  # ended there
    live.join("minh", Learning("p-minh", "2026-12-03T08:05:00+00:00"))
    live.join("kiet", Learning(None, "2026-12-03T08:06:00+00:00"))  # no profile: not listed
    live.join("old", Conn(True))  # a connection that does not say whose lesson it is
    assert live.learning_now() == {
        "p-lan": "2026-12-03T08:00:00+00:00",
        "p-minh": "2026-12-03T08:05:00+00:00",
    }


def test_how_many_lessons_go_on_now():
    live = LiveLessons(limit=3)
    assert live.lessons_now() == 0
    live.join("lan", Conn(True))
    live.join("minh", Conn(False))  # connected, between lessons
    live.join("kiet", Conn(True))
    assert live.lessons_now() == 2
