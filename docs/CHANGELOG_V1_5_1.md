# DataCenter IQ — Changelog v1.5.1

**Release:** `v1.5.1` — Engineering Intelligence Integrity & Demonstration Readiness  
**Engine Version:** `1.5.1-verified`  
**Base Commit:** `a442495` (`v1.5.0`)

## Summary of P0 & P1 Integrity Upgrades

1. **Data-Driven Unified 9-Part Contract (`backend/app/domain/engineering_contract.py`)**
   - Removed all hardcoded project-specific calculation defaults; assessments read strictly from `project.engineering_inputs` and live `project.evidence` measurements.
   - Added typed `InputProvenance` (`source_entity`, `source_record`, `source_revision`, `source_timestamp`, `unit`, `origin`, `validation_status`).
   - Missing inputs fail closed (`status="MISSING_INPUTS"`) with explicit `missing_information`.
   - Disk-backed SHA-256 verification (`verify_evidence_digest`): reports `VERIFIED` / `HASH_MISMATCH` when file exists on disk, otherwise explicitly `UNVERIFIED` (never trusts regex format alone).
   - Added reproducible `input_snapshot_hash`, `requirement_revision`, `evaluation_timestamp`, and strict 5-flag separation (`calculation_mathematically_acceptable`, `requirement_compliant`, `evidence_verified`, `engineering_reviewed`, `human_approved=False`).

2. **Entity-Based Requirements Traceability (`backend/app/engines/traceability.py`)**
   - Removed `_CALC_LINKS_BY_REQ` and all synthetic commissioning strings.
   - Links only to registered `calculation_executions`, `commissioning_executions`, `evidence`, findings, risks, gates, and `verification_method` rules (supporting `INSPECTION_ONLY` and `DOCUMENT_BASELINE_REVIEW`).
   - Detects duplicate evidence refs, orphaned calculations/commissioning executions, invalid SHA-256, and `REVISION_MISMATCH`.

3. **Data-Driven Dependency Graph (`backend/app/engines/dependencies.py`)**
   - Moved `DC-001` dependency rules into `data/synthetic/dc001/dc001_seed.json` (`dependency_rules`).
   - Dynamically evaluates `activation_condition`, detects circular cycles, shared dependencies, orphaned nodes, critical paths, missing evidence refs, and live root-cause blast-radius recalculation on resolution.

4. **Reference-Validated Pump Solver (`backend/app/engines/mechanical.py`)**
   - Added tabular curve parsing (`pump_curve_points`) with piecewise-linear bisection alongside quadratic curves, rejecting empty/non-increasing-Q/non-decreasing-H curves and blocking extrapolation beyond bounds.
   - Added `component_loss_kpa`, AOR + BEP envelopes, fluid density/viscosity/temperature/glycol fields, VFD affinity scaling (`speed_ratio`), parallel/series arrangements (`pump_count`, `arrangement`), convergence metadata (`solver_method`, `iterations`, `residual_kpa`), and mandatory `synthetic_demo_curve` labeling.

5. **Event-Driven 9-State Lifecycle Traces (`backend/app/engines/dependencies.py`)**
   - Replaced narrative templates with event-sourced traces from `project.lifecycle_events` across all 9 explicit states (`DETECTED` → `APPROVED_CLOSURE`); unrecorded stages remain explicitly `MISSING`.

6. **Browser Cache-Busting, Identity & UI Badges (`docs/index.html`, `docs/assets/app.js`)**
   - Added `?v=1.5.1` cache-busting query params on CSS/JS assets, visible `v1.5.1`, commit SHA, runtime mode, and `SYNTHETIC DC-001` badges in the header, and provenance legend chips.

## Verification Results

- **Ruff (`ruff check app tests`):** `All checks passed!` (0 errors)
- **Pytest (`pytest -q`):** **194 passed, 1 warning** (184 existing + 10 comprehensive v1.5.1 integrity tests)
- **JS Syntax (`node --check docs/assets/app.js`):** `OK`
- **Canonical-LF Manifest Parity (`scripts/verify_release_parity.py`):** **PASSED (5/5 files match)**
