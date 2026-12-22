# DataCenter IQ — v1.4.0 Changelog (Engineering Integrity, Fail-Closed Fixes & Full-Stack Integration)

## Workstream A — Fail-Closed Engineering Defects Fixed (P0)
- **E-01 (`backend/app/engines/electrical.py`):** Changed `short_time_withstand_verified`, `peak_withstand_verified`, `coordination_study_verified`, and `arc_flash_study_verified` defaults from `True` to `False` so omitted studies fail closed.
- **T-01 (`backend/app/engines/thermal.py`):** Changed `temp_stabilized` default from `True` to `False` so omitted stabilization records fail closed; emphasized pure-water vs. glycol warning; accurately relabeled hydraulic check as `PRESSURE_HEAD_MARGIN_ASSESSMENT`.
- **M-01 (`backend/app/engines/mechanical.py`):** Enforced strict SHA-256 evidence hash parity (exact array length match, 64 lowercase hex validation, registry digest equality). Empty, missing, extra, or malformed hashes now fail closed (`CRITICAL_BLOCK`).
- **E-02 (`backend/app/api/v1/routes.py`, `electrical.py`, `thermal.py`):** Marked legacy `/calculations/electrical`, `/electrical/advanced`, `/thermal`, and `/thermal/advanced` endpoints `deprecated=True` (backward-compatible), bumped app version to `1.4.0`, and added `engine_version: "1.4.0-validated"` and `calculation_provenance: "deterministic-backend-v1.4"` to validated responses.

## Workstream B — Real Frontend ↔ FastAPI Integration & Formula Parity (P0)
- **FastAPI Serves v1.4.0 UI (`backend/app/main.py`):** Mounted `docs/assets` at `/assets`, served `docs/index.html` at `/`, and served `docs/dc001_snapshot.json` at `/dc001_snapshot.json`.
- **Dual-Mode Runtime Detection (`docs/assets/app.js`):** Probes `/api/v1/health` on startup:
  - `LIVE_API`: Displays green `LIVE API CONNECTED` badge; calls live `/api/v1/calculations/electrical/validated` & `/thermal/validated`, persists approvals via `/api/v1/projects/DC-001/assets/{asset_id}/approvals`, refreshes server audit events, and enables live evidence ingestion (`POST /api/v1/projects/DC-001/evidence`).
  - `STATIC_DEMO` (GitHub Pages): Displays `STATIC SNAPSHOT MODE (GitHub Pages)`, relabels audit log as `Local Governance Simulation (Session-Only — Connect FastAPI for Persistent Audit)` (removing `"Immutable"`), and runs exact v1.4.0 JS formula-parity fallback calculations (IEEE 519 class/`Isc:IL` bands, 4 unchecked study flags, temperature-dependent pure-water `Cp(T)`/`density(T)`, hydraulic + filter + fouling margin, unchecked `temp_stabilized`).

## Workstream C — UX, Accessibility & Honesty Hardening (P1)
- **UX-01:** Fixed commissioning handover checklist so each item renders its own `h.complete` verification state independently of `live.blocked`.
- **WCAG AA Contrast:** Raised dark-theme `--text-dim` from `#64748B` to `#94A3B8` in `docs/assets/tokens.css`.
- **Distinct Executive Dashboard:** Built dedicated `Overview → Executive Dashboard` view (program health, schedule impact, supplier exposure, top 3 decisions, readiness trajectory chart).
- **Collapsible Sidebar Groups & Supplier Table Controls:** Added per-group collapse/expand toggles plus Supplier search, status filter, and clickable sorting.
- **Honest AI Architecture Labeling:** Labeled 3-layer pipeline (`Deterministic Domain Analysts` → `Optional LLM Executive Synthesis` → `Rule-Based Independent Critic`) with active source indicator (`Live FastAPI` vs. `Static Snapshot`).
- **Release Parity Stamp:** Displays `v1.4.0`, snapshot timestamp, and active runtime mode across header & footer with all Nikhil Bhoite watermarks preserved.

## Verification
- **`ruff check app tests`:** `All checks passed!` (0 errors)
- **`pytest -q`:** **169 passed, 1 warning** (`StarletteDeprecationWarning`) in 4.14s (8 new tests in `backend/tests/test_v1_4_integrity_integration.py`).
- **Docs Reconciled:** `README.md`, `docs/engineering/engineering_validation_review.md`, `docs/design/DESIGN_SYSTEM.md`, and `docs/CHANGELOG_V1_4.md` all aligned to `v1.4.0` and `169` tests.
