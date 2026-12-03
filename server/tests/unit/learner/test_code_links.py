"""What commit messages say about the admin page's notes."""

from tutor.learner.code_links import Commit, note_refs, parse_log, web_url


def test_a_commit_names_the_notes_it_fixes_on_a_line_of_its_own():
    message = "fix: Emma stops when asked\n\nGhi chú: #32 #33, #32\nnotes: #7\nIssue #99 elsewhere"
    assert note_refs(message) == (32, 33, 7)
    assert note_refs("feat: tables\n\nCo-Authored-By: someone") == ()
    assert note_refs("GHI CHÚ: #5") == (5,)
    assert note_refs("Ghi chú: #0 #abc") == ()


def test_git_log_output_is_read_back_into_commits():
    raw = (
        "a" * 40
        + "\x1ffix: one\x1fbody line\nGhi chú: #3\x1f2026-12-03T11:00:00+07:00\x1e\n"
        + "b" * 40
        + "\x1ffeat: two\x1f\x1f2026-12-02T10:00:00+07:00\x1e\n"
        + "garbage\x1e"
    )
    commits = parse_log(raw)
    assert [c.subject for c in commits] == ["fix: one", "feat: two"]
    assert commits[0].body == "body line\nGhi chú: #3" and commits[0].short == "aaaaaaa"
    assert parse_log("") == ()


def test_a_github_remote_gives_the_address_of_its_commits():
    assert web_url("git@github.com:owner/repo.git") == "https://github.com/owner/repo"
    assert web_url("https://github.com/owner/repo") == "https://github.com/owner/repo"
    assert web_url("https://token@github.com/owner/repo.git") == "https://github.com/owner/repo"
    assert web_url("git@gitlab.com:owner/repo.git") is None
    assert web_url("") is None


def test_a_commit_is_short_for_people():
    assert Commit("0123456789abcdef", "s", "", "t").short == "0123456"
