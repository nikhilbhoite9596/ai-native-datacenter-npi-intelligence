"""Generate docs/release_manifest.json with SHA-256 hashes of published docs/ assets.

Usage:
    backend\\.venv\\Scripts\\python.exe scripts/generate_release_manifest.py --pytest-count 171
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "docs" / "release_manifest.json"
TRACKED_FILES = [
    "docs/index.html",
    "docs/assets/tokens.css",
    "docs/assets/app.css",
    "docs/assets/app.js",
    "docs/dc001_snapshot.json",
]


def _canonical_lf_bytes(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(_canonical_lf_bytes(path.read_bytes())).hexdigest()


def _git_sha(short: bool) -> str:
    cmd = ["git", "rev-parse", "--short", "HEAD"] if short else ["git", "rev-parse", "HEAD"]
    try:
        return subprocess.check_output(cmd, cwd=str(ROOT), text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate DataCenter IQ release manifest.")
    parser.add_argument("--version", default="1.5.0")
    parser.add_argument("--engine-version", default="1.5.0-unified")
    parser.add_argument("--pytest-count", type=int, default=172)
    parser.add_argument("--ruff-errors", type=int, default=0)
    args = parser.parse_args()

    files_manifest: dict[str, dict[str, object]] = {}
    for rel in TRACKED_FILES:
        fp = ROOT / rel
        if not fp.exists():
            raise FileNotFoundError(f"Missing expected release artifact: {fp}")
        canon = _canonical_lf_bytes(fp.read_bytes())
        files_manifest[rel] = {
            "sha256": hashlib.sha256(canon).hexdigest(),
            "bytes": len(canon),
        }

    manifest = {
        "version": args.version,
        "engine_version": args.engine_version,
        "hash_mode": "canonical-lf",
        "commit_sha_short": _git_sha(short=True),
        "commit_sha": _git_sha(short=False),
        "release_date_utc": datetime.now(UTC).isoformat(),
        "pytest_count": args.pytest_count,
        "ruff_errors": args.ruff_errors,
        "files": files_manifest,
    }

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {MANIFEST_PATH} (v{args.version}, {len(files_manifest)} files)")


if __name__ == "__main__":
    main()
