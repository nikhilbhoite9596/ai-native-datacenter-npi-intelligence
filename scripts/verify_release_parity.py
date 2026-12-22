"""Verify local docs/ (or live GitHub Pages URL) SHA-256 parity against docs/release_manifest.json.

Usage:
    backend\\.venv\\Scripts\\python.exe scripts/verify_release_parity.py
    backend\\.venv\\Scripts\\python.exe scripts/verify_release_parity.py --live-url https://nikhilbhoite9596.github.io/ai-native-datacenter-npi-intelligence/
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "docs" / "release_manifest.json"


def _sha256_bytes(data: bytes) -> str:
    canon = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(canon).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify DataCenter IQ release SHA-256 parity.")
    parser.add_argument("--live-url", default="", help="Optional deployed GitHub Pages base URL.")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    files: dict[str, dict[str, object]] = manifest["files"]
    live_base = args.live_url.rstrip("/")
    mismatches = 0

    target_label = live_base if live_base else "local docs/"
    print(f"Verifying release v{manifest['version']} parity against {target_label}:")

    for rel, meta in files.items():
        expected = str(meta["sha256"])
        try:
            if live_base:
                subpath = rel.removeprefix("docs/")
                url = f"{live_base}/{subpath}"
                with urllib.request.urlopen(url, timeout=10) as resp:
                    actual_bytes = resp.read()
            else:
                actual_bytes = (ROOT / rel).read_bytes()
        except (OSError, urllib.error.URLError) as exc:
            print(f"  [FAIL] {rel}: unable to read ({exc})")
            mismatches += 1
            continue

        actual = _sha256_bytes(actual_bytes)
        if actual == expected:
            print(f"  [PASS] {rel} ({actual[:12]}...)")
        else:
            print(f"  [FAIL] {rel}: expected {expected[:12]}..., got {actual[:12]}...")
            mismatches += 1

    if mismatches:
        print(f"Parity check FAILED ({mismatches} mismatch(es)).")
        return 1
    print(f"Parity check PASSED ({len(files)}/{len(files)} files match).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
