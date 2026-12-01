"""One message that fails to be handled must not end the connection (and the lesson)."""

from tutor.main import _reader


class FakeSocket:
    def __init__(self, messages):
        self._messages = list(messages)

    async def receive(self):
        if not self._messages:
            return {"type": "websocket.disconnect"}
        return self._messages.pop(0)


class FlakyOrch:
    in_lesson = True

    def __init__(self):
        self.handled = []

    def on_json(self, msg):
        if not self.handled:
            self.handled.append("boom")
            raise ValueError("a bug")
        self.handled.append(msg.type)


async def test_a_failing_message_is_skipped_and_the_next_one_handled():
    text = '{"type": "speech.started"}'
    socket = FakeSocket([{"type": "websocket.receive", "text": text}] * 2)
    orch = FlakyOrch()
    await _reader(socket, orch, gate=None)
    assert orch.handled == ["boom", "speech.started"]
