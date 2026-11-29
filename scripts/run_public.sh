#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if ! command -v cloudflared >/dev/null 2>&1; then
  echo "cloudflared is required but was not found in PATH." >&2
  exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
  echo ".venv/bin/python is required; create the project virtual environment first." >&2
  exit 1
fi

mkdir -p instance
log_file=instance/tunnel.log
cloudflared tunnel --no-autoupdate --url http://127.0.0.1:5000 >"$log_file" 2>&1 &
tunnel_pid=$!
cleanup() {
  kill "$tunnel_pid" 2>/dev/null || true
  wait "$tunnel_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM

public_url=""
for ((attempt=0; attempt<40; attempt++)); do
  public_url="$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$log_file" | head -n 1 || true)"
  if [[ -n "$public_url" ]]; then
    break
  fi
  sleep 1
done
if [[ -z "$public_url" ]]; then
  echo "cloudflared did not provide a public URL within 40 seconds. Recent log:" >&2
  tail -n 20 "$log_file" >&2
  exit 1
fi

export BASE_URL="$public_url"
echo "Public URL: $public_url"
echo "Verification pages: $public_url/verify/"
.venv/bin/python app.py
