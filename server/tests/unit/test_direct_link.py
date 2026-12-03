"""What the device sends can come straight to this Mac (a WebRTC data channel)."""

import asyncio
import struct

import pytest
from aiortc import RTCPeerConnection, RTCSessionDescription

from tutor.direct_link import (
    CHANNEL,
    MAX_BUFFERED_BYTES,
    MAX_FRAME_BYTES,
    PIECE_BYTES,
    DirectLink,
    DownRoad,
    Reassembler,
    candidate_kinds,
    private_or_relay,
)
from tutor.errors import ProtocolError


def piece(frame_id: int, last: bool, body: bytes) -> bytes:
    return struct.pack("<II", frame_id, int(last)) + body


def test_a_frame_sent_in_pieces_comes_back_whole():
    pieces = Reassembler()
    assert pieces.add(piece(1, False, b"abc")) is None
    assert pieces.add(piece(1, False, b"def")) is None
    assert pieces.add(piece(1, True, b"g")) == b"abcdefg"


def test_a_frame_in_one_piece_and_the_next_one_after_it():
    pieces = Reassembler()
    assert pieces.add(piece(7, True, b"one")) == b"one"
    assert pieces.add(piece(8, True, b"two")) == b"two"


def test_an_abandoned_frame_does_not_leak_into_the_next():
    pieces = Reassembler()
    pieces.add(piece(1, False, b"lost"))
    assert pieces.add(piece(2, True, b"kept")) == b"kept"


def test_bad_pieces_are_refused():
    with pytest.raises(ProtocolError):
        Reassembler().add(b"\x01\x02")
    pieces = Reassembler()
    half = b"x" * (MAX_FRAME_BYTES // 2 + 1)
    pieces.add(piece(1, False, half))
    with pytest.raises(ProtocolError, match="too large"):
        pieces.add(piece(1, False, half))
    # and it starts clean afterwards
    assert pieces.add(piece(2, True, b"ok")) == b"ok"


async def test_a_device_that_answers_the_offer_sends_straight_to_this_side():
    texts: list[str] = []
    frames: list[bytes] = []
    link = DirectLink(texts.append, frames.append)  # no address servers: local addresses only
    device = RTCPeerConnection()
    opened: asyncio.Future = asyncio.get_running_loop().create_future()

    @device.on("datachannel")
    def on_channel(channel):
        assert channel.label == CHANNEL
        if channel.readyState == "open":
            opened.set_result(channel)
        else:
            channel.on("open", lambda: opened.set_result(channel))

    try:
        offer = await link.offer()
        assert "webrtc-datachannel" in offer
        await device.setRemoteDescription(RTCSessionDescription(sdp=offer, type="offer"))
        await device.setLocalDescription(await device.createAnswer())
        await link.accept(device.localDescription.sdp)
        channel = await asyncio.wait_for(opened, timeout=15)
        channel.send('{"type":"speech.started"}')
        channel.send(piece(1, False, b"hello "))
        channel.send(piece(1, True, b"world"))
        async with asyncio.timeout(5):
            while not frames:
                await asyncio.sleep(0.02)
        assert texts == ['{"type":"speech.started"}']
        assert frames == [b"hello world"]
        assert link.state == "connected"
    finally:
        await device.close()
        await link.close()


async def test_a_malformed_answer_only_costs_the_direct_path():
    link = DirectLink(lambda _t: None, lambda _f: None)
    try:
        await link.offer()
        with pytest.raises(ProtocolError):
            await link.accept("this is not a session description")
    finally:
        await link.close()


# ---------- her audio down the direct path ----------
class FakeChannel:
    def __init__(self, state="open", buffered=0, fail=False):
        self.readyState = state
        self.bufferedAmount = buffered
        self.fail = fail
        self.sent: list[bytes] = []

    def send(self, data: bytes) -> None:
        if self.fail:
            raise RuntimeError("closing")
        self.sent.append(data)


def link_with(channel: FakeChannel) -> DirectLink:
    link = DirectLink(lambda _t: None, lambda _f: None)
    link._channel = channel  # the channel aiortc would have opened
    return link


async def test_a_frame_goes_down_in_pieces_the_device_puts_back_together():
    channel = FakeChannel()
    link = link_with(channel)
    frame = bytes(range(256)) * 200  # 51 200 bytes: four pieces
    assert link.send_frame(frame) is True
    assert link.send_frame(b"small") is True
    pieces = Reassembler()
    whole = [f for f in (pieces.add(p) for p in channel.sent) if f is not None]
    assert whole == [frame, b"small"]
    assert len(channel.sent) == 5 and all(len(p) <= PIECE_BYTES + 8 for p in channel.sent)
    await link.close()


async def test_nothing_goes_down_a_path_not_open_busy_or_closing():
    for channel in (FakeChannel(state="connecting"), FakeChannel(buffered=MAX_BUFFERED_BYTES + 1)):
        link = link_with(channel)
        assert link.send_frame(b"x") is False and channel.sent == []
        await link.close()
    broken = link_with(FakeChannel(fail=True))
    assert broken.send_frame(b"x") is False  # the socket's copy still arrives
    await broken.close()
    closed = link_with(FakeChannel())
    await closed.close()
    assert closed.send_frame(b"x") is False


async def test_the_second_road_is_skipped_while_too_many_lessons_go_on():
    channel = FakeChannel()
    link = link_with(channel)
    allowed = True
    road = DownRoad(lambda: link, lambda: allowed)
    road.send(b"one")
    allowed = False  # a second lesson started: the socket alone, as before
    road.send(b"two")
    assert (road.sent, road.skipped) == (1, 1)
    nowhere = DownRoad(lambda: None, lambda: True)
    nowhere.send(b"x")  # no direct path: nothing to do, nothing counted
    assert (nowhere.sent, nowhere.skipped) == (0, 0)
    await link.close()


def test_the_kinds_of_address_an_offer_holds():
    sdp = "\r\n".join(
        [
            "v=0",
            "a=candidate:1 1 udp 2130706431 192.168.1.5 50000 typ host",
            "a=candidate:2 1 udp 2130706431 fe80::1 50001 typ host",
            "a=candidate:3 1 udp 1694498815 113.161.1.2 50000 typ srflx raddr 192.168.1.5",
        ]
    )
    assert candidate_kinds(sdp) == "host:2 srflx:1"
    assert candidate_kinds("v=0") == "none"


# ---------- no public address of either side reaches the other ----------
SDP = "\r\n".join(
    [
        "v=0",
        "a=candidate:1 1 udp 2130706431 192.168.1.5 50000 typ host",
        "a=candidate:2 1 udp 2130706431 fe80::1c2b:3a 50001 typ host",
        "a=candidate:3 1 udp 2130706431 2402:800:1234::5 50002 typ host",  # a public IPv6
        "a=candidate:4 1 udp 1694498815 113.161.1.2 50000 typ srflx raddr 192.168.1.5 rport 1",
        "a=candidate:5 1 udp 16777215 104.30.1.1 3478 typ relay raddr 113.161.1.2 rport 2",
        "a=candidate:6 1 udp 2130706431 0b2d3c.local 50003 typ host",
        "a=candidate:7 1 udp 2130706431 127.0.0.1 50004 typ host",
        "a=candidate:8 1 udp 2130706431 10.0.0.9 50005 typ prflx",
        "a=end-of-candidates",
    ]
)


def test_only_home_network_addresses_and_relays_are_told():
    kept = private_or_relay(SDP)
    assert "192.168.1.5" in kept and "fe80::1c2b:3a" in kept and "0b2d3c.local" in kept
    assert "104.30.1.1 3478 typ relay" in kept
    for public in ("2402:800:1234::5", "113.161.1.2 50000 typ srflx", "127.0.0.1", "typ prflx"):
        assert public not in kept
    assert "v=0" in kept and "a=end-of-candidates" in kept  # everything else stays
    assert candidate_kinds(kept) == "host:3 relay:1"


async def test_the_offer_and_the_answer_are_both_filtered():
    link = DirectLink(lambda _t: None, lambda _f: None)
    offered = await link.offer()
    assert all(
        " typ relay" in line or " typ host" in line
        for line in offered.splitlines()
        if line.startswith("a=candidate:")
    )
    await link.close()


async def test_a_device_flooding_the_direct_path_loses_it_and_is_not_offered_it_again():
    from tutor.main import DIRECT_QUEUE_MAX, Inbox

    class Link:
        closed = False

        async def close(self):
            Link.closed = True

    inbox = Inbox(orch=None, gate=None)  # only the queue is used here
    inbox.link = Link()
    inbox.reinvite = lambda: None
    for _ in range(DIRECT_QUEUE_MAX):
        inbox.direct_frame(b"x")
    assert inbox.link is not None  # a full queue is still fine
    inbox.direct_text("one too many")
    await asyncio.sleep(0)
    assert Link.closed and inbox.link is None and inbox.reinvite is None
    assert inbox._direct.empty()  # what was waiting is dropped with it


def test_straight_over_the_internet_first_when_public_addresses_are_allowed():
    kept = private_or_relay(SDP, public=True)
    # the home network, the public addresses (straight), and the relay (fallback)
    for address in ("192.168.1.5", "2402:800:1234::5", "113.161.1.2 50000 typ srflx", "typ relay"):
        assert address in kept
    assert "127.0.0.1" not in kept and "typ prflx" not in kept
    assert candidate_kinds(kept) == "host:4 relay:1 srflx:1"
    assert private_or_relay(SDP, public=False) == private_or_relay(SDP)  # hidden: the default


async def test_the_relay_is_offered_only_when_asked_once_and_the_direct_path_is_not_open():
    from tutor.main import Inbox

    class Link:
        def __init__(self, state):
            self.state = state

    asked = []
    inbox = Inbox(orch=None, gate=None)
    inbox.offer_relay = lambda: (asked.append(1), setattr(inbox, "offer_relay", None))
    inbox.link = Link("connected")
    await inbox.handle('{"type": "rtc.relay"}', None)
    assert asked == []  # the direct path works: no need to pay for the relay
    inbox.link = Link("failed")
    await inbox.handle('{"type": "rtc.relay"}', None)
    await inbox.handle('{"type": "rtc.relay"}', None)  # asked again: not offered twice
    assert asked == [1]


async def test_a_relay_that_does_not_answer_is_one_short_line_other_errors_are_reported():
    from aioice.stun import TransactionTimeout
    from structlog.testing import capture_logs

    from tutor.direct_link import quiet_relay_timeouts

    loop = asyncio.get_running_loop()
    reported = []
    loop.set_exception_handler(lambda _loop, context: reported.append(context))
    try:
        quiet_relay_timeouts(loop)

        async def relayed_candidate():  # named like the library's task
            raise TransactionTimeout()

        async def something_else():
            raise RuntimeError("a real bug")

        relay, other = loop.create_task(relayed_candidate()), loop.create_task(something_else())
        await asyncio.sleep(0)
        with capture_logs() as logs:
            for task in (relay, other):
                loop.call_exception_handler({"exception": task.exception(), "future": task})
        assert [e["event"] for e in logs] == ["direct.relay_unavailable"]
        assert [type(c["exception"]) for c in reported] == [RuntimeError]  # still reported
    finally:
        loop.set_exception_handler(None)
