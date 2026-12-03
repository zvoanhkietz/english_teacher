#!/usr/bin/env python3
"""Our own page when the app is off: a Cloudflare Worker in front of the app's domain.

    python3 scripts/cf_worker.py deploy      # put the Worker (and deploy/offline.html) in front
    python3 scripts/cf_worker.py status      # is it there?
    python3 scripts/cf_worker.py remove      # take it away: Cloudflare's own error pages again
    python3 scripts/cf_worker.py build       # print the Worker's code, change nothing

When the Mac, its tunnel or the app is off, Cloudflare shows its own error page (1033, 502...).
The Worker passes every request through to the tunnel as before, and answers a page that could
not be reached with deploy/offline.html instead. It runs after Cloudflare Access, so only people
who may open the domain see it. Run `deploy` again after changing the page.

Reads, from the environment or `.env` (only these keys; the token is never printed):

    CF_API_TOKEN      a token with "Workers Scripts" = Edit (account) and "Workers Routes" = Edit
                      and "Zone" = Read (zone)
    CF_ACCOUNT_ID     the Cloudflare account
    CF_ACCESS_DOMAIN  optional: the app's hostname (default: tx.sefinv.app)
    CF_ZONE_ID        optional: the zone of that hostname (found from its name otherwise)

Standard library only, like scripts/cf_access.py.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cf_access import API, DEFAULT_DOMAIN, ROOT, TIMEOUT_S, Failed, setting

WORKER = "emma-offline"
SOURCE = ROOT / "deploy" / "offline-worker.js"
PAGE = ROOT / "deploy" / "offline.html"
COMPATIBILITY_DATE = "2026-11-01"
Json = dict[str, Any]


# ---------- the Worker's code (pure) ----------
def build(source: str, page: str, domain: str) -> str:
    """The Worker with the page and the hostname in place of its two markers."""
    if '"__OFFLINE_PAGE__"' not in source or '"__DOMAIN__"' not in source:
        raise Failed("deploy/offline-worker.js thiếu chỗ đặt trang hoặc tên miền.")
    if "<html" not in page.lower():
        raise Failed("deploy/offline.html không phải trang HTML.")
    # json.dumps gives a valid JS string literal (ASCII only, so no stray line separators)
    return source.replace('"__OFFLINE_PAGE__"', json.dumps(page)).replace(
        '"__DOMAIN__"', json.dumps(domain.strip().lower())
    )


def route_pattern(domain: str) -> str:
    return f"{domain.strip().lower()}/*"


def apex(domain: str) -> str:
    """The zone name a hostname most likely belongs to (tx.sefinv.app -> sefinv.app)."""
    return ".".join(domain.strip().lower().split(".")[-2:])


def multipart(code: str, metadata: Json) -> tuple[bytes, str]:
    """The upload body for a module Worker, and its Content-Type."""
    boundary = f"emma-{uuid.uuid4().hex}"
    parts = [
        ("metadata", "blob", "application/json", json.dumps(metadata)),
        ("worker.js", "worker.js", "application/javascript+module", code),
    ]
    chunks = []
    for name, filename, kind, text in parts:
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}";'
            f' filename="{filename}"\r\nContent-Type: {kind}\r\n\r\n{text}\r\n'
        )
    chunks.append(f"--{boundary}--\r\n")
    return "".join(chunks).encode("utf-8"), f"multipart/form-data; boundary={boundary}"


# ---------- Cloudflare ----------
class Cloudflare:
    def __init__(self, token: str, account: str, base: str = API) -> None:
        self._token = token
        self._base = base.rstrip("/")
        self.account = urllib.parse.quote(account, safe="")

    def call(
        self, method: str, path: str, body: bytes | None = None, kind: str = "application/json"
    ) -> tuple[int, Json]:
        request = urllib.request.Request(self._base + path, data=body, method=method)
        request.add_header("Authorization", f"Bearer {self._token}")
        if body is not None:
            request.add_header("Content-Type", kind)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as answer:
                raw = answer.read().decode("utf-8", "replace")
                try:
                    return answer.status, json.loads(raw or "{}")
                except ValueError:  # reading a script back gives its code, not JSON
                    return answer.status, {}
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8", "replace")
            try:
                return error.code, json.loads(raw or "{}")
            except ValueError:
                return error.code, {"errors": [{"message": raw[:200]}]}
        except (urllib.error.URLError, TimeoutError) as error:
            raise Failed(f"Không gọi được Cloudflare: {getattr(error, 'reason', error)}") from None

    def ok(self, method: str, path: str, body: Json | None = None) -> Json:
        data = None if body is None else json.dumps(body).encode("utf-8")
        status, answer = self.call(method, path, data)
        if status >= 300 or answer.get("success") is False:
            raise Failed(f"{method} {path.split('?')[0]}: {complaint(answer)}")
        return answer

    def zone_id(self, domain: str) -> str:
        name = apex(domain)
        found = self.ok("GET", f"/zones?name={urllib.parse.quote(name)}").get("result") or []
        if not found:
            raise Failed(
                f"Không thấy zone {name} (token cần quyền Zone: Read, hoặc đặt CF_ZONE_ID)."
            )
        return str(found[0]["id"])

    def routes(self, zone: str) -> list[Json]:
        return list(self.ok("GET", f"/zones/{zone}/workers/routes").get("result") or [])

    def upload(self, code: str) -> None:
        body, kind = multipart(
            code, {"main_module": "worker.js", "compatibility_date": COMPATIBILITY_DATE}
        )
        path = f"/accounts/{self.account}/workers/scripts/{WORKER}"
        status, answer = self.call("PUT", path, body, kind)
        if status >= 300 or answer.get("success") is False:
            raise Failed(f"Không đưa được Worker lên: {complaint(answer)}")

    def hide_workers_dev(self) -> bool:
        """The Worker answers only on the app's domain, not on a workers.dev address."""
        path = f"/accounts/{self.account}/workers/scripts/{WORKER}/subdomain"
        status, _ = self.call("POST", path, json.dumps({"enabled": False}).encode("utf-8"))
        return status < 300

    def has_worker(self) -> bool:
        status, _ = self.call("GET", f"/accounts/{self.account}/workers/scripts/{WORKER}")
        return status < 300

    def delete_worker(self) -> None:
        status, answer = self.call("DELETE", f"/accounts/{self.account}/workers/scripts/{WORKER}")
        if status >= 300 and status != 404:
            raise Failed(f"Không xoá được Worker: {complaint(answer)}")


def complaint(answer: Json) -> str:
    said = [str(e.get("message", "")) for e in answer.get("errors") or [] if isinstance(e, dict)]
    text = "; ".join(s for s in said if s) or "không rõ lý do"
    if "auth" in text.lower() or "permission" in text.lower():
        text += (
            ' (token cần quyền "Workers Scripts" = Edit, "Workers Routes" = Edit, "Zone" = Read)'
        )
    return text


def ours(routes: list[Json], pattern: str) -> Json | None:
    return next((r for r in routes if r.get("pattern") == pattern), None)


# ---------- commands ----------
def deploy(cloud: Cloudflare, zone: str, domain: str, code: str) -> None:
    cloud.upload(code)
    print(f"Đã đưa Worker {WORKER} lên ({len(code) // 1024} KB).")
    if not cloud.hide_workers_dev():
        print("Lưu ý: chưa tắt được địa chỉ workers.dev (Worker vẫn chỉ trả lời tên miền của app).")
    pattern = route_pattern(domain)
    route = ours(cloud.routes(zone), pattern)
    body = {"pattern": pattern, "script": WORKER}
    if route is None:
        cloud.ok("POST", f"/zones/{zone}/workers/routes", body)
        print(f"Đã gắn Worker vào {pattern}.")
    elif route.get("script") != WORKER:
        cloud.ok("PUT", f"/zones/{zone}/workers/routes/{route['id']}", body)
        print(f"Đã chuyển {pattern} sang Worker {WORKER} (trước đó: {route.get('script')}).")
    else:
        print(f"{pattern} đã dùng Worker {WORKER} sẵn.")


def remove(cloud: Cloudflare, zone: str, domain: str) -> None:
    pattern = route_pattern(domain)
    route = ours(cloud.routes(zone), pattern)
    if route is not None and route.get("script") == WORKER:
        cloud.ok("DELETE", f"/zones/{zone}/workers/routes/{route['id']}")
        print(f"Đã gỡ Worker khỏi {pattern}.")
    cloud.delete_worker()
    print(f"Đã xoá Worker {WORKER}. Khi app tắt, Cloudflare lại hiện trang lỗi của họ.")


def status(cloud: Cloudflare, zone: str, domain: str) -> None:
    pattern = route_pattern(domain)
    route = ours(cloud.routes(zone), pattern)
    print(f"Worker {WORKER}: {'có' if cloud.has_worker() else 'chưa có'}")
    if route is None:
        print(f"{pattern}: chưa gắn Worker nào")
    else:
        print(f"{pattern}: gắn với {route.get('script') or '(không Worker, tắt Worker ở đây)'}")


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        description="Trang riêng của Emma khi app tắt (Cloudflare Worker)."
    )
    top.add_argument("--domain", help=f"tên miền của app (mặc định: {DEFAULT_DOMAIN})")
    top.add_argument("--env-file", default=str(ROOT / ".env"), help="tệp .env để đọc cấu hình")
    commands = top.add_subparsers(dest="command", required=True)
    commands.add_parser("deploy", help="đưa Worker và trang lên, gắn vào tên miền")
    commands.add_parser("status", help="xem Worker có đang gắn không")
    commands.add_parser("remove", help="gỡ Worker, trở lại trang lỗi của Cloudflare")
    commands.add_parser("build", help="in mã Worker ra, không đổi gì")
    return top


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    env_file = Path(args.env_file)
    domain = args.domain or setting("CF_ACCESS_DOMAIN", env_file) or DEFAULT_DOMAIN
    try:
        code = build(SOURCE.read_text("utf-8"), PAGE.read_text("utf-8"), domain)
        if args.command == "build":
            print(code)
            return 0
        token, account = setting("CF_API_TOKEN", env_file), setting("CF_ACCOUNT_ID", env_file)
        if not token or not account:
            raise Failed(
                "Thiếu CF_API_TOKEN hoặc CF_ACCOUNT_ID (đặt trong .env hoặc biến môi trường)."
            )
        cloud = Cloudflare(token, account, os.environ.get("CF_API_BASE", API))
        zone = setting("CF_ZONE_ID", env_file) or cloud.zone_id(domain)
        if args.command == "deploy":
            deploy(cloud, zone, domain, code)
        elif args.command == "remove":
            remove(cloud, zone, domain)
        else:
            status(cloud, zone, domain)
        return 0
    except Failed as problem:
        print(f"Lỗi: {problem}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
