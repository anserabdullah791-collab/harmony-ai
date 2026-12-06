#!/data/data/com.termux/files/usr/bin/bash
# Harmony AI — installer for Android through Termux.
#
# Run this on the phone, inside Termux. It installs what Termux can install
# natively first, then pip for the pure-Python parts, and it never pretends a
# package succeeded when it did not: every step reports what actually happened.
#
# What it will not install, and why:
#   onnxruntime  no Termux build exists, so the speaker model cannot load. The
#                fingerprint sensor is the lock on the phone instead.
#   lxml         build risk; the stdlib HTML parser is used as a fallback.
set -uo pipefail

BLUE='\033[0;34m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
say()  { printf "${BLUE}>${NC} %s\n" "$1"; }
ok()   { printf "${GREEN}ok${NC} %s\n" "$1"; }
warn() { printf "${YELLOW}!${NC} %s\n" "$1"; }
bad()  { printf "${RED}x${NC} %s\n" "$1"; }

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo ""
echo "  Harmony AI - Android installer"
echo "  Personal assistant for Abdullah Anser"
echo ""

# ---- Termux check ---------------------------------------------------------
if [ -z "${PREFIX:-}" ] || [ ! -d "/data/data/com.termux" ]; then
  bad "This script is for Termux on Android."
  echo "  On a Mac, run ./install.sh instead."
  exit 1
fi
ok "Termux detected"

# ---- storage + packages ---------------------------------------------------
say "Updating Termux packages (this takes a few minutes the first time)"
pkg update -y >/dev/null 2>&1 || warn "pkg update had warnings; continuing"

say "Installing Python and build basics"
pkg install -y python git >/dev/null 2>&1 && ok "python + git" || { bad "Could not install python"; exit 1; }

# numpy and cryptography are prebuilt in Termux. pip would compile them and
# either take twenty minutes or fail, so try the package first.
for pkg_name in python-numpy python-cryptography; do
  if pkg install -y "$pkg_name" >/dev/null 2>&1; then
    ok "$pkg_name (prebuilt)"
  else
    warn "$pkg_name not available prebuilt; will try pip"
  fi
done

# ---- Python environment ---------------------------------------------------
if [ ! -d ".venv" ]; then
  say "Creating the Python environment"
  python -m venv .venv >/dev/null 2>&1 || { bad "venv failed"; exit 1; }
fi
# shellcheck disable=SC1091
source .venv/bin/activate

say "Upgrading pip"
pip install --upgrade pip >/dev/null 2>&1 || warn "pip upgrade skipped"

say "Installing Harmony's dependencies"
INSTALLED=0
FAILED=""
while IFS= read -r line; do
  case "$line" in
    ""|\#*) continue ;;
  esac
  pkg="${line%%#*}"
  pkg="$(echo "$pkg" | tr -d '[:space:]')"
  [ -z "$pkg" ] && continue

  if pip install --quiet "$pkg" >/dev/null 2>&1; then
    INSTALLED=$((INSTALLED + 1))
  else
    # Already provided by pkg? Then it is fine.
    module="$(echo "$pkg" | sed 's/[=<>].*//' | tr '-' '_')"
    if python -c "import $module" >/dev/null 2>&1; then
      INSTALLED=$((INSTALLED + 1))
    else
      FAILED="$FAILED $pkg"
    fi
  fi
done < requirements-phone.txt

ok "$INSTALLED packages ready"
[ -n "$FAILED" ] && warn "Not installed:$FAILED (she will report what is missing)"

# ---- voiceprint model -----------------------------------------------------
echo ""
say "Speaker model"
warn "onnxruntime is not available on Termux, so the WeSpeaker model cannot run here."
warn "The phone's fingerprint sensor is the lock instead. Nothing else is weakened."
ok "Voiceprint will use the built-in engine, and she will say so"

# ---- data directory -------------------------------------------------------
mkdir -p harmony/data
chmod 700 harmony/data 2>/dev/null || true

# ---- storage permission ---------------------------------------------------
if [ ! -d "$HOME/storage" ]; then
  warn "Run 'termux-setup-storage' once if you want her to reach shared folders."
fi

# ---- battery --------------------------------------------------------------
echo ""
say "Android battery"
warn "Android will stop her when the screen sleeps unless you allow it:"
echo "     Settings > Apps > Termux > Battery > Unrestricted"
echo "     Also: Termux notification > Acquire wakelock"
echo ""

# ---- done -----------------------------------------------------------------
echo "  ------------------------------"
echo "  Ready."
echo ""
echo "  Start her:"
echo "     bash run-phone.sh"
echo ""
echo "  Then open this on the phone:"
echo "     http://localhost:8420"
echo ""
echo "  Then enrol your fingerprint on the Phone page."
echo ""
