# DataCenter IQ — Changelog v1.5.2 (Hiring-Panel Release)

**Release:** `v1.5.2` — Final Engineering Integrity Closure & Hiring-Panel Release  
**Engine Version:** `1.5.2-verified`  
**Base Commit:** `7a8b0f4` (`v1.5.1`)

## Closure Summary

1. **Shared Canonical Evidence-Integrity Service (`backend/app/domain/evidence_integrity.py`)**
   - Single source of truth reused identically across `engineering_contract.py`, `traceability.py`, `dependencies.py`, lifecycle traces, and `supplier_evidence.py`.
   - Exact canonical statuses: `VERIFIED`, `HASH_MISMATCH`, `MISSING_ARTIFACT`, `INVALID_FORMAT`, `REVISION_MISMATCH`, `UNVERIFIED`, `SUPERSEDED`.
   - A 64-hex string alone never passes as `VERIFIED`; actual artifact bytes on disk must match registered SHA-256.

2. **Requirement-Bound Calculation Executions (`backend/app/engines/traceability.py`)**
   - Validates `calculation_execution_id`, `asset_id`, `requirement_id`, `requirement_revision`, `engine_version`, `input_snapshot_hash`, `execution_status`, `calculation_provenance`, and `supporting_evidence`.
   - Fails closed with `REVISION_MISMATCH`, `ASSET_MISMATCH`, `STALE_EXECUTION`, or `MISSING`.

3. **Three-Valued Dependency Graph & Topological DP Critical Path (`backend/app/engines/dependencies.py`)**
   - Evaluates `activation_condition` using `ACTIVE | INACTIVE | UNKNOWN` (never silently dropping unsupported/missing conditions).
   - Computes critical path via $O(V + E)$ topological dynamic programming; cycles set `critical_path_blocked_by_cycle = True` and `critical_path = []`.

4. **Event-Sourced Lifecycle Integrity (`backend/app/engines/dependencies.py`)**
   - Eliminated all trace-ID string matching; root causes derive strictly from real records (`root_cause_entities` / `source_record`).
   - Validates all 9 states (`DETECTED` → `APPROVED_CLOSURE`) flagging AI approvals, closures without verification/human gate, duplicate IDs, missing evidence, and inconsistent timestamps.

5. **Pump Solver Convergence Validation (`backend/app/engines/mechanical.py`)**
   - Enforces explicit `converged: bool` and `residual_tolerance_kpa` post-solve check; fails closed (`status="FAILED"`, `converged=False`) on non-convergence or residual excess.
   - Tags DC-001 curves explicitly as `SYNTHETIC_DEMO`.

6. **Engineering Threshold Provenance (`backend/app/domain/engineering_contract.py` & `dc001_seed.json`)**
   - Loads traceable `ThresholdProvenance` records (`value`, `unit`, `source`, `revision`, `applicable_asset`, `approval_status`, `effective_date`). Missing criteria fail closed with `status="UNRESOLVED_CRITERIA"`.

7. **Browser Identity & Verification**
   - Bumped `app_version = "1.5.2"`, `engine_version = "1.5.2-verified"`, `?v=1.5.2` cache-busting query strings, header badges (`v1.5.2`, commit SHA, runtime mode, `SYNTHETIC DC-001`), and provenance legend.

## Verification Results

- **Ruff (`ruff check app tests`):** `All checks passed!` (0 errors)
- **Pytest (`pytest -q`):** **201 passed, 1 warning** (194 existing + 7 closure regression tests)
- **JS Syntax (`node --check docs/assets/app.js`):** `JS syntax OK`
- **Canonical-LF Manifest Parity (`scripts/verify_release_parity.py`):** **PASSED (5/5 files match)**

## Known Limitations

- **Synthetic Dataset:** `DC-001` equipment specs, measurements, and pump curves are synthetic demonstration data (`SYNTHETIC_DEMO`), not construction-stamped PE submittals.
- **On-Disk Evidence Bytes:** Standalone static GitHub Pages mode has no uploaded artifact binaries, so evidence digests honestly report `UNVERIFIED` until backed by server-side artifact storage.
- **Pure-Water Default Model:** Thermal polynomial fits cover pure water (`5–60 °C`); glycol mixtures require certified OEM fluid tables and curves.
- **Auth / Persistence:** SQLite serves as the zero-config local repository; production deployments should enable PostgreSQL + SSO/OIDC RBAC (marked `Planned` in Administration).

## 8–10 Minute Hiring-Panel Demo Script

1. **Minute 0–1 — Executive Framing & Identity:** Open Mission Control; point out `v1.5.2`, `SYNTHETIC DC-001`, runtime mode badge (`LIVE_API` vs `STATIC_DEMO`), and click `v1.5.2` to show the SHA-256 Release Manifest modal.
2. **Minute 1–3 — Digital Twin & Fail-Closed Blockers:** Walk through the `DC-001` schematic (`SWG-001 → UPS-001 → RCK-001 ← CDU-001`). Click `RCK-001` to open the 10-tab dossier showing `SUP-003` quality hold, conflicting `REV-1.0`/`REV-1.2` BOMs, and `UNVERIFIED` evidence honesty. Toggle **Simulate All** to preview `42.5 → 98.1` while emphasizing simulated toggles ≠ approved field closure.
3. **Minute 3–5 — Traceability & Cross-Domain Dependencies:** Navigate to **NPI Management → Requirements**. Show the entity-based traceability matrix (`UPS-R-003` inspection-only / `NOT_EXECUTED`, `RCK-R-001` `REVISION_MISMATCH`) and the blast-radius cards showing how `MECH-PIP-001` and `SUP-003` cascade to `G2`/`G4`/`G6`.
4. **Minute 5–7 — Validated Engineering Solvers:** Open **Infrastructure → Mechanical Engineering** to intersect the pump curve vs. system curve (`Q_op`, BEP window, NPSH margin, glycol warning, `SYNTHETIC_DEMO` label, and `human_approved=False`). Quickly highlight fail-closed defaults on Electrical (4 unverified studies) and Thermal (`temp_stabilized=False`).
5. **Minute 7–9 — AI Safety & Human-Only Governance:** Open **AI Intelligence** and trigger **Test Prompt-Injection** to show the rule-based Critic quarantining `EVD-DEMO-INJ` with `can_override_deterministic_gate: false`. Then open **Governance** (separate from Commissioning) to show authorized human roles only and attempt direct approval on a `CRITICAL_BLOCK` asset.
6. **Minute 9–10 — Engineering Rigor Wrap:** Summarize `201` passing tests, `0` ruff errors, canonical-LF SHA-256 parity across Windows/Linux/Pages, and production readiness roadmap (PostgreSQL + SSO/OIDC + OEM artifact store).
