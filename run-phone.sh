#!/data/data/com.termux/files/usr/bin/bash
# Start Harmony on the phone. Loopback only, no certificate.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [ -z "${PREFIX:-}" ]; then
  echo "This script is for Termux. On a Mac, run ./run.sh instead."
  exit 1
fi

# shellcheck disable=SC1091
source .venv/bin/activate 2>/dev/null || {
  echo "No environment yet. Run: bash install-termux.sh"
  exit 1
}

# Without this Android suspends the process when the screen turns off, and every
# alarm, reminder and early warning stops with it.
if command -v termux-wake-lock >/dev/null 2>&1; then
  termux-wake-lock 2>/dev/null && echo "  wakelock held"
else
  echo "  ! termux-wake-lock missing; Android may stop her when the screen sleeps"
fi

PORT="${HARMONY_PORT:-8420}"

echo ""
echo "  Harmony is starting on this phone."
echo "  Open http://localhost:${PORT} in Chrome on this device."
echo "  Nothing else on the network can reach her."
echo ""

exec python -m harmony --phone
