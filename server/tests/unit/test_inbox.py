"""Messages from a device are handled one at a time, whichever road they came by."""

import asyncio
import json

from tutor.main import Inbox, _reader
from tutor.protocol import encode_binary


class Orch:
    in_lesson = True

    def __init__(self):
        self.seen: list[tuple] = []
        self.errors: list[str] = []

    def on_json(self, msg):
        self.seen.append(("json", msg.type))

    def on_binary(self, header, payload, via="socket"):
        self.seen.append(("binary", header["utteranceId"], len(payload), via))

    def send_error(self, exc):
        self.errors.append(exc.code)


class Link:
    def __init__(self):
        self.answers: list[str] = []

    async def accept(self, sdp):
        self.answers.append(sdp)


def frame(uid, payload=b"\x00" * 8):
    return encode_binary(
        {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, payload
    )


async def test_what_comes_by_the_direct_path_is_handled_in_order_and_marked():
    orch = Orch()
    inbox = Inbox(orch, gate=None)
    drain = asyncio.create_task(inbox.drain_direct())
    inbox.direct_text('{"type": "speech.started"}')
    inbox.direct_frame(frame("u1"))
    inbox.direct_text('{"type": "turn.force_end"}')
    await asyncio.sleep(0.01)
    drain.cancel()
    assert orch.seen == [
        ("json", "speech.started"),
        ("binary", "u1", 8, "direct"),
        ("json", "turn.force_end"),
    ]


async def test_the_socket_still_carries_messages_marked_as_such():
    orch = Orch()
    await Inbox(orch, gate=None).handle(None, frame("u2"))
    assert orch.seen == [("binary", "u2", 8, "socket")]


async def test_the_answer_to_the_offer_goes_to_the_link_not_to_the_lesson():
    orch, link = Orch(), Link()
    inbox = Inbox(orch, gate=None)
    inbox.link = link
    await inbox.handle(json.dumps({"type": "rtc.answer", "sdp": "v=0..."}), None)
    assert link.answers == ["v=0..."]
    assert orch.seen == []


async def test_an_answer_nobody_asked_for_is_ignored():
    orch = Orch()
    await Inbox(orch, gate=None).handle(json.dumps({"type": "rtc.answer", "sdp": "v=0"}), None)
    assert orch.seen == [] and orch.errors == []


async def test_a_bad_direct_message_is_reported_and_the_next_one_handled():
    orch = Orch()
    inbox = Inbox(orch, gate=None)
    await inbox.handle("not json", None, via="direct")
    await inbox.handle('{"type": "speech.started"}', None, via="direct")
    assert orch.errors == ["protocol_error"]
    assert orch.seen == [("json", "speech.started")]


async def test_the_reader_uses_the_inbox_it_is_given():
    class Socket:
        def __init__(self):
            self.messages = [{"type": "websocket.receive", "text": '{"type": "speech.started"}'}]

        async def receive(self):
            return self.messages.pop(0) if self.messages else {"type": "websocket.disconnect"}

    orch = Orch()
    await _reader(Socket(), orch, gate=None, inbox=Inbox(orch, gate=None))
    assert orch.seen == [("json", "speech.started")]


class StatefulLink(Link):
    def __init__(self, state):
        super().__init__()
        self.state = state


async def test_a_lesson_that_starts_after_the_direct_path_died_gets_a_fresh_one():
    orch = Orch()
    inbox = Inbox(orch, gate=None)
    invited = []
    inbox.link = StatefulLink("failed")
    inbox.reinvite = lambda: invited.append(True)
    await inbox.handle(json.dumps({"type": "lesson.start"}), None)
    assert invited == [True]
    assert orch.seen == [("json", "lesson.start")]  # and the lesson starts as usual


async def test_a_working_direct_path_is_left_alone_when_a_lesson_starts():
    orch = Orch()
    inbox = Inbox(orch, gate=None)
    invited = []
    inbox.link = StatefulLink("connected")
    inbox.reinvite = lambda: invited.append(True)
    await inbox.handle(json.dumps({"type": "lesson.start"}), None)
    assert invited == []
