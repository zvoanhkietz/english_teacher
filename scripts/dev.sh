#!/usr/bin/env bash
# Start the teacher: Python server (127.0.0.1:8787) + web UI, then open Chrome.
#   scripts/dev.sh        -> Vite dev server on http://localhost:5173 (hot reload)
#   scripts/dev.sh start  -> built web app served by the Python server on :8787
# The server reads the personal Claude token from .env (CLAUDE_CODE_OAUTH_TOKEN).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MODE="${1:-dev}"
SERVER_URL="http://127.0.0.1:${TUTOR_PORT:-8787}"
pids=()

cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if [[ ! -f "$ROOT/.env" ]]; then
  echo "Thiếu file .env có CLAUDE_CODE_OAUTH_TOKEN (token Claude cá nhân)." >&2
  exit 1
fi

# The proxy in front of the app (compose.tunnel.yaml): recreated only when its settings or the
# "Emma is resting" page changed since it was made; nothing happens when the tunnel is not used.
refresh_proxy() {
  command -v docker >/dev/null 2>&1 || return 0
  local compose=(docker compose -f "$ROOT/compose.tunnel.yaml")
  [[ -n "$("${compose[@]}" ps -q web 2>/dev/null)" ]] || return 0
  OFFLINE_PAGE_SHA="$(shasum -a 256 "$ROOT/deploy/offline.html" | cut -c1-12)"
  export OFFLINE_PAGE_SHA
  local out
  if out="$("${compose[@]}" up -d web 2>&1)"; then
    if grep -qE "Recreated|Started" <<<"$out"; then
      echo "Đã cập nhật proxy (Caddy) theo cấu hình mới."
    fi
  else
    echo "Cảnh báo: không cập nhật được proxy (Caddy): ${out##*$'\n'}" >&2
  fi
}

if [[ "$MODE" == "start" ]]; then
  (cd "$ROOT/web" && pnpm -s build)
  refresh_proxy
  APP_URL="$SERVER_URL"
else
  APP_URL="http://localhost:5173"
fi

# The models are read from this Mac's cache without asking Hugging Face whether they changed:
# every start made some forty requests only to hear "no", and waited for them on a bad
# connection. A start that fails that way (a model is not on this Mac yet) is tried once more
# with the hub reachable, which downloads what is missing. TUTOR_HF_ONLINE=1 skips the cache-only
# try, e.g. to fetch a newer model.
# A Hugging Face token in .env (HF_TOKEN=...) is handed to the server for the times the hub is
# asked: downloads are then not rate-limited as an anonymous visitor's. It is never printed.
hf_token="${HF_TOKEN:-}"
if [[ -z "$hf_token" ]]; then
  hf_token="$(sed -n -E 's/^[[:space:]]*(export[[:space:]]+)?HF_TOKEN[[:space:]]*=[[:space:]]*//p' "$ROOT/.env" | tail -1)"
  hf_token="${hf_token%$'\r'}"
  hf_token="${hf_token%\"}"; hf_token="${hf_token#\"}"
  hf_token="${hf_token%\'}"; hf_token="${hf_token#\'}"
fi

start_server() {  # $1: offline | online
  (
    cd "$ROOT/server"
    if [[ -n "$hf_token" ]]; then export HF_TOKEN="$hf_token"; fi
    if [[ "$1" == "offline" ]]; then export HF_HUB_OFFLINE=1; fi
    exec uv run python -m tutor.main
  ) &
  server_pid=$!
  pids+=("$server_pid")
}

server_ready() {  # 0 once /health answers, 1 if the server died or never answered
  for _ in $(seq 1 600); do
    if curl -sf "$SERVER_URL/health" >/dev/null 2>&1; then return 0; fi
    if ! kill -0 "$server_pid" 2>/dev/null; then return 1; fi
    sleep 1
  done
  return 1
}

hub="offline"
if [[ "${TUTOR_HF_ONLINE:-}" == "1" ]]; then hub="online"; fi
start_server "$hub"
echo "Đang nạp model…"
if ! server_ready; then
  if [[ "$hub" == "offline" ]] && ! kill -0 "$server_pid" 2>/dev/null; then
    echo "Không khởi động được chỉ với model trên máy. Thử lại có kết nối Hugging Face (có thể phải tải model, mất vài phút)…"
    start_server online
    server_ready || { echo "Server không khởi động được, xem log ở trên." >&2; exit 1; }
  else
    echo "Server không khởi động được, xem log ở trên." >&2
    exit 1
  fi
fi

if [[ "$MODE" != "start" ]]; then
  (cd "$ROOT/web" && exec pnpm -s dev) &
  pids+=($!)
  sleep 2
fi

echo "Mở $APP_URL — nhấn Ctrl+C để tắt."
open -a "Google Chrome" "$APP_URL" || echo "Mở Chrome tại $APP_URL"
wait
