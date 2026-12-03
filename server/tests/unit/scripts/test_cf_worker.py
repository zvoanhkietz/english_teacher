"""scripts/cf_worker.py against a fake Cloudflare: our own page when the app is off."""

import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[4] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("cf_worker", SCRIPTS / "cf_worker.py")
cw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cw)

TOKEN = "secret-token-never-shown"
ZONE = "zone-1"


class FakeCloudflare:
    """Zones, Worker scripts and Worker routes, in memory."""

    def __init__(self, routes=()):
        self.routes = [dict(r) for r in routes]
        self.scripts: dict[str, str] = {}
        self.calls: list[tuple[str, str]] = []
        self.workers_dev: bool | None = None
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return None

            def reply(self, status, result=None, error=""):
                body = {"success": status < 400, "errors": [], "result": result}
                if error:
                    body["errors"] = [{"code": 10000, "message": error}]
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def body(self):
                return self.rfile.read(int(self.headers.get("Content-Length", "0")))

            def handle_any(self, method):
                path, _, query = self.path.partition("?")
                owner.calls.append((method, path))
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self.reply(403, error="Authentication error")
                script = f"/accounts/acct/workers/scripts/{cw.WORKER}"
                routes = f"/zones/{ZONE}/workers/routes"
                if path == "/zones" and method == "GET":
                    found = [{"id": ZONE}] if query == "name=example.app" else []
                    return self.reply(200, found)
                if path == script:
                    if method == "PUT":
                        owner.scripts[cw.WORKER] = self.body().decode()
                        return self.reply(200, {"id": cw.WORKER})
                    if cw.WORKER not in owner.scripts:
                        return self.reply(404, error="workers.api.error.script_not_found")
                    if method == "DELETE":
                        del owner.scripts[cw.WORKER]
                    return self.reply(200, {})
                if path == f"{script}/subdomain" and method == "POST":
                    owner.workers_dev = json.loads(self.body())["enabled"]
                    return self.reply(200, {})
                if path == routes and method == "GET":
                    return self.reply(200, owner.routes)
                if path == routes and method == "POST":
                    route = {"id": f"r{len(owner.routes) + 1}", **json.loads(self.body())}
                    owner.routes.append(route)
                    return self.reply(200, route)
                if path.startswith(routes + "/"):
                    rid = path.rsplit("/", 1)[1]
                    if method == "DELETE":
                        owner.routes = [r for r in owner.routes if r["id"] != rid]
                    else:
                        sent = json.loads(self.body())
                        owner.routes = [
                            {**r, **sent} if r["id"] == rid else r for r in owner.routes
                        ]
                    return self.reply(200, {"id": rid})
                return self.reply(404, error="not found")

            def do_GET(self):
                self.handle_any("GET")

            def do_PUT(self):
                self.handle_any("PUT")

            def do_POST(self):
                self.handle_any("POST")

            def do_DELETE(self):
                self.handle_any("DELETE")

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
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
        f"CLAUDE_CODE_OAUTH_TOKEN=not-read\nCF_API_TOKEN='{TOKEN}'\nCF_ACCOUNT_ID=acct\n"
        "CF_ACCESS_DOMAIN=tx.example.app\n"
    )
    for key in ("CF_API_TOKEN", "CF_ACCOUNT_ID", "CF_ACCESS_DOMAIN", "CF_ZONE_ID"):
        monkeypatch.delenv(key, raising=False)
    start.env = str(env)
    yield start
    for fake in made:
        fake.close()


def test_the_worker_carries_the_page_and_the_domain():
    code = cw.build(
        'const PAGE = "__OFFLINE_PAGE__";\nconst DOMAIN = "__DOMAIN__";',
        '<html>Emma "nghỉ"\n </html>',
        "TX.Example.app ",
    )
    assert "__OFFLINE_PAGE__" not in code and '"tx.example.app"' in code
    page = code.split("const PAGE = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(page) == '<html>Emma "nghỉ"\n </html>'
    assert code.isascii()  # no raw line separators inside the JS string
    with pytest.raises(cw.Failed):
        cw.build("no markers", "<html></html>", "x.app")
    with pytest.raises(cw.Failed):
        cw.build('"__OFFLINE_PAGE__" "__DOMAIN__"', "not a page", "x.app")


def test_the_real_page_and_worker_build():
    code = cw.build(cw.SOURCE.read_text("utf-8"), cw.PAGE.read_text("utf-8"), "tx.example.app")
    assert "export default" in code and "Emma" in json.loads(
        code.split("const PAGE = ")[1].split(";\n")[0]
    )
    assert cw.route_pattern(" TX.example.app") == "tx.example.app/*"
    assert cw.apex("tx.sefinv.app") == "sefinv.app"


def test_deploy_uploads_hides_workers_dev_and_routes_the_domain(cloud, capsys):
    fake = cloud()
    assert cw.main(["--env-file", cloud.env, "deploy"]) == 0
    assert "tx.example.app" in fake.scripts[cw.WORKER] and "main_module" in fake.scripts[cw.WORKER]
    assert fake.workers_dev is False
    assert [(r["pattern"], r["script"]) for r in fake.routes] == [("tx.example.app/*", cw.WORKER)]
    # a second deploy replaces the code and keeps the one route
    assert cw.main(["--env-file", cloud.env, "deploy"]) == 0
    assert len(fake.routes) == 1
    out = capsys.readouterr().out
    assert "đã dùng Worker" in out and TOKEN not in out


def test_deploy_takes_over_a_route_of_another_worker(cloud):
    fake = cloud(routes=[{"id": "r9", "pattern": "tx.example.app/*", "script": "old"}])
    assert cw.main(["--env-file", cloud.env, "deploy"]) == 0
    assert fake.routes == [{"id": "r9", "pattern": "tx.example.app/*", "script": cw.WORKER}]


def test_remove_takes_the_route_and_the_worker_away_and_leaves_others(cloud, capsys):
    other = {"id": "r1", "pattern": "blog.example.app/*", "script": "blog"}
    fake = cloud(routes=[other])
    cw.main(["--env-file", cloud.env, "deploy"])
    assert cw.main(["--env-file", cloud.env, "status"]) == 0
    assert "Worker emma-offline: có" in capsys.readouterr().out
    assert cw.main(["--env-file", cloud.env, "remove"]) == 0
    assert fake.routes == [other] and fake.scripts == {}
    cw.main(["--env-file", cloud.env, "status"])
    assert "chưa gắn" in capsys.readouterr().out


def test_a_wrong_token_or_missing_settings_say_so_without_the_token(cloud, capsys, tmp_path):
    cloud()
    bad = tmp_path / "bad.env"
    bad.write_text("CF_API_TOKEN=wrong\nCF_ACCOUNT_ID=acct\nCF_ACCESS_DOMAIN=tx.example.app\n")
    assert cw.main(["--env-file", str(bad), "deploy"]) == 1
    err = capsys.readouterr().err
    assert "Workers Scripts" in err and "wrong" not in err
    empty = tmp_path / "empty.env"
    empty.write_text("")
    assert cw.main(["--env-file", str(empty), "status"]) == 1
    assert "Thiếu CF_API_TOKEN" in capsys.readouterr().err
