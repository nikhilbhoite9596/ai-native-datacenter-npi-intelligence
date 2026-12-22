# DataCenter IQ — v1.2 Changelog (Principal Engineering Hardening)

## Audit Findings & Corrective Changes
Full review documented in [engineering_validation_review.md](engineering/engineering_validation_review.md).

1. **Electrical Engine Hardening (`backend/app/engines/electrical.py`)**
   - Added `POST /api/v1/calculations/electrical/validated` returning traceable `CalculationCheckRecord` objects (equation, calculated value, limit, unit, assumptions, and classification).
   - Added explicit N+1 fields: `installed_capacity_kw`, `required_capacity_kw`, `post_failure_capacity_kw`, `remaining_margin_pct`, `loading_pct`, `apparent_power_kva` (`kW / PF`), `maintenance_operating_condition`, and `single_point_of_failure_risk`.
   - Upgraded harmonics check to require `pcc_location`, `voltage_class` (`<=1kV`, `1kV-69kV`, `69kV-161kV`), and `isc_il_ratio`, deriving band limits rather than applying one universal threshold.
   - Replaced universal 15% fault-margin assumption with AIC suitability (`AIC >= I_fault`) plus 4 explicit study-completeness flags (`short_time_withstand_verified`, `peak_withstand_verified`, `coordination_study_verified`, `arc_flash_study_verified`).
   - Extended busbar derating with `ambient_temp_c`, `altitude_m`, `enclosure_type`, and `manufacturer_curve_factor`.
   - Preserved backward compatibility on `/api/v1/calculations/electrical` and `/api/v1/calculations/electrical/advanced`.

2. **Thermal & Liquid-Cooling Hardening (`backend/app/engines/thermal.py`)**
   - Added `POST /api/v1/calculations/thermal/validated` using temperature-dependent pure-water `Cp(T)` and `density(T)` approximations (`5–60 °C`).
   - Added `configured_flow_lpm` comparison against calculated required flow.
   - Distinguished `nominal_cdu_capacity_kw`, `available_redundant_capacity_kw`, `connected_load_kw`, `design_peak_load_kw`, and `actual_operating_load_kw`.
   - Added hydraulic operating-point check (`loop_dp_kpa + filter_dp_kpa + fouling_allowance_kpa` vs. `pump_head_at_required_flow_kpa`).
   - Bound leak-test validation to `test_procedure_id`, `test_medium`, `temp_stabilized`, `instrument_accuracy_kpa`, and `hold_duration_min` (failing closed when unstabilized or gauge accuracy exceeds tolerance).
   - Preserved backward compatibility on `/api/v1/calculations/thermal` and `/api/v1/calculations/thermal/advanced`.

3. **New Mechanical Systems Module (`backend/app/engines/mechanical.py`)**
   - Added equipment registry (`PUMP`, `PIPING`, `VALVE`, `HEAT_EXCHANGER`, `CDU_INSTALL`), installation inspection, hydrostatic/pneumatic pressure testing, flushing/cleaning status, vibration RMS vs. synthetic ISO-style project limit, and SHA-256 evidence traceability.
   - Added synthetic `DC-001` mechanical records (`MECH-PMP-001`, `MECH-PIP-001`, `MECH-HX-001`, `MECH-VLV-001`) and exposed `GET /api/v1/projects/{project_id}/mechanical`.

4. **Unified Lifecycle Readiness Gates G0–G6 (`backend/app/engines/gates.py`)**
   - Implemented fail-closed lifecycle gates `G0`–`G6` (`Requirements Defined` through `Operational Handover`) with mandatory requirements, evidence links, owners, approval authority, deficiencies, high risks, audit counts, and blocking reasons.
   - Exposed `GET /api/v1/projects/{project_id}/gates`.

5. **Supplier Quality & Commissioning Expansion**
   - Expanded `supplier_evidence.py` with CAPA tracking (`capa_open_count`, `capa_overdue_count`), `on_time_delivery_pct`, `technical_compliance_score`, `qualified_equipment_types`, and `delivery_risk_flag`.
   - Expanded `commissioning.py` with configurable L1–L5 `gate_definitions`, `witness_record_count`, `retest_record_count`, and `handover_checklist`.

6. **Governance & Mission Control Remediation UI (`docs/index.html`)**
   - Removed `AI_AGENT` from the UI approval role dropdown and quick-preset buttons; only authorized human roles appear in the UI while backend `governance/policy.py` continues hard-blocking any `AI_AGENT` approval attempt.
   - Added explicit 5-stage remediation lifecycle strip (`Proposed → Simulated → Implemented → Verified → Approved Closure`) so simulated toggles are never mistaken for approved field closures.
   - Re-exported `docs/dc001_snapshot.json` (56,140 bytes) including `mechanical` and `lifecycle_gates`, synced verbatim into `docs/index.html`.

## Verification Results
- **`ruff check app tests`:** `All checks passed!` (0 errors)
- **`pytest -q`:** **161 passed, 1 warning** in 3.41s (`StarletteDeprecationWarning` for `httpx` vs. `httpx2`) — 26 new v1.2 engineering validation tests added in `backend/tests/test_v1_2_engineering_validation.py`.

## Known Limitations
- Synthetic `DC-001` project thresholds and pure-water polynomial fits are advisory-only; glycol blends, OEM temperature-rise curves, stamped PE short-circuit/coordination/arc-flash studies, and ASME B31.3 pressure-test stamps require site-specific engineering sign-off.
- Standalone SQLite MVP does not include SSO/OIDC RBAC or live ERP/CMMS/SCADA polling.
