import pytest

from tutor.llm.tutor_script import Control, Speech, TutorScriptParser, is_valid_control


def run(chunks: list[str]) -> list:
    p = TutorScriptParser()
    events: list = []
    for c in chunks:
        events.extend(p.feed(c))
    events.extend(p.flush())
    return merge(events)


def _same_voice(a, b) -> bool:
    return isinstance(a, Speech) and (a.lang, a.ask) == (b.lang, b.ask)


def merge(events: list) -> list:
    """Adjacent same-language Speech events are equivalent to one; normalise for comparison."""
    out: list = []
    for e in events:
        if isinstance(e, Speech) and out and _same_voice(out[-1], e):
            out[-1] = Speech(e.lang, out[-1].text + e.text, e.ask)
        else:
            out.append(e)
    return out


SAMPLES = [
    (
        'Nice! <mood name="happy"/>You went there. <vi>Từ "went" là quá khứ.</vi> Again?',
        [
            Speech("en", "Nice! "),
            Control("mood", (("name", "happy"),)),
            Speech("en", "You went there. "),
            Speech("vi", 'Từ "went" là quá khứ.'),
            Speech("en", " Again?"),
        ],
    ),
    (
        'Good.<fix kind="grammar" said="I go" better="I went" why_vi="quá khứ"/>',
        [
            Speech("en", "Good."),
            Control(
                "fix",
                (
                    ("better", "I went"),
                    ("kind", "grammar"),
                    ("said", "I go"),
                    ("why_vi", "quá khứ"),
                ),
            ),
        ],
    ),
    ("3 < 5 is true", [Speech("en", "3 < 5 is true")]),
    (
        'Hi <level cefr="B1" confidence="0.6"/>',
        [Speech("en", "Hi "), Control("level", (("cefr", "B1"), ("confidence", "0.6")))],
    ),
]


@pytest.mark.parametrize(("text", "expected"), SAMPLES)
def test_whole_string(text, expected):
    assert run([text]) == expected


@pytest.mark.parametrize(("text", "expected"), SAMPLES)
def test_every_split_point_gives_same_result(text, expected):
    for i in range(len(text) + 1):
        assert run([text[:i], text[i:]]) == expected, f"split at {i}"


def test_char_by_char_stream():
    text, expected = SAMPLES[0]
    assert run(list(text)) == expected


def test_unknown_tag_is_dropped_but_text_kept():
    assert run(["A <script>x</script> B"]) == [Speech("en", "A x B")]


def test_invalid_enum_value_dropped():
    assert run(['Hi <mood name="furious"/>there']) == [Speech("en", "Hi there")]


def test_fix_without_better_dropped():
    assert run(['ok<fix kind="grammar"/>']) == [Speech("en", "ok")]


def test_unclosed_tag_at_end_is_dropped_not_spoken():
    assert run(['Bye <fix kind="gra']) == [Speech("en", "Bye ")]


def test_lone_lt_at_end_is_spoken():
    assert run(["a <"]) == [Speech("en", "a <")]


def test_runaway_tag_does_not_block_forever():
    p = TutorScriptParser()
    assert p.feed("<fix " + "x" * 2500) == ()  # over the limit: discarded, not held forever
    assert p.feed(' hello">') == ()  # still the same tag
    assert p.feed(" world") == (Speech("en", " world"),)


def test_vi_state_resets_after_flush():
    p = TutorScriptParser()
    p.feed("<vi>chào")
    p.flush()
    assert p.feed("hi") == (Speech("en", "hi"),)


def test_bad_tag_syntax_dropped():
    assert run(["x<fix kind=grammar>y"]) == [Speech("en", "xy")]


def test_control_get():
    c = Control("fix", (("kind", "grammar"),))
    assert c.get("kind") == "grammar"
    assert c.get("missing", "d") == "d"


def test_is_valid_control():
    assert is_valid_control("look", {})
    assert not is_valid_control("nope", {})
    assert not is_valid_control("pace", {"value": "fast"})


def test_long_vietnamese_fix_tag_is_parsed_not_spoken():
    why = "Dùng thì quá khứ vì cuối tuần đã qua rồi; 'studied' tự nhiên hơn 'learned'. " * 8
    text = f'Nice!<fix kind="phrasing" said="I learn" better="I studied" why_vi="{why}"/> Go on.'
    out = run([text[i : i + 5] for i in range(0, len(text), 5)])
    assert out[0] == Speech("en", "Nice!")
    assert isinstance(out[1], Control) and out[1].get("why_vi") == why
    assert out[2] == Speech("en", " Go on.")


def test_overlong_tag_is_discarded_entirely():
    p = TutorScriptParser()
    spoken = []
    for chunk in ['Hi <fix why_vi="', "x" * 2500, ' still inside"/>', " after"]:
        spoken += [e.text for e in p.feed(chunk) if isinstance(e, Speech)]
    spoken += [e.text for e in p.flush() if isinstance(e, Speech)]
    assert "".join(spoken) == "Hi  after"


REAL_FIX_WITH_VI_INSIDE = (
    "What do you do for work?\n\n"
    '<fix kind="phrasing" said="I come here to see you in practice speaking" '
    'better="I came here to practice speaking" '
    "why_vi=\"<vi>Câu gốc hơi rối, chỉ cần nói 'to practice speaking'.</vi>\"/>\n"
    '<level cefr="A2" confidence="0.4"/>'
)


@pytest.mark.parametrize("size", [1, 3, 7, 1000])
def test_tags_inside_an_attribute_are_never_spoken(size):
    text = REAL_FIX_WITH_VI_INSIDE
    events = run([text[i : i + size] for i in range(0, len(text), size)])
    spoken = "".join(e.text for e in events if isinstance(e, Speech))
    assert "Câu" not in spoken and "/>" not in spoken
    fix = next(e for e in events if isinstance(e, Control) and e.name == "fix")
    assert fix.get("why_vi") == "Câu gốc hơi rối, chỉ cần nói 'to practice speaking'."
    assert fix.get("better") == "I came here to practice speaking"
    assert any(isinstance(e, Control) and e.name == "level" for e in events)


def test_the_main_request_is_marked():
    events = run(["Good. <as", "k>Where did he go?</ask> "])
    assert events[0] == Speech("en", "Good. ")
    assert events[1] == Speech("en", "Where did he go?", ask=True)


def test_a_safety_alert_is_a_control_with_a_known_kind():
    events = run(['Oh no. <alert kind="bullying" why_vi="Bé bị trêu."/>Tell me more?'])
    assert Control("alert", (("kind", "bullying"), ("why_vi", "Bé bị trêu."))) in events
    assert is_valid_control("alert", {"kind": "abuse"})
    assert not is_valid_control("alert", {"kind": "gossip"})
    assert not is_valid_control("alert", {})
