#!/data/data/com.termux/files/usr/bin/bash
# Start Harmony on the phone. Loopback only, no certificate.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [ -z "${PREFIX:-}" ]; then
  echo "This script is for Termux. On a Mac, run ./run.sh instead."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo ""
  echo "  No Python environment here yet."
  echo "  Run this first:  bash install-termux.sh"
  echo ""
  exit 1
fi

# shellcheck disable=SC1091
source .venv/bin/activate || {
  echo "  The environment exists but will not activate."
  echo "  Run: bash install-termux.sh"
  exit 1
}

# Preflight. Starting and then dying with a traceback tells him nothing, so she
# is checked before the wakelock is taken and before anything is printed.
MISSING="$(python -m harmony.deps --quiet 2>/dev/null)"
if [ -n "$MISSING" ]; then
  echo ""
  echo "  Harmony is missing: $MISSING"
  echo ""
  echo "  Fixing that now, it takes a moment..."
  echo ""
  if pip install --quiet --retries 5 --timeout 60 $MISSING 2>/dev/null && [ -z "$(python -m harmony.deps --quiet 2>/dev/null)" ]; then
    echo "  Fixed."
  else
    echo "  Could not fix it automatically."
    echo "  Errno 101 here means the phone has no route to PyPI: check Wi-Fi."
    echo "  Otherwise: bash phone-doctor.sh  (or bash install-termux.sh)"
    echo ""
    python -m harmony.deps
    exit 1
  fi
fi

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
