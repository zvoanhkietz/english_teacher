"""What the device sends can come straight to this Mac (a WebRTC data channel)."""

import asyncio
import struct

import pytest
from aiortc import RTCPeerConnection, RTCSessionDescription

from tutor.direct_link import CHANNEL, MAX_FRAME_BYTES, DirectLink, Reassembler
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
