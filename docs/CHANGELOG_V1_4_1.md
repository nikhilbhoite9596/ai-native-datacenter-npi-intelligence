# DataCenter IQ — v1.4.1 Changelog (Release Hardening & Deployment Parity)

## Summary
Hardened release transparency and automated SHA-256 deployment verification without altering the v1.4.0 enterprise UI, engineering formulas, or Nikhil Bhoite watermarks.

## Changes
1. **Release Manifest & Parity Scripts:**
   - Added `scripts/generate_release_manifest.py` to generate `docs/release_manifest.json` with `version` (`1.4.1`), short + full `commit_sha`, `release_date_utc`, `pytest_count` (`172`), `ruff_errors` (`0`), and SHA-256 hashes of `docs/index.html`, `docs/assets/tokens.css`, `docs/assets/app.css`, `docs/assets/app.js`, and `docs/dc001_snapshot.json`.
   - Added `scripts/verify_release_parity.py` supporting both local `docs/` and `--live-url` GitHub Pages verification, exiting non-zero on any hash mismatch.
2. **Visible Release-Information Panel:**
   - Made the `v1.4.1` pill in both the sidebar and footer clickable to open the **Release & Deployment Parity Manifest** modal showing release version, commit SHA, release date, runtime mode (`LIVE_API` vs. `STATIC_DEMO`), calculation engine version (`1.4.0-validated`), verified test count, and artifact SHA-256 hashes (loaded from `./release_manifest.json` with offline fallback).
3. **Backend Health Metadata:**
   - Updated `backend/app/core/config.py` (`app_version = "1.4.1"`).
   - Updated `GET /api/v1/health` in `backend/app/api/v1/routes.py` to expose `version`, `commit_sha`, and `engine_version`.
4. **Automated Verification:**
   - Added 3 new tests in `backend/tests/test_v1_4_integrity_integration.py` covering `/api/v1/health` metadata, on-disk `docs/release_manifest.json` SHA-256 parity, and HTTP fail-closed defaults on omitted electrical/thermal flags.
   - Updated `README.md` with positioning subtitle *AI-Native Infrastructure Engineering Intelligence* and exact test count (`172 passed`).

## Verification Results
- **`scripts/verify_release_parity.py`:** `5/5 files match (PASS)`
- **`ruff check app tests`:** `All checks passed!` (0 errors)
- **`pytest -q`:** **172 passed, 1 warning** (`StarletteDeprecationWarning`)
