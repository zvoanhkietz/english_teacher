"""TURN credentials for the direct path away from home (Cloudflare Realtime)."""

from tutor.turn import CloudflareTurn, IceServer, NoTurn, for_this_mac, parse_ice

ANSWER = {
    "iceServers": {
        "urls": [
            "stun:stun.cloudflare.com:3478",
            "turn:turn.cloudflare.com:3478?transport=udp",
            "turn:turn.cloudflare.com:3478?transport=tcp",
            "turns:turn.cloudflare.com:5349?transport=tcp",
            "turn:turn.cloudflare.com:53?transport=udp",
        ],
        "username": "u-short-lived",
        "credential": "c-short-lived",
    }
}


def test_the_answer_keeps_turn_urls_browsers_accept():
    (server,) = parse_ice(ANSWER)
    assert server.username == "u-short-lived"
    assert "stun:stun.cloudflare.com:3478" not in server.urls  # given separately
    assert not any(":53?" in u for u in server.urls)  # browsers refuse port 53
    assert len(server.urls) == 3
    assert parse_ice({"iceServers": [ANSWER["iceServers"]]}) == (server,)
    assert parse_ice({}) == () and parse_ice("nonsense") == ()


def test_this_mac_tries_udp_first_its_library_takes_only_one():
    mixed = IceServer(("turns:t:5349?transport=tcp", "turn:t:3478?transport=udp"), "u", "c")
    (first,) = for_this_mac((mixed,))
    assert first.urls[0] == "turn:t:3478?transport=udp"


async def test_credentials_are_made_on_this_mac_and_shared_for_half_their_life():
    now = [0.0]
    calls = []

    async def post(url, headers, body):
        calls.append((url, headers["Authorization"], body))
        return ANSWER

    turn = CloudflareTurn("key-1", "secret-token", ttl_s=3600, post=post, clock=lambda: now[0])
    first = await turn.ice_servers()
    now[0] = 1799  # still under half its life: the same set
    assert await turn.ice_servers() == first
    now[0] = 1801
    await turn.ice_servers()
    assert len(calls) == 2
    url, auth, body = calls[0]
    assert "keys/key-1/credentials/generate-ice-servers" in url
    assert auth == "Bearer secret-token" and body == {"ttl": 3600}


async def test_no_relay_when_cloudflare_cannot_be_asked_and_none_without_a_key():
    async def down(url, headers, body):
        raise OSError("network down")

    turn = CloudflareTurn("key-1", "t", post=down)
    assert await turn.ice_servers() == ()  # the home network still works

    async def empty(url, headers, body):
        return {"iceServers": []}

    assert await CloudflareTurn("k", "t", post=empty).ice_servers() == ()
    assert await NoTurn().ice_servers() == ()
