"""The server log can also go to a file (TUTOR_LOG_FILE): Docker's stdout dies with each deploy."""

import ast
import logging
from pathlib import Path

import pytest
import structlog

import tutor
from tutor.logging_setup import configure_logging

# keyword names that carry what someone said; the lesson journal (data/logs) is where speech goes
SPEECH_KEYWORDS = {"text", "plain", "with_context", "said", "transcript", "heard", "utterance_text"}


def test_no_info_or_warning_log_carries_what_someone_said():
    """INFO and above reach data/server.log in Docker: speech text must not (learners are kids)."""
    offenders = []
    for path in Path(tutor.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            if node.func.attr not in {"info", "warning", "error", "exception", "critical"}:
                continue
            said = {k.arg for k in node.keywords} & SPEECH_KEYWORDS
            if said:
                offenders.append(f"{path.name}:{node.lineno} {sorted(said)}")
    assert offenders == []


@pytest.fixture(autouse=True)
def _restore_logging():
    yield
    structlog.reset_defaults()
    logging.basicConfig(handlers=[logging.NullHandler()], force=True)


def _flush():
    for handler in logging.getLogger().handlers:
        handler.flush()


def test_our_events_and_libraries_messages_reach_the_file_with_the_date(tmp_path):
    log_file = tmp_path / "logs" / "server.log"  # its folder is made when missing
    configure_logging(log_file=log_file)

    structlog.get_logger("tutor.test").info("probe.event", turns=3)
    logging.getLogger("some.library").warning("a library speaks")
    _flush()

    text = log_file.read_text(encoding="utf-8")
    assert "probe.event" in text and "turns=3" in text
    assert "a library speaks" in text
    assert text[:4].isdigit() and text[4] == "-"  # dated: a file spans days


def test_without_a_file_nothing_is_written_and_lower_levels_are_dropped(tmp_path, capsys):
    configure_logging(level="WARNING")

    structlog.get_logger("tutor.test").info("quiet.event")
    structlog.get_logger("tutor.test").warning("loud.event")
    _flush()

    out = capsys.readouterr().out
    assert "loud.event" in out and "quiet.event" not in out
    assert list(tmp_path.iterdir()) == []


def test_a_request_to_the_speech_service_is_not_a_line_of_the_log(tmp_path):
    """The app asks the speech service for /health every 2 s: 43,000 httpx lines a day."""
    log_file = tmp_path / "server.log"
    try:
        configure_logging(log_file=log_file)
        logging.getLogger("httpx").info('HTTP Request: GET http://speech:8790/health "200 OK"')
        logging.getLogger("httpx").warning("a warning stays")
        for handler in logging.getLogger().handlers:
            handler.flush()
        text = log_file.read_text(encoding="utf-8")
        assert "HTTP Request" not in text and "a warning stays" in text
    finally:
        configure_logging()
        structlog.reset_defaults()
