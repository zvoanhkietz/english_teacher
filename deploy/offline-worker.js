// Cloudflare Worker in front of the app's domain: passes every request through to the tunnel,
// and answers with our own "Emma is resting" page when the Mac, its tunnel or the app is off
// (instead of Cloudflare's 1033/530/502 pages). Deployed by scripts/cf_worker.py, which puts the
// page and the domain in place of the two markers below.
const PAGE = "__OFFLINE_PAGE__";
const DOMAIN = "__DOMAIN__";
// 502-504: the proxy on the Mac answered but the app did not; 520-530: Cloudflare could not
// reach the tunnel at all (530 is what a 1033 "tunnel not connected" comes back as)
const DOWN = new Set([502, 503, 504, 520, 521, 522, 523, 524, 525, 526, 530]);

function offline() {
  return new Response(PAGE, {
    status: 503,
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "no-store",
      "retry-after": "20",
    },
  });
}

// only a page someone opens gets the offline page; the app's own calls (/health, /api, the
// lesson WebSocket) keep the real answer, so the app and the page's own check see the failure
function wantsPage(request) {
  return request.method === "GET" && (request.headers.get("accept") || "").includes("text/html");
}

export default {
  async fetch(request) {
    if (new URL(request.url).hostname !== DOMAIN) {
      return new Response("Not found", { status: 404 }); // e.g. the workers.dev address
    }
    let answer;
    try {
      answer = await fetch(request);
    } catch {
      return wantsPage(request) ? offline() : new Response("Unavailable", { status: 503 });
    }
    return DOWN.has(answer.status) && wantsPage(request) ? offline() : answer;
  },
};
