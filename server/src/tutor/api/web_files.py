"""The built web app, with cache rules that never keep an old version around.

The page, the service worker and the manifest are always checked with the server (`no-cache`),
so a reload — also inside the app installed on a phone, and through Cloudflare — gets the
newest build. Files under /assets have their content's hash in the name: they never change and
may be kept for a year.
"""

from __future__ import annotations

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

ALWAYS_CHECK = ("/", "/index.html", "/sw.js", "/manifest.webmanifest")
NEVER_CHANGES = "/assets/"


def cache_rule(path: str) -> str | None:
    if path in ALWAYS_CHECK or path.endswith(".html"):
        return "no-cache"
    if path.startswith(NEVER_CHANGES):
        return "public, max-age=31536000, immutable"
    return None  # models, characters, backgrounds: the browser's own rules


class WebFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        rule = cache_rule("/" + path.lstrip("/") if path not in ("", ".") else "/")
        if rule is not None:
            response.headers["Cache-Control"] = rule
        return response
