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

  # numpy and cryptography come from Termux, not pip. A pip install would try to
  # compile them and a shared-library mismatch cannot be fixed by pip at all, so
  # they are separated out and repaired with pkg.
  TERMUX_BITS=""
  PIP_BITS=""
  for item in $MISSING; do
    case "$item" in
      numpy|cryptography) TERMUX_BITS="$TERMUX_BITS $item" ;;
      *) PIP_BITS="$PIP_BITS $item" ;;
    esac
  done

  if [ -n "$TERMUX_BITS" ]; then
    echo "  Repairing Termux's own libraries first..."
    pkg upgrade -y >/dev/null 2>&1 || true
    pkg install -y --reinstall python-numpy python-cryptography >/dev/null 2>&1 || true
  fi

  if [ -n "$PIP_BITS" ]; then
    echo "  Installing the rest with pip..."
    pip install --quiet --retries 5 --timeout 60 $PIP_BITS >/dev/null 2>&1 || true
  fi

  if [ -z "$(python -m harmony.deps --quiet 2>/dev/null)" ]; then
    echo "  Fixed."
  else
    echo "  Could not fix it automatically."
    echo "  Errno 101 means no route to PyPI: check Wi-Fi."
    echo "  dlopen or 'cannot locate symbol' means Termux's libraries are out of"
    echo "  step: run  pkg upgrade -y  then  bash run-phone.sh  again."
    echo "  Otherwise:  bash phone-doctor.sh"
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
