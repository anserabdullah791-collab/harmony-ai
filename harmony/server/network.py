"""
Network access for Harmony.

Harmony normally lives at localhost:8420 on the MacBook. To use her from a
phone on the same Wi-Fi she also listens on the local network, and because
mobile browsers refuse microphone access over plain HTTP, Harmony generates
her own TLS certificate and serves HTTPS.

The certificate is self-signed, so the phone shows a warning once. After it is
accepted, the browser treats the page as secure and the microphone works.
"""

from __future__ import annotations

import base64
import io
import ipaddress
import platform
import socket
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import config

CERT_DIR = config.DATA_DIR / "certs"
CERT_PATH = CERT_DIR / "harmony-cert.pem"
KEY_PATH = CERT_DIR / "harmony-key.pem"


def local_ip() -> Optional[str]:
    """Best guess at the MacBook's address on the local network."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


def all_local_ips() -> List[str]:
    """Every usable IPv4 address this machine answers on."""
    found: List[str] = []

    primary = local_ip()
    if primary:
        found.append(primary)

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in found:
                found.append(ip)
    except socket.gaierror:
        pass

    return [ip for ip in found if not ip.startswith("127.")]


def mdns_name() -> Optional[str]:
    """
    The Mac's Bonjour name, e.g. "abdullahs-macbook.local".

    This is the answer to "any router". A LAN IP changes when the router hands
    out a different lease, or when the boss joins a different network. The
    .local name is resolved by mDNS on the local link itself, so it keeps
    working across routers, DHCP changes and reconnects with no configuration.
    """
    if platform.system() != "Darwin":
        return None

    try:
        out = subprocess.run(
            ["scutil", "--get", "LocalHostName"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
    except (subprocess.SubprocessError, FileNotFoundError, OSError):
        return None

    if not out:
        return None
    return out if out.endswith(".local") else f"{out}.local"


def ensure_certificate() -> bool:
    """
    Create the self-signed certificate if it is missing or does not cover the
    current addresses. Returns True when a usable certificate exists.
    """
    CERT_DIR.mkdir(parents=True, exist_ok=True)

    if CERT_PATH.exists() and KEY_PATH.exists():
        if _cert_covers_current_ips():
            return True

    ips = ["127.0.0.1"] + all_local_ips()
    san_parts = ["DNS:localhost", "DNS:harmony.local"]
    for ip in ips:
        try:
            ipaddress.ip_address(ip)
            san_parts.append(f"IP:{ip}")
        except ValueError:
            continue
    san = ",".join(san_parts)

    cmd = [
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", str(KEY_PATH), "-out", str(CERT_PATH),
        "-days", "3650", "-subj", "/CN=Harmony AI",
        "-addext", f"subjectAltName={san}",
        "-addext", "basicConstraints=critical,CA:TRUE",
        "-addext", "keyUsage=critical,digitalSignature,keyEncipherment,keyCertSign",
    ]

    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=60)
        KEY_PATH.chmod(0o600)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _cert_covers_current_ips() -> bool:
    """Quick check that the existing cert mentions today's addresses."""
    try:
        text = CERT_PATH.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    for ip in all_local_ips():
        if ip not in text:
            return False
    return True


def cert_files() -> Optional[Dict[str, str]]:
    """Paths to the certificate and key, if TLS is usable."""
    if CERT_PATH.exists() and KEY_PATH.exists():
        return {"ssl_certfile": str(CERT_PATH), "ssl_keyfile": str(KEY_PATH)}
    return None


def base_url(scheme: str = "https") -> str:
    port = int(config.get("port", 8420))
    ip = local_ip() or "127.0.0.1"
    return f"{scheme}://{ip}:{port}"


def access_info() -> Dict[str, Any]:
    """Everything the dashboard and the terminal need to reach Harmony."""
    port = int(config.get("port", 8420))
    ip = local_ip()
    tls = bool(config.get("https", True)) and cert_files() is not None

    scheme = "https" if tls else "http"
    lan_url = f"{scheme}://{ip}:{port}" if ip else None

    host = mdns_name()
    mdns_url = f"{scheme}://{host}:{port}" if host else None

    return {
        "lan_ip": ip,
        "port": port,
        "https": tls,
        "lan_url": lan_url,
        "mdns_name": host,
        "mdns_url": mdns_url,
        "local_url": f"{scheme}://localhost:{port}",
        "other_ips": all_local_ips(),
        "cert_path": str(CERT_PATH) if CERT_PATH.exists() else None,
        "qr_svg": _qr_data_uri(lan_url) if lan_url else None,
    }


def _qr_data_uri(url: str) -> Optional[str]:
    """A small QR code for the LAN URL, as an inline SVG data URI."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return None

    try:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
        buf = io.BytesIO()
        img.save(buf)
        encoded = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/svg+xml;base64,{encoded}"
    except Exception:
        return None


def terminal_banner() -> str:
    """A friendly block printed when Harmony starts."""
    info = access_info()
    lines = [
        "",
        "  ┌─────────────────────────────────────────────────────┐",
        "  │  Harmony is awake                                   │",
        "  └─────────────────────────────────────────────────────┘",
        "",
        f"  This Mac     {info['local_url']}",
    ]
    if info.get("mdns_url"):
        lines.append(f"  Any network  {info['mdns_url']}")
    if info["lan_url"]:
        lines.append(f"  Your phone   {info['lan_url']}")
        lines.append("")
        lines.append("  Open that phone address in Safari or Chrome once,")
        lines.append("  accept the certificate warning, and the microphone")
        lines.append("  will work.")
    else:
        lines.append("  Your phone   connect this Mac to Wi-Fi to enable it")

    if not info["https"]:
        lines.append("")
        lines.append("  Note: HTTPS is off, so phone microphones will be blocked.")
        lines.append("  Run ./run.sh --secure to generate a certificate.")

    lines.append("")
    return "\n".join(lines)
