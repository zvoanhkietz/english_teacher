#!/usr/bin/env bash
# Start the teacher: Python server (127.0.0.1:8787) + web UI, then open Chrome.
#   scripts/dev.sh        -> Vite dev server on http://localhost:5173 (hot reload)
#   scripts/dev.sh start  -> built web app served by the Python server on :8787
# The server reads the personal Claude token from .env (CLAUDE_CODE_OAUTH_TOKEN).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MODE="${1:-dev}"
SERVER_URL="http://127.0.0.1:8787"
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

if [[ "$MODE" == "start" ]]; then
  (cd "$ROOT/web" && pnpm -s build)
  APP_URL="$SERVER_URL"
else
  APP_URL="http://localhost:5173"
fi

(cd "$ROOT/server" && exec uv run python -m tutor.main) &
pids+=($!)

echo "Đang nạp model (lần đầu có thể mất vài phút để tải)…"
for _ in $(seq 1 600); do
  if curl -sf "$SERVER_URL/health" >/dev/null 2>&1; then break; fi
  if ! kill -0 "${pids[0]}" 2>/dev/null; then echo "Server dừng bất thường, xem log ở trên." >&2; exit 1; fi
  sleep 1
done
curl -sf "$SERVER_URL/health" >/dev/null || { echo "Server không khởi động được." >&2; exit 1; }

if [[ "$MODE" != "start" ]]; then
  (cd "$ROOT/web" && exec pnpm -s dev) &
  pids+=($!)
  sleep 2
fi

echo "Mở $APP_URL — nhấn Ctrl+C để tắt."
open -a "Google Chrome" "$APP_URL" || echo "Mở Chrome tại $APP_URL"
wait
