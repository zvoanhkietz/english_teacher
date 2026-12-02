"""A direct path for what the learner's device sends: a WebRTC data channel to this Mac.

The page and the first handshake come through Cloudflare, but on some networks that road
loses a third of the packets (Viettel to Cloudflare's free addresses, measured 2026-12-02): a
two-second answer took 6-27 s to arrive. So the server offers the device a peer connection;
once it is open, everything the device sends (its voice, its camera, its small messages) comes
straight to this Mac over the local network or the internet, in order. If it never opens, or
closes, the device goes on sending through the socket as before.
"""

from __future__ import annotations

import struct
from collections.abc import Callable

import structlog
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription

from tutor.errors import ProtocolError
from tutor.protocol import MAX_HEADER_BYTES, MAX_PAYLOAD_BYTES

log = structlog.get_logger(__name__)

# A frame travels in pieces (a channel message has a size limit): `u32 id | u32 last | bytes`.
_PIECE = struct.Struct("<II")
MAX_FRAME_BYTES = 4 + MAX_HEADER_BYTES + MAX_PAYLOAD_BYTES
CHANNEL = "up"


class Reassembler:
    """Puts a frame sent in pieces back together. Pieces arrive in order (the channel is
    ordered and reliable), so a new id while another frame is unfinished means that one was
    abandoned by the device."""

    def __init__(self) -> None:
        self._id: int | None = None
        self._parts: list[bytes] = []
        self._size = 0

    def add(self, piece: bytes) -> bytes | None:
        """The whole frame when `piece` was its last one, else None."""
        if len(piece) < _PIECE.size:
            raise ProtocolError("direct piece too short")
        frame_id, last = _PIECE.unpack_from(piece)
        if frame_id != self._id:
            self._id, self._parts, self._size = frame_id, [], 0
        body = piece[_PIECE.size :]
        self._size += len(body)
        if self._size > MAX_FRAME_BYTES:
            self._id, self._parts, self._size = None, [], 0
            raise ProtocolError("direct frame too large")
        self._parts.append(body)
        if not last:
            return None
        frame = b"".join(self._parts)
        self._id, self._parts, self._size = None, [], 0
        return frame


class DirectLink:
    """One device's peer connection. `on_text` / `on_frame` get what arrives on it."""

    def __init__(
        self,
        on_text: Callable[[str], None],
        on_frame: Callable[[bytes], None],
        stun: tuple[str, ...] = (),
    ) -> None:
        servers = [RTCIceServer(urls=list(stun))] if stun else []
        self._pc = RTCPeerConnection(RTCConfiguration(iceServers=servers))
        self._on_text = on_text
        self._on_frame = on_frame
        self._pieces = Reassembler()
        self._closed = False
        # this side opens the channel and makes the offer: with the browser offering, the
        # secure handshake never finished (aiortc 1.17 and Chrome, tried 2026-12-02)
        channel = self._pc.createDataChannel(CHANNEL)
        channel.on("message", self._message)
        self._pc.on("connectionstatechange", self._state_changed)

    @property
    def state(self) -> str:
        return str(self._pc.connectionState)

    async def offer(self) -> str:
        """The description to send to the device (this Mac's addresses are in it)."""
        await self._pc.setLocalDescription(await self._pc.createOffer())
        return str(self._pc.localDescription.sdp)

    async def accept(self, sdp: str) -> None:
        """The device's answer: the connection is then tried on every address pair."""
        if self._closed:
            return
        try:
            await self._pc.setRemoteDescription(RTCSessionDescription(sdp=sdp, type="answer"))
        except Exception as exc:  # a malformed answer only costs the direct path
            log.warning("direct.bad_answer", detail=str(exc)[:120])
            raise ProtocolError("bad direct answer") from exc

    async def close(self) -> None:
        self._closed = True
        try:
            await self._pc.close()
        except Exception:
            log.exception("direct.close_failed")

    def _state_changed(self) -> None:
        log.info("direct.state", state=self.state)

    def _message(self, message: str | bytes) -> None:
        if self._closed:
            return
        try:
            if isinstance(message, str):
                self._on_text(message)
                return
            frame = self._pieces.add(message)
            if frame is not None:
                self._on_frame(frame)
        except ProtocolError as exc:
            log.warning("direct.bad_message", detail=str(exc)[:120])
        except Exception:  # one bad message must not end the path
            log.exception("direct.message_failed")
