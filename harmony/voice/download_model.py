"""
Fetch the WeSpeaker speaker-embedding model.

Run once after install:  python -m harmony.voice.download_model

The model is a 26 MB ONNX file. It is not committed to the repository so the
repo stays light; Harmony downloads it on demand and caches it here.
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

MODEL_URL = (
    "https://huggingface.co/onnx-community/wespeaker-voxceleb-resnet34-LM"
    "/resolve/main/onnx/model.onnx"
)
TARGET = Path(__file__).parent / "models" / "wespeaker-resnet34.onnx"
EXPECTED_BYTES = 26_000_000


def _progress(block: int, block_size: int, total: int) -> None:
    if total <= 0:
        return
    done = min(block * block_size, total)
    pct = done / total * 100
    bar = "#" * int(pct / 2.5)
    sys.stdout.write(f"\r  [{bar:<40}] {pct:5.1f}%  {done/1e6:.1f}/{total/1e6:.1f} MB")
    sys.stdout.flush()


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)

    if TARGET.exists() and TARGET.stat().st_size > EXPECTED_BYTES:
        print(f"Model already present: {TARGET} ({TARGET.stat().st_size/1e6:.1f} MB)")
        return 0

    print("Downloading Harmony's speaker-embedding model…")
    print(f"  from {MODEL_URL}")

    tmp = TARGET.with_suffix(".part")
    try:
        with urllib.request.urlopen(MODEL_URL, timeout=60) as resp, open(tmp, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            block = 0
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                block += 1
                _progress(block, 65536, total)
        tmp.replace(TARGET)
    except Exception as exc:
        if tmp.exists():
            tmp.unlink()
        print(f"\nDownload failed: {exc}")
        print("Harmony will still run, using the lighter built-in voice engine.")
        return 1

    print(f"\nSaved to {TARGET} ({TARGET.stat().st_size/1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
