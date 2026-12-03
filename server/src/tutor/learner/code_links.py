"""What the code changes say about the admin page's notes.

A commit that fixes notes names them on a line of its message, `Ghi chú: #32 #33`: when the
app starts, those notes are marked done, with the commit that did it. Commits that name no
note can be shown to Claude, which suggests which open notes they may have solved (the admin
confirms or dismisses each suggestion). Pure parsing here, plus a small `git log` reader.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

# "Ghi chú: #32 #33", "Notes: #7, #8" (any case, on a line of its own)
_REFS_LINE = re.compile(r"^\s*(?:ghi\s*chú|notes?)\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_REF = re.compile(r"#(\d{1,7})\b")
MAX_COMMITS = 200  # read at most this many of the newest commits at a start
_FIELD, _RECORD = "\x1f", "\x1e"
GIT_TIMEOUT_S = 10.0


@dataclass(frozen=True, slots=True)
class Commit:
    sha: str
    subject: str
    body: str
    at: str  # ISO time the commit was made

    @property
    def short(self) -> str:
        return self.sha[:7]


def note_refs(message: str) -> tuple[int, ...]:
    """The note ids a commit message names, in order, once each."""
    ids: list[int] = []
    for line in _REFS_LINE.findall(message):
        ids.extend(int(n) for n in _REF.findall(line))
    return tuple(dict.fromkeys(i for i in ids if i > 0))


def parse_log(raw: str) -> tuple[Commit, ...]:
    """`git log` output in the format `read_commits` asks for; newest first."""
    commits = []
    for record in raw.split(_RECORD):
        parts = record.strip("\n").split(_FIELD)
        if len(parts) != 4 or not re.fullmatch(r"[0-9a-f]{7,64}", parts[0].strip()):
            continue
        sha, subject, body, at = (p.strip() for p in parts)
        commits.append(Commit(sha, subject, body, at))
    return tuple(commits)


def web_url(remote: str) -> str | None:
    """A GitHub remote as the address its commits are shown at, else None."""
    found = re.fullmatch(
        r"(?:git@github\.com:|https://(?:[^@/]+@)?github\.com/)([\w.-]+)/([\w.-]+?)(?:\.git)?/?",
        remote.strip(),
    )
    return f"https://github.com/{found.group(1)}/{found.group(2)}" if found else None


@dataclass(frozen=True, slots=True)
class GitSource:
    """The commits of the project this app runs from."""

    root: Path

    def _git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
            check=False,
        )
        return done.stdout if done.returncode == 0 else ""

    def commits(self, limit: int = MAX_COMMITS) -> tuple[Commit, ...]:
        fmt = _FIELD.join(("%H", "%s", "%b", "%cI")) + _RECORD
        return parse_log(self._git("log", f"-n{limit}", f"--format={fmt}"))

    def commit_base(self) -> str | None:
        """Where a commit is shown on the web ("https://github.com/o/r"), if it is on GitHub."""
        return web_url(self._git("remote", "get-url", "origin"))
