# DataCenter IQ — Changelog v1.5.0

**Release:** `v1.5.0` — Engineering Integrity & Cross-Domain Intelligence  
**Engine Version:** `1.5.0-unified`  
**Base Commit:** `d61f843` (`v1.4.1` canonical-LF parity baseline)

## Highlights

1. **Unified 9-Part Engineering Assessment Contract (`backend/app/domain/engineering_contract.py`)**
   - Added Pydantic v2 model `UnifiedEngineeringAssessment` shared across Electrical, Mechanical, and Thermal domains with 9 explicit fields: `inputs`, `applicable_requirements`, `calculations` (`engine_version: "1.5.0-unified"`, `calculation_provenance: "deterministic-backend-v1.5"`), `results` (with explicit units), `validation_checks`, `missing_information`, `findings`, `supporting_evidence`, and `human_approval`.
   - Enforces hard separation between `calculation_mathematically_acceptable` and `engineering_approved=False` (`advisory_only=True`).
   - Added `GET /api/v1/projects/{project_id}/engineering-assessments`.

2. **Pump-Curve vs. System-Resistance-Curve Operating Point Solver (`backend/app/engines/mechanical.py` & `thermal.py`)**
   - Added `PumpOperatingPointInput` and `calculate_pump_operating_point` solving $Q_{\text{op}} = \sqrt{(H_0 - H_s)/(A + K)}$ and $H_{\text{op}} = H_s + K Q_{\text{op}}^2$ with BEP envelope check, $\text{NPSH}_a \ge \text{NPSH}_r + 0.5\text{ m}$ margin check, fail-closed $H_0 \le H_s$ handling, and glycol viscosity/density derating warning.
   - Added `POST /api/v1/calculations/mechanical/pump-operating-point` returning `UnifiedEngineeringAssessment` (with delegation helper `solve_pump_operating_point` in `thermal.py`).

3. **Direct Requirements Traceability Engine (`backend/app/engines/traceability.py`)**
   - Added `evaluate_requirements_traceability` returning end-to-end chains across `REQ-* → asset_id → linked_calculations → commissioning_tests → SHA-256 evidence → findings_and_risks → impacted_gates (G0–G6) → approval_status → trace_complete`.
   - Added `GET /api/v1/projects/{project_id}/traceability`.

4. **Cross-Domain Dependency Intelligence & 7-Step Lifecycle Traces (`backend/app/engines/dependencies.py`)**
   - Modeled directed dependencies connecting `SWG-001`, `UPS-001`, `MECH-PIP-001`, `CDU-001`, `RCK-001`, `SUP-003`, `L4_FPT`, `L5_IST`, and `G1–G6`, computing active root causes, downstream blast radius, and plain-English consequence chains.
   - Added `GET /api/v1/projects/{project_id}/dependencies` and `GET /api/v1/projects/{project_id}/lifecycle-trace` (7-step traces for `CDU-001 / MECH-PIP-001` and `UPS-001 / SWG-001 / DEF-001`).

5. **Workbench Integration (Existing Enterprise Shell Preserved)**
   - Updated `scripts/export_pages_snapshot.py` to export `engineering_assessments`, `traceability`, `dependencies`, and `lifecycle_traces` into `docs/dc001_snapshot.json` and inline fallback inside `docs/index.html`.
   - Wired interactive **Requirements Traceability Matrix** & **Cross-Domain Dependency Blast Radius** cards into **NPI Management → Requirements**, **End-to-End Issue Trace** viewer into **Mission Control**, and **Pump Curve vs. System Curve** solver (live API + JS parity + Plotly envelope) into **Infrastructure → Mechanical Engineering**.
   - Preserved Dark/Light themes, Guided/Pro mode, 10-domain sidebar, and all Nikhil Bhoite watermarks.

6. **Canonical-LF Parity & Version Bump**
   - Updated `app_version` to `"1.5.0"` and `engine_version` to `"1.5.0-unified"` on `GET /api/v1/health`.
   - Updated `scripts/generate_release_manifest.py` and `scripts/verify_release_parity.py` to compute canonical-LF SHA-256 digests (`hash_mode: "canonical-lf"`).

## Verification Results

- **Ruff (`ruff check app tests`):** `All checks passed!` (0 errors)
- **Pytest (`pytest -q`):** **184 passed, 1 warning** (172 existing + 12 new v1.5.0 tests)
- **Parity (`scripts/verify_release_parity.py`):** **PASSED (5/5 files match, canonical-LF)**
