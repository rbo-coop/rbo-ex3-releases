#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$(mktemp -d /tmp/rbo-lobby.XXXXXX)"
trap 'rm -rf "$STAGE"' EXIT
cp "$ROOT/lobby-worker/worker.js" "$ROOT/lobby-worker/wrangler.toml" "$STAGE/"
cd "$STAGE"

echo "=== RBO EX3 — One-Click Lobby Setup ==="
echo

if ! command -v npx >/dev/null 2>&1; then
  echo "Node.js (npx) is not installed. Install it from https://nodejs.org and re-run."
  read -n 1 -s -r -p "Press any key to close..."
  exit 1
fi

if ! npx --yes wrangler whoami >/dev/null 2>&1; then
  echo "Opening Cloudflare in your browser — click Allow, then come back here..."
  npx --yes wrangler login
fi

echo
echo "Deploying lobby server to Cloudflare..."
OUT="$(npx --yes wrangler deploy 2>&1 | tee /dev/tty)"
URL="$(printf '%s\n' "$OUT" | grep -Eo 'https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev' | tail -n 1 || true)"

if [[ -z "$URL" ]]; then
  echo
  echo "Could not detect the deployed URL. Check the output above."
  read -n 1 -s -r -p "Press any key to close..."
  exit 1
fi

mkdir -p "$ROOT/online"
printf '{\n  "url": "%s"\n}\n' "$URL" > "$ROOT/online/lobby.json"
chmod 600 "$ROOT/online/lobby.json"
printf '%s' "$URL" | pbcopy 2>/dev/null || true

echo
echo "=== Done! ==="
echo "Saved to: online/lobby.json"
echo "Lobby URL (copied to clipboard): $URL"
echo
echo "Friends can bookmark that link, or use Online Mode -> Browse Lobbies in-game."
read -n 1 -s -r -p "Press any key to close..."
