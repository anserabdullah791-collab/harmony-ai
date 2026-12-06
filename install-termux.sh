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

# Termux ships numpy prebuilt, but a prebuilt package is only useful if it loads.
# A shared-library mismatch shows up as a missing C++ symbol and reads like a
# numpy bug; it is repaired by upgrading Termux's libraries, never by pip.
termux_lib_ok() {
  python -c "import numpy, cryptography" >/dev/null 2>&1
}

if termux_lib_ok; then
  ok "numpy and cryptography load"
else
  warn "numpy or cryptography is installed but will not load."
  echo "     This is a Termux shared-library mismatch, not a Harmony problem."
  say "Upgrading Termux's shared libraries"
  pkg upgrade -y >/dev/null 2>&1 || true
  pkg install -y --reinstall python-numpy python-cryptography >/dev/null 2>&1 || true
  if termux_lib_ok; then
    ok "they load now"
  else
    bad "numpy or cryptography still will not load."
    echo ""
    echo "     Run these by hand and watch for errors:"
    echo "       pkg upgrade -y"
    echo "       pkg install -y --reinstall python-numpy python-cryptography"
    echo "       python -c 'import numpy'"
    echo ""
    exit 1
  fi
fi

# ---- Python environment ---------------------------------------------------
# A venv created without --system-site-packages cannot see numpy or cryptography
# installed by `pkg install`, and it keeps failing the import check forever. So
# the existing one is inspected, not just checked for existence.
venv_is_good() {
  [ -x .venv/bin/python ] || return 1
  grep -qi 'include-system-site-packages *= *true' .venv/pyvenv.cfg 2>/dev/null || return 1
  return 0
}

if [ -d ".venv" ] && ! venv_is_good; then
  warn "The existing environment cannot see Termux's own packages. Rebuilding it."
  rm -rf .venv
fi

if [ ! -d ".venv" ]; then
  say "Creating the Python environment"
  python -m venv --system-site-packages .venv >/dev/null 2>&1 \
    || python -m venv .venv >/dev/null 2>&1 \
    || { bad "Could not create the Python environment"; exit 1; }
  ok "environment created"
fi

# shellcheck disable=SC1091
source .venv/bin/activate

say "Upgrading pip"
pip install --upgrade pip >/dev/null 2>&1 || warn "pip upgrade skipped"

say "Installing Harmony's dependencies"

# PyPI first. On a phone connection a single failure used to surface as a stack of
# retry warnings and an unexplained stop, so it is checked up front and named.
net_ok() {
  python -c "import urllib.request; urllib.request.urlopen('https://pypi.org/simple/', timeout=8).read(1)" >/dev/null 2>&1
}

if ! net_ok; then
  warn "This phone cannot reach PyPI right now."
  echo ""
  echo "     Errno 101 means no route, not a firewall: check that Wi-Fi or"
  echo "     mobile data is actually on, then try again. Nothing else can work"
  echo "     until this does."
  echo ""
  read -r -p "     Try again now? [y/N] " retry
  case "$retry" in
    [yY]*) net_ok || { bad "Still unreachable. Turn on data and re-run."; exit 1; } ;;
    *) bad "Stopped: no network. Re-run when you are online."; exit 1 ;;
  esac
fi
ok "PyPI is reachable"

FILTERED="$(mktemp)"
grep -v -E '^\s*(#|$)' requirements-phone.txt > "$FILTERED" || true

PIP_FLAGS="--retries 5 --timeout 60 --disable-pip-version-check"

# Default index first, then two mirrors. A blocked or slow route to
# files.pythonhosted.org is common on mobile networks, and a mirror is often the
# difference between working and not.
install_all() {
  pip install --quiet $PIP_FLAGS -r "$FILTERED" && return 0
  for mirror in "https://pypi.tuna.tsinghua.edu.cn/simple" \
                "https://mirrors.aliyun.com/pypi/simple"; do
    warn "Trying a mirror: $mirror"
    pip install --quiet $PIP_FLAGS --index-url "$mirror" -r "$FILTERED" && return 0
  done
  return 1
}

if install_all; then
  ok "dependencies installed"
else
  warn "The batch install still failed. Trying one package at a time to name it."
  while IFS= read -r pkg; do
    [ -z "$pkg" ] && continue
    pip install --quiet $PIP_FLAGS "$pkg" >/dev/null 2>&1 \
      || warn "could not install $pkg"
  done < "$FILTERED"
fi
rm -f "$FILTERED"

# ---- verify, by importing, not by trusting pip's exit code ----------------
echo ""
say "Checking that she can actually start"
if python -m harmony.deps; then
  ok "all required packages import"
else
  echo ""
  bad "She cannot start yet. The packages above are missing."
  echo ""
  echo "  Run the doctor for the full picture:"
  echo "     bash phone-doctor.sh"
  echo ""
  echo "  Or by hand:"
  echo "     source .venv/bin/activate"
  echo "     pip install --retries 5 --timeout 60 -r requirements-phone.txt"
  echo ""
  echo "  If numpy or cryptography fail to build, install them from Termux:"
  echo "     pkg install python-numpy python-cryptography"
  echo ""
  exit 1
fi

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
