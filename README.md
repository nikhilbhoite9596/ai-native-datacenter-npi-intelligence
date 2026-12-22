# DataCenter IQ

*AI-Native Infrastructure Engineering Intelligence*

**Live Interactive Workbench (GitHub Pages):** [https://nikhilbhoite9596.github.io/ai-native-datacenter-npi-intelligence/](https://nikhilbhoite9596.github.io/ai-native-datacenter-npi-intelligence/)

**AI-Native Data Center NPI & Infrastructure Intelligence** — a modular-monolith engineering platform combining deterministic calculations, structured commissioning workflows, evidence traceability, risk management, fail-closed governance, and orchestrated AI analysis.

## Phase 0 Foundation (Implemented & Verified)

- **Architecture & ADRs (`docs/`)**: System architecture, database/API contracts, ADR-001 (modular monolith & fail-closed governance), and the 14-day MVP execution plan.
- **Typed Domain Contracts (`backend/app/domain/`, `backend/app/schemas/`)**: Strict Pydantic v2 schemas with explicit `VerificationStatus` (`VERIFIED`, `NOT_VERIFIED`, `FAILED`, `BLOCKED`, `PENDING`, `NOT_APPLICABLE`), L1–L5 commissioning levels, UTC timestamp enforcement, and SHA-256 evidence digests.
- **Database Layer (`backend/app/db/`)**: PostgreSQL-ready SQLAlchemy 2.0 ORM models (`models.py`), canonical DDL (`schema.sql`), and a zero-config SQLite repository (`repository.py`) for immediate local development and CI tests.
- **Deterministic Readiness & Fail-Closed Governance (`backend/app/engines/`, `backend/app/governance/`)**: Detects missing evidence, incomplete commissioning runs, spec revision mismatches, expired calibration, out-of-spec measurements, and conflicting evidence revisions—never silently passing missing requirements and never allowing autonomous AI approvals.
- **Versioned FastAPI Service (`backend/app/main.py`, `backend/app/api/v1/routes.py`)**: Full `/api/v1/` endpoints for projects, assets, suppliers, requirements, evidence, risks, readiness evaluation, human approvals, and immutable audit events.
- **Comprehensive Synthetic Dataset (`data/synthetic/dc001/dc001_seed.json`)**: Fictional `DC-001` program with all 7 intentional failure modes (missing evidence, failed thermal validation, supplier NCR, electrical headroom constraint, thermal risk, commissioning deficiency, and conflicting hardware revisions).

## v1.1 Deep Engineering Calculations & Eval Suite (Implemented & Verified)

- **Advanced Electrical Engine (`POST /api/v1/calculations/electrical/advanced`)**: Extends N+1 capacity checks with IEEE 519 synthetic harmonic limits (`V_THD <= 3.0%`, `I_TDD <= 5.0%`), short-circuit AIC interrupting margin (`>= 15%`), and ambient temperature busbar derating. Preserves legacy `POST /api/v1/calculations/electrical`.
- **Advanced Thermal & Liquid-Cooling Engine (`POST /api/v1/calculations/thermal/advanced`)**: Extends flow/ΔT/capacity envelope checks with selectable ASHRAE liquid-cooling classes (`W17`, `W27`, `W32`, `W45`), CDU secondary-loop ΔP vs. pump head margin (`kPa`), and hydrostatic/pneumatic leak-test pressure-decay checks. Preserves legacy `POST /api/v1/calculations/thermal`.
- **Live OpenAI Agent Mode & Hardened Critic (`backend/app/agents/orchestrator.py`)**: Uses `deterministic-grounded-local` by default when `OPENAI_API_KEY` is unset, optionally switches to `openai-grounded-live` with strict timeout and typed Pydantic parsing when configured (with automatic deterministic fallback), and scans evidence `title`, `description`, and `raw_content` for multi-line, case-varied, and role-spoofing prompt-injection payloads with zero gate overrides.
- **Automated Verification**: `ruff check app tests` (`All checks passed!`) and `pytest -v` (**201 passed** across core readiness, NPI, supplier CAPA, mechanical, G0–G6 lifecycle gates, v1.1 eval suite, v1.2 engineering validation, v1.4 fail-closed/integration, v1.4.1 release manifest parity, v1.5.0 unified contracts, v1.5.1 integrity verification, and v1.5.2 final closure tests).

## v1.5.2 Final Engineering Integrity Closure (Hiring-Panel Release)

- **Shared Canonical Evidence-Integrity Service (`backend/app/domain/evidence_integrity.py`):** Unified across `engineering_contract.py`, `traceability.py`, `dependencies.py`, lifecycle traces, and `supplier_evidence.py` with exact statuses (`VERIFIED`, `HASH_MISMATCH`, `MISSING_ARTIFACT`, `INVALID_FORMAT`, `REVISION_MISMATCH`, `UNVERIFIED`, `SUPERSEDED`). Never trusts a 64-hex string alone as `VERIFIED`.
- **Requirement-Bound Calculations (`backend/app/engines/traceability.py`):** Validates `asset_id`, `requirement_revision`, `engine_version`, and `input_snapshot_hash`, failing closed on `REVISION_MISMATCH`, `ASSET_MISMATCH`, or `STALE_EXECUTION`.
- **Three-Valued Dependency Graph & Topological DP Critical Path (`backend/app/engines/dependencies.py`):** Evaluates `ACTIVE | INACTIVE | UNKNOWN` conditions and computes $O(V + E)$ topological DP critical paths (explicitly flagging cycles).
- **Event-Sourced Lifecycle Validation:** Zero trace-ID string matching; validates all 9 states against AI approval attempts, duplicate event IDs, unverified closures, missing evidence, and inconsistent timestamps.
- **Pump Solver Convergence & Threshold Provenance:** Adds explicit `converged: bool` / `residual_tolerance_kpa` fail-closed validation and traceable `ThresholdProvenance` records (`UNRESOLVED_CRITERIA` on missing criteria). See [docs/CHANGELOG_V1_5_2.md](docs/CHANGELOG_V1_5_2.md) for Known Limitations and the **8–10 Minute Hiring-Panel Demo Script**.

## v1.5.1 Engineering Intelligence Integrity & Demonstration Readiness

- **Data-Driven 9-Part Contract (`engine_version: "1.5.1-verified"`):** Removed hardcoded project-specific calculation defaults; every input carries typed `InputProvenance` (`MEASURED | SPECIFIED | DERIVED | ASSUMED`). Missing inputs fail closed (`MISSING_INPUTS`). Evidence SHA-256 digests are checked against disk when available, otherwise marked `UNVERIFIED` (never assumed valid from format alone). Separates `calculation_mathematically_acceptable`, `requirement_compliant`, `evidence_verified`, `engineering_reviewed`, and `human_approved` (`False`).
- **Entity-Based Requirements Traceability:** Removed `_CALC_LINKS_BY_REQ`; links solely to registered `calculation_executions`, `commissioning_executions`, `evidence`, findings, risks, gates, and `verification_method` rules with explicit statuses (`VERIFIED`, `MISSING`, `NOT_EXECUTED`, `FAILED`, `REVISION_MISMATCH`, `PENDING_REVIEW`, `HUMAN_APPROVAL_REQUIRED`). Detects duplicate evidence refs and orphaned executions.
- **Data-Driven Cross-Domain Dependency Graph:** Reads `dependency_rules` from project seed, evaluates `activation_condition` dynamically, detects cycles, shared dependencies, orphaned nodes, critical paths, and recalculates blast radius when upstream root causes resolve.
- **Event-Driven 9-State Lifecycle Traces:** Constructed strictly from `lifecycle_events` across `DETECTED → INVESTIGATING → ACTION_ASSIGNED → IMPLEMENTED → AWAITING_VERIFICATION → VERIFICATION_FAILED → VERIFIED → AWAITING_HUMAN_APPROVAL → APPROVED_CLOSURE`, keeping unrecorded stages explicitly `MISSING`.
- **Reference-Validated Pump Solver:** Adds tabular OEM curve parsing (`pump_curve_points`) with piecewise-linear bisection, invalid/non-decreasing curve rejection, extrapolation blocking, AOR + BEP envelopes, VFD affinity scaling (`speed_ratio`), parallel/series pumps, convergence metadata (`method`, `iterations`, `residual_kpa`), and mandatory `synthetic_demo_curve` labeling.

## v1.5.0 Engineering Integrity & Cross-Domain Intelligence

- **Unified 9-Part Engineering Assessment Contract (`GET /api/v1/projects/{project_id}/engineering-assessments`):** Standardized Pydantic v2 model `UnifiedEngineeringAssessment` across Electrical (`SWG-001`, `UPS-001`), Thermal (`CDU-001`), and Mechanical (`MECH-*`) systems (`engine_version: "1.5.0-unified"`), separating `calculation_mathematically_acceptable` from `engineering_approved: false` (`advisory_only: true`).
- **Pump-Curve vs. System-Curve Operating Point Solver (`POST /api/v1/calculations/mechanical/pump-operating-point`):** Analytically solves $Q_{\text{op}} = \sqrt{(H_0 - H_s)/(A + K)}$, verifies BEP operating window, enforces $\text{NPSH}_a \ge \text{NPSH}_r + 0.5\text{ m}$, flags glycol viscosity/density derating warnings, and returns a `UnifiedEngineeringAssessment` with exact interactive JS formula parity.
- **Direct Requirements Traceability (`GET /api/v1/projects/{project_id}/traceability`):** Builds end-to-end chains `REQ-* → Asset → Calculations → Commissioning Tests → SHA-256 Evidence → Findings/Risks → Impacted Gates (G0–G6) → Approval Status → trace_complete`.
- **Cross-Domain Dependency Intelligence (`GET /api/v1/projects/{project_id}/dependencies`):** Computes directed root-cause blockers vs. downstream cascading blast radius across electrical, mechanical, thermal, supplier, commissioning, and G0–G6 governance domains.
- **7-Step End-to-End Issue Lifecycle Trace (`GET /api/v1/projects/{project_id}/lifecycle-trace`):** Structured flagship traces for `CDU-001 / MECH-PIP-001` and `UPS-001 / SWG-001 / DEF-001` from Detection through Human-Only Approval Gate.
- **Canonical-LF SHA-256 Parity:** `scripts/generate_release_manifest.py` and `scripts/verify_release_parity.py` normalize line endings to canonical LF before hashing (`hash_mode: "canonical-lf"`), ensuring identical digests across Windows, Linux CI, and GitHub Pages.

## v1.4.1 Release Hardening & Deployment Parity

- **Release Manifest & Parity Verification:** `scripts/generate_release_manifest.py` emits `docs/release_manifest.json` with version, commit SHA, UTC release timestamp, verified test count, and SHA-256 hashes of all published `docs/` artifacts; `scripts/verify_release_parity.py` verifies local or `--live-url` GitHub Pages deployment parity (exiting non-zero on mismatch).
- **Clickable Release-Info Modal:** Clicking the `v1.4.1` pill in the sidebar or footer displays release metadata, active runtime mode (`LIVE_API` vs. `STATIC_DEMO`), calculation engine version (`1.4.0-validated`), verified test count, and artifact SHA-256 hashes.
- **Health Endpoint Metadata:** `GET /api/v1/health` exposes `version` (`1.4.1`), `commit_sha`, and `engine_version` (`1.4.0-validated`).

## v1.4.0 Engineering Integrity & Full-Stack Integration

- **Fail-Closed Defaults (`E-01`, `T-01`, `M-01`, `E-02`):** Electrical study-completeness flags and thermal leak-test `temp_stabilized` default to `False`; Mechanical enforces strict 64-hex SHA-256 array parity; legacy calc routes marked `deprecated=True` in OpenAPI while remaining backward-compatible; validated endpoints emit `engine_version: "1.4.0-validated"`.
- **Dual-Mode Frontend ↔ FastAPI Integration:** FastAPI serves `docs/index.html` and `docs/assets/` directly at `/` and `/assets`. In `LIVE_API` mode, the UI executes validated backend calcs, persists approvals/audit events, and supports live evidence ingestion. In `STATIC_DEMO` mode (GitHub Pages), it displays `STATIC SNAPSHOT MODE (GitHub Pages)` and runs exact v1.4 formula-parity JS fallback calculations.

## Quick Start (Windows PowerShell)

```powershell
# Unpack into your local folder: C:\Users\nikhi\Desktop\Data Center - Process Enginner
Set-Location "C:\Users\nikhi\Desktop\Data Center - Process Enginner\datacenter-iq\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Run Phase 0 unit & API integration tests
pytest -v

# Start local FastAPI server (auto-seeds DC-001 into local SQLite fallback)
uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000/docs` for interactive OpenAPI documentation, or start PostgreSQL + Backend via Docker:

```powershell
Set-Location "C:\Users\nikhi\Desktop\Data Center - Process Enginner\datacenter-iq"
docker compose up --build
```
