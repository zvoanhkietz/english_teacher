"""scripts/cf_access.py against a Cloudflare that runs in this test: who may open the domain."""

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "cf_access.py"
spec = importlib.util.spec_from_file_location("cf_access", SCRIPT)
cf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cf)

TOKEN = "secret-token-never-shown"
APP = {
    "id": "app-1",
    "name": "Emma",
    "domain": "tx.example.app",
    "policies": [
        {"id": "pol-allow", "name": "Family", "decision": "allow"},
        {"id": "pol-bypass", "name": "Health", "decision": "bypass"},
    ],
}
OTHER_APP = {"id": "app-2", "name": "Blog", "domain": "blog.example.app/admin", "policies": []}


def policy(**patch):
    return {
        "id": "pol-allow",
        "name": "Family",
        "decision": "allow",
        "include": [{"email": {"email": "Dad@Gmail.com"}}, {"email_domain": {"domain": "x.org"}}],
        "exclude": [],
        "require": [],
        "session_duration": "24h",
        "created_at": "2026-11-30T00:00:00Z",
        "updated_at": "2026-11-30T00:00:00Z",
        **patch,
    }


class FakeCloudflare:
    """The few addresses of Cloudflare's API the script calls, with one policy in memory."""

    def __init__(self, kind="reusable", apps=(APP, OTHER_APP)):
        self.kind, self.apps = kind, list(apps)
        own = {"precedence": 1} if kind == "own" else {"reusable": True, "app_count": 1}
        self.policy = policy(**own)
        self.calls: list[tuple[str, str]] = []
        self.sent: list[dict] = []
        self.tokens: set[str] = set()
        self.refuse_put = False
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return None

            def reply(self, status, result=None, error=""):
                body = {"success": status < 400, "errors": [], "messages": [], "result": result}
                if error:
                    body["errors"] = [{"code": 10000, "message": error}]
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def handle_any(self, method):
                path = self.path.split("?")[0]
                owner.calls.append((method, path))
                owner.tokens.add(self.headers.get("Authorization", ""))
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self.reply(403, error="Authentication error")
                shared = "/accounts/acct/access/policies/pol-allow"
                scoped = "/accounts/acct/access/apps/app-1/policies/pol-allow"
                if method == "GET" and path == "/accounts/acct/access/apps":
                    return self.reply(200, owner.apps)
                mine = shared if owner.kind == "reusable" else scoped
                if path != mine:
                    return self.reply(404, error="access.api.error.not_found")
                if method == "GET":
                    return self.reply(200, owner.policy)
                if owner.refuse_put:
                    return self.reply(400, error="include: must not be empty")
                size = int(self.headers.get("Content-Length", "0"))
                sent = json.loads(self.rfile.read(size))
                owner.sent.append(sent)
                owner.policy = {**owner.policy, **sent}
                return self.reply(200, owner.policy)

            def do_GET(self):
                self.handle_any("GET")

            def do_PUT(self):
                self.handle_any("PUT")

        self.server = HTTPServer(("127.0.0.1", 0), Handler)  # any free port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def cloud(monkeypatch, tmp_path):
    made: list[FakeCloudflare] = []

    def start(**kwargs):
        fake = FakeCloudflare(**kwargs)
        made.append(fake)
        monkeypatch.setenv("CF_API_BASE", fake.base)
        return fake

    env = tmp_path / ".env"
    env.write_text(
        f"CLAUDE_CODE_OAUTH_TOKEN=not-read\nCF_API_TOKEN='{TOKEN}'\nexport CF_ACCOUNT_ID=acct\n"
        "CF_ACCESS_DOMAIN=tx.example.app\n"
    )
    for key in ("CF_API_TOKEN", "CF_ACCOUNT_ID", "CF_ACCESS_DOMAIN"):
        monkeypatch.delenv(key, raising=False)
    start.env = str(env)
    yield start
    for fake in made:
        fake.close()


def run(cloud, *argv):
    return cf.main(["--env-file", cloud.env, *argv])


def emails(fake):
    return cf.emails_of(fake.policy)


# ---------- the whole way ----------
def test_add_puts_the_address_into_the_shared_allow_policy_and_keeps_the_rest(cloud, capsys):
    fake = cloud()
    assert run(cloud, "add", "Aunt@Gmail.com", "dad@gmail.com") == 0
    assert emails(fake) == ["Dad@Gmail.com", "aunt@gmail.com"]  # already there: not added twice
    sent = fake.sent[0]
    assert {"email_domain": {"domain": "x.org"}} in sent["include"]  # other rules untouched
    assert (sent["name"], sent["decision"], sent["session_duration"]) == (
        "Family",
        "allow",
        "24h",
    )
    # what only Cloudflare sets is not sent back; a shared policy has no precedence
    assert not {"id", "created_at", "updated_at", "reusable", "app_count"} & set(sent)
    assert ("PUT", "/accounts/acct/access/policies/pol-allow") in fake.calls
    out = capsys.readouterr()
    assert "Thêm xong: aunt@gmail.com" in out.out and "Bỏ qua dad@gmail.com: đã có sẵn" in out.out
    assert TOKEN not in out.out + out.err


def test_remove_takes_the_address_out_whatever_its_capitals(cloud, capsys):
    fake = cloud()
    assert run(cloud, "add", "aunt@gmail.com") == 0
    assert run(cloud, "remove", "DAD@gmail.com") == 0
    assert emails(fake) == ["aunt@gmail.com"]
    assert "phiên đăng nhập" in capsys.readouterr().out
    assert run(cloud, "remove", "nobody@gmail.com") == 0  # not there: nothing is sent
    assert len(fake.sent) == 2


def test_a_policy_of_the_application_alone_is_saved_at_its_own_address(cloud):
    fake = cloud(kind="own")
    assert run(cloud, "add", "aunt@gmail.com") == 0
    assert ("GET", "/accounts/acct/access/policies/pol-allow") in fake.calls  # tried, not found
    assert ("PUT", "/accounts/acct/access/apps/app-1/policies/pol-allow") in fake.calls
    assert fake.sent[0]["precedence"] == 1  # its place in the application's order is kept
    assert emails(fake) == ["Dad@Gmail.com", "aunt@gmail.com"]


def test_list_and_dry_run_change_nothing(cloud, capsys):
    fake = cloud()
    assert run(cloud, "list") == 0
    out = capsys.readouterr().out
    assert "Dad@Gmail.com" in out and "email_domain" in out and "Family (allow" in out
    assert run(cloud, "add", "aunt@gmail.com", "--dry-run") == 0
    assert "[thử] Sẽ thêm: aunt@gmail.com" in capsys.readouterr().out
    assert fake.sent == [] and not [c for c in fake.calls if c[0] == "PUT"]


def test_the_last_way_in_is_not_removed(cloud, capsys):
    fake = cloud()
    fake.policy = policy(include=[{"email": {"email": "dad@gmail.com"}}], reusable=True)
    assert run(cloud, "remove", "dad@gmail.com") == 1
    assert "Include sẽ rỗng" in capsys.readouterr().err and fake.sent == []


def test_problems_are_said_plainly_and_never_with_the_token(cloud, capsys, monkeypatch):
    fake = cloud()
    assert run(cloud, "--domain", "nope.example.app", "list") == 1
    assert "Không thấy ứng dụng Access nào cho nope.example.app" in capsys.readouterr().err
    assert run(cloud, "add", "not-an-email") == 1
    assert "Không phải địa chỉ email" in capsys.readouterr().err
    fake.refuse_put = True
    assert run(cloud, "add", "aunt@gmail.com") == 1
    assert "Cloudflare từ chối (400): include: must not be empty" in capsys.readouterr().err
    monkeypatch.setenv("CF_API_TOKEN", "wrong")
    assert run(cloud, "list") == 1
    err = capsys.readouterr().err
    assert "Cloudflare từ chối (403)" in err and "Access: Apps and Policies" in err
    assert TOKEN not in err and "wrong" not in err
    monkeypatch.delenv("CF_API_TOKEN")
    assert cf.main(["--env-file", "/nonexistent/.env", "list"]) == 1
    assert "Thiếu CF_API_TOKEN hoặc CF_ACCOUNT_ID" in capsys.readouterr().err


def test_cloudflare_that_does_not_answer_is_a_plain_failure(cloud, capsys, monkeypatch):
    cloud()
    monkeypatch.setenv("CF_API_BASE", "http://127.0.0.1:9")  # nothing listens there
    assert run(cloud, "list") == 1
    assert "Không gọi được Cloudflare" in capsys.readouterr().err


# ---------- the pieces ----------
def test_only_the_asked_keys_are_read_from_the_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        'A=1\n  export CF_API_TOKEN = "abc"  \nCF_API_TOKEN_OLD=zzz\n# CF_ACCOUNT_ID=no\n'
    )
    assert cf.from_env_file("CF_API_TOKEN", env) == "abc"
    assert cf.from_env_file("CF_ACCOUNT_ID", env) == ""  # a commented line is not a setting
    assert cf.from_env_file("CF_API_TOKEN", tmp_path / "missing") == ""


def test_choosing_the_application_and_the_policy():
    assert cf.hostnames(OTHER_APP) == ["blog.example.app"]
    spread = {"destinations": [{"uri": "https://a.example.app/x"}, {"hostname": "b.example.app"}]}
    assert cf.hostnames(spread) == ["a.example.app", "b.example.app"]
    assert cf.pick_app([APP, OTHER_APP], "TX.example.app")["id"] == "app-1"
    with pytest.raises(cf.Failed, match="Có 2 ứng dụng"):
        cf.pick_app([APP, {**APP, "id": "app-9", "name": "Copy"}], "tx.example.app")
    assert cf.pick_policy(APP, None)["id"] == "pol-allow"
    assert cf.pick_policy(APP, "health")["id"] == "pol-bypass"
    two = {"policies": [*APP["policies"], {"id": "p3", "name": "Friends", "decision": "allow"}]}
    with pytest.raises(cf.Failed, match="chọn một bằng --policy"):
        cf.pick_policy(two, None)
    assert cf.pick_policy(two, "Friends")["id"] == "p3"
    with pytest.raises(cf.Failed, match="không có chính sách Allow"):
        cf.pick_policy({"policies": [APP["policies"][1]]}, None)


def test_changing_a_policy_never_changes_the_one_that_was_read():
    before = policy()
    added, new = cf.with_emails(before, ["a@b.co", "a@b.co", "dad@gmail.com"])
    assert new == ["a@b.co"] and len(added["include"]) == 3 and len(before["include"]) == 2
    removed, gone = cf.without_emails(added, ["dad@gmail.com", "x@y.zz"])
    assert gone == ["dad@gmail.com"] and cf.emails_of(removed) == ["a@b.co"]
    assert cf.other_rules(removed) == ["email_domain"]
    assert "precedence" in cf.writable({"precedence": 2, "id": "x"}, cf.OWN)
    assert cf.writable({"precedence": 2, "id": "x", "name": "n"}, cf.REUSABLE) == {"name": "n"}
