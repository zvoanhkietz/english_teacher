#!/usr/bin/env python3
"""Who may open the app's domain: add or remove an email in its Cloudflare Access policy.

    python3 scripts/cf_access.py list
    python3 scripts/cf_access.py add ban@gmail.com [them@gmail.com ...]
    python3 scripts/cf_access.py remove ban@gmail.com
    python3 scripts/cf_access.py add ban@gmail.com --dry-run     # show, change nothing

Needs two values, from the environment or from `.env` at the project root (only these keys are
read from it, and neither is ever printed):

    CF_API_TOKEN     an API token with the permission "Access: Apps and Policies" = Edit
    CF_ACCOUNT_ID    the Cloudflare account that owns the Access application
    CF_ACCESS_DOMAIN optional: the application's hostname (default: tx.sefinv.app)

It finds the Access application of the domain, takes its Allow policy (`--policy NAME` when
there are several) and rewrites that policy's Include list. Everything else in the policy is
sent back as it was read. Standard library only; works with the Python that ships with macOS.

A removed person keeps the session they already have until it runs out (the application's
session duration); to cut it at once, revoke their session in the Zero Trust dashboard.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.cloudflare.com/client/v4"
DEFAULT_DOMAIN = "tx.sefinv.app"
TIMEOUT_S = 20
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# what Cloudflare sends with a policy but does not take back
READ_ONLY = ("id", "uid", "account_id", "app_count", "created_at", "updated_at", "reusable")
REUSABLE, OWN = "reusable", "own"  # a policy shared by applications, or one of this app only

Json = dict[str, Any]


class Failed(Exception):
    """Something the person running the script should read; never holds the token."""


# ---------- settings ----------
def from_env_file(key: str, path: Path) -> str:
    """The value of one key of a .env file ("" when it is not there)."""
    if not path.is_file():
        return ""
    pattern = re.compile(rf"^\s*(?:export\s+)?{re.escape(key)}\s*=\s*(.*)$")
    value = ""
    for line in path.read_text(encoding="utf-8").splitlines():
        found = pattern.match(line)
        if found:
            value = found.group(1).strip().strip("'\"")
    return value


def setting(key: str, env_file: Path) -> str:
    return os.environ.get(key, "").strip() or from_env_file(key, env_file)


# ---------- the policy (pure) ----------
def normal(email: str) -> str:
    cleaned = email.strip().lower()
    if not EMAIL.match(cleaned):
        raise Failed(f"Không phải địa chỉ email: {email!r}")
    return cleaned


def emails_of(policy: Json) -> list[str]:
    """The single addresses in a policy's Include list, as written there."""
    out = []
    for rule in policy.get("include") or []:
        address = (rule.get("email") or {}).get("email") if isinstance(rule, dict) else None
        if isinstance(address, str):
            out.append(address)
    return out


def other_rules(policy: Json) -> list[str]:
    """What else lets people in besides single addresses ("email_domain", "everyone", ...)."""
    kinds = []
    for rule in policy.get("include") or []:
        if isinstance(rule, dict) and "email" not in rule:
            kinds.extend(rule)
    return sorted(set(kinds))


def with_emails(policy: Json, emails: list[str]) -> tuple[Json, list[str]]:
    """The policy with these addresses allowed; and which of them were new."""
    have = {e.lower() for e in emails_of(policy)}
    new = [e for e in dict.fromkeys(emails) if e not in have]
    include = [*(policy.get("include") or []), *({"email": {"email": e}} for e in new)]
    return {**policy, "include": include}, new


def without_emails(policy: Json, emails: list[str]) -> tuple[Json, list[str]]:
    """The policy without these addresses; and which of them were really there."""
    gone = set(emails)
    have = {e.lower() for e in emails_of(policy)}
    kept = [
        rule
        for rule in policy.get("include") or []
        if not (
            isinstance(rule, dict)
            and str((rule.get("email") or {}).get("email", "")).lower() in gone
        )
    ]
    return {**policy, "include": kept}, [e for e in dict.fromkeys(emails) if e in have]


def writable(policy: Json, kind: str) -> Json:
    """The policy as it is sent back: all of it but what only Cloudflare sets. A shared policy
    has no place in an application's order, so it takes no `precedence`."""
    drop = (*READ_ONLY, "precedence") if kind == REUSABLE else READ_ONLY
    return {k: v for k, v in policy.items() if k not in drop}


def hostnames(app: Json) -> list[str]:
    """Every hostname an application answers on (without a path)."""
    found = [str(app.get("domain") or "")]
    found += [str(d) for d in app.get("self_hosted_domains") or []]
    for place in app.get("destinations") or []:
        if isinstance(place, dict):
            found.append(str(place.get("uri") or place.get("hostname") or ""))
    bare = (h.split("://", 1)[-1].split("/")[0].lower() for h in found if h)
    return sorted({h for h in bare if h})


def pick_app(apps: list[Json], domain: str) -> Json:
    wanted = domain.strip().lower()
    matching = [a for a in apps if wanted in hostnames(a)]
    if len(matching) == 1:
        return matching[0]
    if not matching:
        known = ", ".join(sorted({h for a in apps for h in hostnames(a)})) or "(không có)"
        raise Failed(f"Không thấy ứng dụng Access nào cho {wanted}. Đang có: {known}")
    names = ", ".join(str(a.get("name")) for a in matching)
    raise Failed(f"Có {len(matching)} ứng dụng Access cho {wanted}: {names}")


def pick_policy(app: Json, name: str | None) -> Json:
    policies = [p for p in app.get("policies") or [] if isinstance(p, dict)]
    listed = ", ".join(f"{p.get('name')} ({p.get('decision')})" for p in policies) or "(không có)"
    if name:
        named = [p for p in policies if str(p.get("name", "")).lower() == name.lower()]
        if len(named) != 1:
            raise Failed(f"Không thấy đúng một chính sách tên {name!r}. Đang có: {listed}")
        return named[0]
    allow = [p for p in policies if p.get("decision") == "allow"]
    if len(allow) == 1:
        return allow[0]
    if not allow:
        raise Failed(f"Ứng dụng không có chính sách Allow nào. Đang có: {listed}")
    raise Failed(f"Ứng dụng có {len(allow)} chính sách Allow, chọn một bằng --policy: {listed}")


# ---------- Cloudflare ----------
class Cloudflare:
    def __init__(self, token: str, account: str, base: str = API) -> None:
        self._token = token
        self._root = f"{base.rstrip('/')}/accounts/{urllib.parse.quote(account, safe='')}"

    def call(self, method: str, path: str, body: Json | None = None) -> tuple[int, Json]:
        """(HTTP status, the answer). Raises Failed when Cloudflare cannot be reached."""
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self._root + path, data=data, method=method)
        request.add_header("Authorization", f"Bearer {self._token}")
        request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as answer:
                return answer.status, json.loads(answer.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8", "replace")
            try:
                return error.code, json.loads(raw or "{}")
            except ValueError:
                return error.code, {"errors": [{"message": raw[:200]}]}
        except (urllib.error.URLError, TimeoutError) as error:
            raise Failed(f"Không gọi được Cloudflare: {error}") from error

    def result(self, method: str, path: str, body: Json | None = None) -> Any:
        status, answer = self.call(method, path, body)
        if status >= 400 or not answer.get("success", False):
            raise Failed(f"Cloudflare từ chối ({status}): {reasons(answer)}")
        return answer.get("result")

    def app_for(self, domain: str) -> Json:
        apps = self.result("GET", "/access/apps?per_page=1000") or []
        return pick_app([a for a in apps if isinstance(a, dict)], domain)

    def policy(self, app_id: str, policy_id: str) -> tuple[Json, str]:
        """The whole policy and its kind: shared policies have their own address; one that is
        not found there belongs to the application alone."""
        status, answer = self.call("GET", f"/access/policies/{policy_id}")
        if status < 400 and answer.get("success") and isinstance(answer.get("result"), dict):
            return answer["result"], REUSABLE
        if status not in (400, 404):
            raise Failed(f"Cloudflare từ chối ({status}): {reasons(answer)}")
        return self.result("GET", f"/access/apps/{app_id}/policies/{policy_id}"), OWN

    def save(self, app_id: str, policy_id: str, policy: Json, kind: str) -> Json:
        path = (
            f"/access/policies/{policy_id}"
            if kind == REUSABLE
            else f"/access/apps/{app_id}/policies/{policy_id}"
        )
        saved = self.result("PUT", path, writable(policy, kind))
        return saved if isinstance(saved, dict) else policy


def reasons(answer: Json) -> str:
    said = [str(e.get("message", "")) for e in answer.get("errors") or [] if isinstance(e, dict)]
    text = "; ".join(s for s in said if s) or "không rõ lý do"
    if "auth" in text.lower() or "permission" in text.lower():
        text += ' (token cần quyền "Access: Apps and Policies" = Edit trên đúng tài khoản)'
    return text


# ---------- commands ----------
def show(policy: Json, kind: str, app: Json) -> None:
    where = "dùng chung giữa các ứng dụng" if kind == REUSABLE else "riêng của ứng dụng này"
    print(f"Ứng dụng: {app.get('name')} ({', '.join(hostnames(app))})")
    print(f"Chính sách: {policy.get('name')} ({policy.get('decision')}, {where})")
    emails = emails_of(policy)
    print(f"Email được vào ({len(emails)}):")
    for address in sorted(emails, key=str.lower):
        print(f"  {address}")
    extra = other_rules(policy)
    if extra:
        print(f"Ngoài ra còn luật khác cho vào: {', '.join(extra)}")
    if kind == REUSABLE and int(policy.get("app_count") or 0) > 1:
        print(f"Lưu ý: chính sách này đang dùng cho {policy.get('app_count')} ứng dụng.")


def run(args: argparse.Namespace, cloud: Cloudflare) -> int:
    app = cloud.app_for(args.domain)
    chosen = pick_policy(app, args.policy)
    policy, kind = cloud.policy(str(app["id"]), str(chosen["id"]))
    if args.command == "list":
        show(policy, kind, app)
        return 0
    emails = [normal(e) for e in args.emails]
    change = with_emails if args.command == "add" else without_emails
    changed, touched = change(policy, emails)
    skipped = [e for e in emails if e not in touched]
    for address in skipped:
        already = "đã có sẵn" if args.command == "add" else "không có trong danh sách"
        print(f"Bỏ qua {address}: {already}.")
    if not touched:
        show(policy, kind, app)
        return 0
    if not changed.get("include"):
        raise Failed("Không gỡ: danh sách Include sẽ rỗng. Thêm người khác trước, rồi gỡ.")
    verb = "Thêm" if args.command == "add" else "Gỡ"
    if args.dry_run:
        print(f"[thử] Sẽ {verb.lower()}: {', '.join(touched)} (chưa đổi gì trên Cloudflare)")
        show(changed, kind, app)
        return 0
    saved = cloud.save(str(app["id"]), str(chosen["id"]), changed, kind)
    print(f"{verb} xong: {', '.join(touched)}")
    show(saved if saved.get("include") else changed, kind, app)
    if args.command == "remove":
        print("Người vừa gỡ còn vào được tới khi phiên đăng nhập hiện tại của họ hết hạn.")
    return 0


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        description="Thêm hoặc gỡ email được vào tên miền của app trên Cloudflare Access."
    )
    top.add_argument("--domain", help=f"tên miền của ứng dụng (mặc định: {DEFAULT_DOMAIN})")
    top.add_argument("--policy", help="tên chính sách, khi ứng dụng có nhiều chính sách Allow")
    top.add_argument("--env-file", default=str(ROOT / ".env"), help="tệp .env để đọc cấu hình")
    commands = top.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="xem ai đang được vào")
    for name, text in (("add", "cho thêm người vào"), ("remove", "gỡ quyền vào")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("emails", nargs="+", metavar="EMAIL")
        sub.add_argument("--dry-run", action="store_true", help="chỉ xem sẽ đổi gì")
    return top


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    env_file = Path(args.env_file)
    token, account = setting("CF_API_TOKEN", env_file), setting("CF_ACCOUNT_ID", env_file)
    args.domain = args.domain or setting("CF_ACCESS_DOMAIN", env_file) or DEFAULT_DOMAIN
    try:
        if not token or not account:
            raise Failed(
                "Thiếu CF_API_TOKEN hoặc CF_ACCOUNT_ID (đặt trong .env hoặc biến môi trường)."
            )
        base = os.environ.get("CF_API_BASE", API)
        return run(args, Cloudflare(token, account, base))
    except Failed as problem:
        print(f"Lỗi: {problem}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
