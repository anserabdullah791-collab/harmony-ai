#!/data/data/com.termux/files/usr/bin/bash
# Harmony AI — phone doctor.
#
# One script that answers "why will she not start" instead of leaving him to
# guess. Every check prints what it found and the exact command that fixes it.
set -uo pipefail

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
ok()   { printf "${GREEN}ok${NC}   %s\n" "$1"; }
warn() { printf "${YELLOW}!${NC}    %s\n" "$1"; }
bad()  { printf "${RED}x${NC}    %s\n" "$1"; }
head_() { printf "\n%s\n" "$1"; }

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
PROBLEMS=0

echo ""
echo "  Harmony AI - phone doctor"
echo "  --------------------------"

# ---- 1. where are we -----------------------------------------------------
head_ "Where this is running"
if [ -n "${PREFIX:-}" ]; then
  ok "Termux on Android"
else
  warn "Not Termux. Phone mode is meant for Termux; on a Mac use ./run.sh"
fi
ok "Repo: $ROOT"

# ---- 2. python -----------------------------------------------------------
head_ "Python"
if command -v python >/dev/null 2>&1; then
  ok "$(python -V 2>&1)"
  PYVER="$(python -c 'import sys;print("%d%02d"%sys.version_info[:2])')"
  if [ "$PYVER" -ge 313 ]; then
    ok "Very new Python: version pins had to be loosened, and they now are"
  fi
else
  bad "No python on PATH"
  echo "       fix: pkg install python"
  PROBLEMS=$((PROBLEMS+1))
fi

# ---- 3. the environment --------------------------------------------------
head_ "Python environment"
if [ ! -d ".venv" ]; then
  bad "No .venv here"
  echo "       fix: bash install-termux.sh"
  PROBLEMS=$((PROBLEMS+1))
else
  if grep -qi 'include-system-site-packages *= *true' .venv/pyvenv.cfg 2>/dev/null; then
    ok "Sees Termux's own packages (--system-site-packages)"
  else
    bad "Built WITHOUT --system-site-packages, so pkg numpy/cryptography are invisible"
    echo "       fix: bash install-termux.sh   (it rebuilds the environment)"
    PROBLEMS=$((PROBLEMS+1))
  fi
fi

# ---- 4. network ----------------------------------------------------------
head_ "Network to PyPI"
NET_ERR="$(python -c "
import urllib.request, sys
try:
    urllib.request.urlopen('https://pypi.org/simple/', timeout=8).read(1)
    print('OK')
except Exception as exc:
    print(type(exc).__name__ + ': ' + str(exc)[:90])
" 2>&1)"
if [ "$NET_ERR" = "OK" ]; then
  ok "pypi.org reachable"
else
  bad "pypi.org not reachable — $NET_ERR"
  echo "       Errno 101 means no route, not a firewall."
  echo "       fix: turn Wi-Fi or mobile data on, then run this again."
  echo "       If the browser works but this does not, restart Termux."
  PROBLEMS=$((PROBLEMS+1))
fi

# ---- 5. packages ---------------------------------------------------------
head_ "Packages she needs"
if [ -d ".venv" ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate 2>/dev/null
  DEPS_OUT="$(python -m harmony.deps 2>&1)"
  if [ $? -eq 0 ]; then
    ok "all required packages import"
  else
    bad "something is missing"
    echo "$DEPS_OUT" | sed 's/^/       /'
    PROBLEMS=$((PROBLEMS+1))
  fi
else
  warn "skipped, no environment"
fi

# ---- 5b. do Termux's shared libraries actually load? ---------------------
head_ "Termux libraries"
if [ -d ".venv" ]; then
  LIB_ERR="$(python -c "import numpy, cryptography; print('OK')" 2>&1 | tail -1)"
  if [ "$LIB_ERR" = "OK" ]; then
    ok "numpy and cryptography load"
  else
    case "$LIB_ERR" in
      *dlopen*|*"cannot locate symbol"*|*"undefined symbol"*)
        bad "installed but will not load"
        echo "       $LIB_ERR"
        echo "       A missing C++ symbol is a shared-library mismatch in Termux."
        echo "       fix: pkg upgrade -y"
        echo "            pkg install -y --reinstall python-numpy python-cryptography" ;;
      *)
        warn "not installed"
        echo "       fix: pkg install python-numpy python-cryptography" ;;
    esac
    PROBLEMS=$((PROBLEMS+1))
  fi
else
  warn "skipped, no environment"
fi

# ---- 6. Termux prebuilt numpy and cryptography ---------------------------
head_ "Termux prebuilt packages"
for pkg_name in python-numpy python-cryptography; do
  if pkg list-installed 2>/dev/null | grep -q "^${pkg_name}/"; then
    ok "$pkg_name installed"
  else
    warn "$pkg_name not installed"
    echo "       fix: pkg install $pkg_name"
  fi
done

# ---- 7. battery ----------------------------------------------------------
head_ "Android battery"
warn "Android will suspend her when the screen sleeps unless:"
echo "       Settings > Apps > Termux > Battery > Unrestricted"
echo "       Termux notification > Acquire wakelock"

# ---- 8. summary ----------------------------------------------------------
head_ "Summary"
if [ "$PROBLEMS" -eq 0 ]; then
  ok "Nothing is wrong. Start her with: bash run-phone.sh"
else
  bad "$PROBLEMS problem(s) above. Fix them in order, top to bottom."
fi
echo ""
