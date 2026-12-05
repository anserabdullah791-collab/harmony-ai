#!/usr/bin/env bash
# Harmony AI — installer for macOS
set -euo pipefail

BLUE='\033[0;34m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

say()  { echo -e "${BLUE}▸${NC} $1"; }
ok()   { echo -e "${GREEN}✓${NC} $1"; }
warn() { echo -e "${YELLOW}!${NC} $1"; }
die()  { echo -e "${RED}✗${NC} $1"; exit 1; }

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo ""
echo "  ◈  Harmony AI — installer"
echo "     Personal assistant for Abdullah Anser"
echo ""

# ── Python ────────────────────────────────────────────────
if ! command -v python3 >/dev/null 2>&1; then
  die "Python 3 is required. Install it from https://python.org and run this again."
fi
PYVER="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
say "Python $PYVER detected"

if python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)'; then
  ok "Python version is fine"
else
  die "Harmony needs Python 3.10 or newer."
fi

# ── Virtual environment ───────────────────────────────────
if [ ! -d ".venv" ]; then
  say "Creating virtual environment"
  python3 -m venv .venv
fi
ok "Virtual environment ready"

# shellcheck disable=SC1091
source .venv/bin/activate

say "Installing dependencies (this takes a minute the first time)"
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt
ok "Dependencies installed"

# ── Voice model ───────────────────────────────────────────
say "Fetching Harmony's voice model (26 MB, one time)"
python -m harmony.voice.download_model || warn "Model skipped — Harmony will use her lighter built-in voice engine"

# ── TLS for phone access ──────────────────────────────────
say "Creating a certificate so your phone can use the microphone"
python3 - <<'PYCERT'
from harmony.server import network
if network.ensure_certificate():
    info = network.access_info()
    print(f"  Phone address   : {info['lan_url'] or 'connect to Wi-Fi'}")
else:
    print("  Could not create a certificate. Phone microphone will be blocked.")
PYCERT
ok "Certificate ready"

# ── Config ────────────────────────────────────────────────
if [ ! -f ".env" ]; then
  cp .env.example .env
  ok "Created .env from template (optional keys)"
else
  warn ".env already exists, leaving it alone"
fi

python3 - <<'PY'
from harmony import config
config.ensure_directories()
cfg = config.load_config()
print(f"  Download folder : {cfg['download_dir']}")
print(f"  Workspace folder: {cfg['workspace_dir']}")
PY
ok "Folders ready"

# ── Optional macOS service ────────────────────────────────
if [ "${1:-}" = "--service" ]; then
  if [ "$(uname)" != "Darwin" ]; then
    warn "Launch agent install is macOS only, skipping"
  else
    PLIST="$HOME/Library/LaunchAgents/com.harmony.ai.plist"
    mkdir -p "$HOME/Library/LaunchAgents"
    cat > "$PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.harmony.ai</string>
  <key>ProgramArguments</key>
  <array>
    <string>$ROOT/.venv/bin/python</string>
    <string>-m</string>
    <string>harmony</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$ROOT/harmony.out.log</string>
  <key>StandardErrorPath</key><string>$ROOT/harmony.err.log</string>
</dict>
</plist>
PLISTEOF

    launchctl unload "$PLIST" >/dev/null 2>&1 || true
    launchctl load "$PLIST"
    ok "Harmony registered as a login service"
    echo "    Stop it with: ./run.sh --uninstall-service"
  fi
fi

echo ""
ok "Installation complete"
echo ""
echo "  Start Harmony:   ./run.sh"
echo "  On this Mac:     https://localhost:8420"
echo "  On your phone:   open the address Harmony prints at startup"
echo ""
