#!/usr/bin/env bash
# Harmony AI — launcher for macOS
set -euo pipefail

BLUE='\033[0;34m'; GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'
say() { echo -e "${BLUE}▸${NC} $1"; }
ok()  { echo -e "${GREEN}✓${NC} $1"; }
die() { echo -e "${RED}✗${NC} $1"; exit 1; }

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [ "${1:-}" = "--uninstall-service" ]; then
  PLIST="$HOME/Library/LaunchAgents/com.harmony.ai.plist"
  if [ -f "$PLIST" ]; then
    launchctl unload "$PLIST" >/dev/null 2>&1 || true
    rm -f "$PLIST"
    ok "Harmony service removed"
  else
    echo "No service installed."
  fi
  exit 0
fi

if [ ! -d ".venv" ]; then
  die "Run ./install.sh first."
fi

# shellcheck disable=SC1091
source .venv/bin/activate

PORT="$(python3 -c 'from harmony import config; print(config.get("port", 8420))')"

say "Starting Harmony on http://localhost:${PORT}"
echo ""
echo "  ◈  Harmony is awake."
echo "     Owner: Abdullah Anser"
echo ""
echo "     Press Control-C to stop."
echo ""

exec python -m harmony
