"""A direct path for what the learner's device sends: a WebRTC data channel to this Mac.

The page and the first handshake come through Cloudflare, but on some networks that road
loses a third of the packets (Viettel to Cloudflare's free addresses, measured 2026-12-02): a
two-second answer took 6-27 s to arrive. So the server offers the device a peer connection;
once it is open, everything the device sends (its voice, its camera, its small messages) comes
straight to this Mac over the local network or the internet, in order. If it never opens, or
closes, the device goes on sending through the socket as before.
"""

from __future__ import annotations

import asyncio
import ipaddress
import struct
import time
from collections.abc import Callable
from typing import Any

import structlog
from aioice.stun import TransactionTimeout
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription

from tutor.errors import ProtocolError
from tutor.protocol import MAX_HEADER_BYTES, MAX_PAYLOAD_BYTES
from tutor.turn import IceServer, for_this_mac

log = structlog.get_logger(__name__)

# A frame travels in pieces (a channel message has a size limit): `u32 id | u32 last | bytes`.
_PIECE = struct.Struct("<II")
PIECE_BYTES = 16000  # as the device sends them (web/src/ws/direct-link.ts PIECE_BYTES)
# Her audio also goes down this path (it goes by the socket too: the device plays whichever
# copy comes first). More than this still waiting to leave: the path is slow, skip it.
MAX_BUFFERED_BYTES = 256 * 1024
MAX_FRAME_BYTES = 4 + MAX_HEADER_BYTES + MAX_PAYLOAD_BYTES
CHANNEL = "up"


def _private(address: str) -> bool:
    """A home-network address (or a browser's hidden ".local" name), never a public one."""
    if address.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    return (ip.is_private or ip.is_link_local) and not ip.is_loopback


def private_or_relay(sdp: str, public: bool = False) -> str:
    """The addresses one side may give the other.

    Always: home-network addresses and TURN relays (turn.py). With `public` also the public
    ones ("srflx", a public IPv6): a device away from home then reaches this Mac straight over
    the internet, and the relay is only the fallback; ICE tries the pairs in that order (home
    network, straight, relay) and keeps the best that works. The price: a learner who passed
    Cloudflare Access learns the home's public address, which the tunnel otherwise hides.
    Without `public` nobody does, and away from home everything goes through the relay."""
    kept = []
    for line in sdp.splitlines():
        if line.startswith("a=candidate:"):
            parts = line.split()
            kind = parts[parts.index("typ") + 1] if "typ" in parts[:-1] else ""
            address = parts[4] if len(parts) > 4 else ""
            home = kind == "host" and _private(address)
            straight = public and kind in ("srflx", "host") and not _loopback(address)
            if not (kind == "relay" or home or straight):
                continue
        kept.append(line)
    return "\r\n".join(kept) + "\r\n"


def _loopback(address: str) -> bool:
    try:
        return ipaddress.ip_address(address.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def candidate_kinds(sdp: str) -> str:
    """What kinds of address a description offers, e.g. "host:3 srflx:1" (srflx: the address
    the internet sees, needed for a device outside the home network; relay: through TURN)."""
    counts: dict[str, int] = {}
    for line in sdp.splitlines():
        if line.startswith("a=candidate:") and " typ " in line:
            kind = line.split(" typ ", 1)[1].split()[0]
            counts[kind] = counts.get(kind, 0) + 1
    return " ".join(f"{k}:{n}" for k, n in sorted(counts.items())) or "none"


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
        turn: tuple[IceServer, ...] = (),
        public: bool = False,
    ) -> None:
        self._public = public  # public addresses may be given (straight first, then relay)
        servers = [RTCIceServer(urls=list(stun))] if stun else []
        servers += [
            RTCIceServer(urls=list(t.urls), username=t.username, credential=t.credential)
            for t in for_this_mac(turn)
        ]
        self._pc = RTCPeerConnection(RTCConfiguration(iceServers=servers))
        self._on_text = on_text
        self._on_frame = on_frame
        self._pieces = Reassembler()
        self._closed = False
        # this side opens the channel and makes the offer: with the browser offering, the
        # secure handshake never finished (aiortc 1.17 and Chrome, tried 2026-12-02)
        channel = self._pc.createDataChannel(CHANNEL)
        channel.on("message", self._message)
        self._channel = channel
        self._next_id = 1
        self._pc.on("connectionstatechange", self._state_changed)

    @property
    def state(self) -> str:
        return str(self._pc.connectionState)

    async def offer(self) -> str:
        """The description to send to the device (this Mac's addresses are in it)."""
        await self._pc.setLocalDescription(await self._pc.createOffer())
        sdp = str(self._pc.localDescription.sdp)
        shown = private_or_relay(sdp, self._public)
        # what this Mac had, and what the device is told (no public address)
        log.info("direct.offer", had=candidate_kinds(sdp), offered=candidate_kinds(shown))
        return shown

    async def accept(self, sdp: str) -> None:
        """The device's answer: the connection is then tried on every address pair."""
        if self._closed:
            return
        # only the device's home-network addresses and relays are tried: this Mac never sends
        # to the device's public address, which would show it this Mac's own
        tried = private_or_relay(sdp, self._public)
        log.info("direct.answer", had=candidate_kinds(sdp), tried=candidate_kinds(tried))
        try:
            await self._pc.setRemoteDescription(RTCSessionDescription(sdp=tried, type="answer"))
        except Exception as exc:  # a malformed answer only costs the direct path
            log.warning("direct.bad_answer", detail=str(exc)[:120])
            raise ProtocolError("bad direct answer") from exc

    def send_frame(self, frame: bytes) -> bool:
        """Send a frame down to the device in pieces. False: not sent (closed, not open yet,
        or busy); the socket's copy is then the only one, as before."""
        channel = self._channel
        if self._closed or channel.readyState != "open":
            return False
        if channel.bufferedAmount > MAX_BUFFERED_BYTES:
            return False
        frame_id = self._next_id
        self._next_id = (self._next_id % 0xFFFFFFFF) + 1
        try:
            at = 0
            while True:
                body = frame[at : at + PIECE_BYTES]
                last = at + PIECE_BYTES >= len(frame)
                channel.send(_PIECE.pack(frame_id, 1 if last else 0) + body)
                if last:
                    return True
                at += PIECE_BYTES
        except Exception:  # closing under us: the socket's copy still arrives
            log.warning("direct.send_failed")
            return False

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


class DownRoad:
    """Her audio's second road: down the direct path, beside the socket's copy.

    The socket still carries every piece (nothing is lost when the path closes); the device
    plays whichever copy comes first, once, in order. The path's encryption runs in this
    process, on the same loop as every lesson, so it is skipped while more lessons than
    `allowed` says are going on, and how long each send takes is logged to be watched.
    """

    REPORT_EVERY = 50  # frames between two log lines

    def __init__(
        self,
        link: Callable[[], DirectLink | None],
        allowed: Callable[[], bool],
    ) -> None:
        self._link = link
        self._allowed = allowed
        self.sent = 0
        self.skipped = 0
        self._ms_total = 0.0
        self._ms_max = 0.0

    def send(self, frame: bytes) -> None:
        link = self._link()
        if link is None:
            return
        if not self._allowed():
            self.skipped += 1
            return
        t0 = time.perf_counter()
        if link.send_frame(frame):
            self.sent += 1
        else:
            self.skipped += 1
        ms = (time.perf_counter() - t0) * 1000
        self._ms_total += ms
        self._ms_max = max(self._ms_max, ms)
        done = self.sent + self.skipped
        if done % self.REPORT_EVERY == 0:
            log.info(
                "direct.down",
                sent=self.sent,
                skipped=self.skipped,
                ms_avg=round(self._ms_total / done, 2),
                ms_max=round(self._ms_max, 2),
            )


def quiet_relay_timeouts(loop: asyncio.AbstractEventLoop) -> None:
    """One short line for a TURN relay that did not answer, instead of a traceback.

    While gathering addresses, the WebRTC library asks the relay for one in a task of its own
    and never collects that task's error when the relay does not answer in time (UDP to
    Cloudflare is lossy at times on the home line): Python then prints "Task exception was
    never retrieved" with a whole traceback. Nothing is wrong: the offer goes out without the
    relay's address. Every other unhandled error is reported as before."""
    previous = loop.get_exception_handler()

    def handle(loop: asyncio.AbstractEventLoop, context: dict[str, Any]) -> None:
        error = context.get("exception")
        task = context.get("future")
        coro = getattr(task, "get_coro", lambda: None)()
        if isinstance(error, TransactionTimeout) and "relayed_candidate" in repr(coro):
            log.warning("direct.relay_unavailable", detail="the TURN relay did not answer in time")
            return
        if previous is not None:
            previous(loop, context)
        else:
            loop.default_exception_handler(context)

    loop.set_exception_handler(handle)
