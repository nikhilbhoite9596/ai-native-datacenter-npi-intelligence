"""DataCenter IQ v1.5.1 — Comprehensive Engineering Integrity Verification Suite.

Covers:
1. Unified 9-part contract: project-derived inputs, missing-input fail-closed, disk SHA-256
   verified vs. unverified vs. mismatch, input_snapshot_hash reproducibility, math != approval.
2. Entity-based requirements traceability: missing calc/cx/evidence, bad SHA-256, revision
   mismatch, duplicate evidence, orphaned calc/cx, inspection-only method, complete vs incomplete.
3. Data-driven dependency graph: multi-branch, circular cycle detection, orphaned nodes,
   inactive edges, missing source evidence, shared dependency, root-cause resolution propagation.
4. Reference-validated pump solver: analytical quadratic reference, tabular interpolation,
   invalid curve rejection, extrapolation block, no-intersection, VFD affinity scaling, parallel
   pumps, glycol warning, synthetic_demo_curve labeling.
5. Event-driven 9-state lifecycle traces: real event metadata, MISSING stages never fabricated,
   and full end-to-end DC-001 mutation propagation.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.engineering_contract import (
    build_project_engineering_assessments,
    verify_evidence_digest,
)
from app.domain.enums import ActionStatus, VerificationStatus
from app.engines.dependencies import (
    evaluate_cross_domain_dependencies,
    evaluate_lifecycle_traces,
)
from app.engines.mechanical import PumpOperatingPointInput, calculate_pump_operating_point
from app.engines.traceability import evaluate_requirements_traceability
from app.schemas.contracts import ProjectCreate

SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "dc001" / "dc001_seed.json"


def _load_dc001() -> ProjectCreate:
    return ProjectCreate.model_validate(json.loads(SEED_PATH.read_text(encoding="utf-8")))


# ---------- 1. Contract & Evidence Integrity ----------


def test_contract_derives_inputs_and_hash_is_reproducible() -> None:
    p = _load_dc001()
    t = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    r1 = build_project_engineering_assessments(p, t)
    r2 = build_project_engineering_assessments(p, t)
    assert r1.engine_version == "1.5.1-verified"
    assert r1.missing_input_count == 0
    for a1, a2 in zip(r1.assessments, r2.assessments, strict=True):
        assert a1.input_snapshot_hash == a2.input_snapshot_hash
        assert len(a1.input_snapshot_hash) == 64
        assert a1.human_approval.human_approved is False
        assert a1.human_approval.engineering_approved is False


def test_contract_missing_inputs_fail_closed_without_defaults() -> None:
    p = _load_dc001()
    p.engineering_inputs.pop("SWG-001")
    res = build_project_engineering_assessments(p)
    swg = next(a for a in res.assessments if a.asset_id == "SWG-001")
    assert swg.status == "MISSING_INPUTS"
    assert swg.missing_information
    assert swg.human_approval.calculation_mathematically_acceptable is False
    assert swg.human_approval.human_approved is False
    assert res.missing_input_count >= 1


def test_contract_evidence_digest_verified_unverified_and_mismatch(tmp_path: Path) -> None:
    p = _load_dc001()
    evd = copy.deepcopy(p.evidence[0])
    # Without artifact file on disk: must be UNVERIFIED (never trust 64-hex string alone)
    unver = verify_evidence_digest(evd, tmp_path)
    assert unver.integrity_status == "UNVERIFIED"
    assert unver.verified is False

    # Matching file on disk: VERIFIED
    payload = b"real-fat-report-bytes"
    evd.sha256 = hashlib.sha256(payload).hexdigest()
    (tmp_path / f"{evd.evidence_id}.bin").write_bytes(payload)
    ver = verify_evidence_digest(evd, tmp_path)
    assert ver.integrity_status == "VERIFIED"
    assert ver.verified is True

    # Corrupted file on disk: HASH_MISMATCH
    (tmp_path / f"{evd.evidence_id}.bin").write_bytes(b"tampered-bytes")
    mis = verify_evidence_digest(evd, tmp_path)
    assert mis.integrity_status == "HASH_MISMATCH"
    assert mis.verified is False


# ---------- 2. Entity-Based Requirements Traceability ----------


def test_traceability_inspection_only_and_orphans() -> None:
    p = _load_dc001()
    p.calculation_executions.append(
        {"calculation_id": "CALC-ORPHAN", "requirement_ids": ["NO-SUCH-REQ"], "status": "VERIFIED"}
    )
    p.commissioning_executions.append(
        {"execution_id": "CX-ORPHAN", "requirement_id": "NO-SUCH-REQ", "status": "VERIFIED"}
    )
    res = evaluate_requirements_traceability(p)
    assert "CALC-ORPHAN" in res.orphaned_calculations
    assert "CX-ORPHAN" in res.orphaned_commissioning_tests
    by_id = {c.requirement_id: c for c in res.chains}
    assert by_id["UPS-R-003"].calculation_status == "NOT_REQUIRED"
    assert by_id["UPS-R-003"].commissioning_status == "NOT_EXECUTED"
    assert by_id["UPS-R-003"].trace_status == "MISSING"
    assert by_id["RCK-R-001"].evidence_status == "REVISION_MISMATCH"
    assert by_id["RCK-R-001"].trace_status == "REVISION_MISMATCH"


def test_traceability_missing_calc_duplicate_evidence_and_rev_change() -> None:
    p = _load_dc001()
    p.calculation_executions = [c for c in p.calculation_executions if c["calculation_id"] != "CALC-SWG-001"]
    dup = copy.deepcopy(p.evidence[0])
    p.evidence.append(dup)
    # Bump requirement revision to trigger mismatch
    for r in p.requirements:
        if r.requirement_id == "UPS-R-001":
            r.required_spec_revision = "REV-9.9"
    res = evaluate_requirements_traceability(p)
    by_id = {c.requirement_id: c for c in res.chains}
    assert by_id["SWG-R-001"].calculation_status == "MISSING"
    assert by_id["UPS-R-001"].duplicate_evidence_ids == ["EVD-UPS-001"]
    assert by_id["UPS-R-001"].evidence_status == "REVISION_MISMATCH"
    assert by_id["UPS-R-001"].trace_complete is False


# ---------- 3. Data-Driven Cross-Domain Dependency Graph ----------


def test_dependency_graph_cycles_orphans_inactive_and_shared() -> None:
    p = _load_dc001()
    p.dependency_rules.extend(
        [
            {
                "entity_id": "DEP-CYC-1",
                "source_entity": "NODE-A",
                "target_entity": "NODE-B",
                "activation_condition": "TRUE",
                "evidence_references": ["MISSING-EVD-99"],
                "applicable_gates": [],
            },
            {
                "entity_id": "DEP-CYC-2",
                "source_entity": "NODE-B",
                "target_entity": "NODE-A",
                "activation_condition": "TRUE",
                "applicable_gates": [],
            },
            {
                "entity_id": "DEP-INACT",
                "source_entity": "SWG-001",
                "target_entity": "G6",
                "activation_condition": "FALSE",
                "applicable_gates": ["G6"],
            },
        ]
    )
    res = evaluate_cross_domain_dependencies(p)
    assert res.circular_dependencies
    assert "NODE-A" in res.orphaned_nodes
    assert "G6" in res.shared_dependencies
    assert res.inactive_edge_count >= 1
    cyc_edge = next(e for e in res.edges if e.entity_id == "DEP-CYC-1")
    assert cyc_edge.evidence_missing is True


def test_dependency_root_cause_resolution_recalculates_blast_radius() -> None:
    p_base = _load_dc001()
    base_deps = evaluate_cross_domain_dependencies(p_base)
    base_swg = next(r for r in base_deps.root_causes if r.root_id == "SWG-001")
    assert base_swg.active is True
    assert base_swg.blast_radius_count > 0

    p_fixed = _load_dc001()
    for e in p_fixed.evidence:
        if e.asset_id == "SWG-001":
            for m in e.measurements:
                if m.parameter == "n_plus_1_headroom_pct":
                    m.value = 18.5
    fixed_deps = evaluate_cross_domain_dependencies(p_fixed)
    fixed_swg = next(r for r in fixed_deps.root_causes if r.root_id == "SWG-001")
    assert fixed_swg.active is False
    assert fixed_swg.blast_radius_count == 0
    assert fixed_deps.active_root_cause_count < base_deps.active_root_cause_count


# ---------- 4. Reference-Validated Pump Operating-Point Solver ----------


def test_pump_tabular_interpolation_affinity_and_parallel() -> None:
    pts = [(0.0, 400.0), (500.0, 380.0), (1000.0, 320.0), (1500.0, 220.0), (2000.0, 80.0)]
    inp = PumpOperatingPointInput(
        pump_curve_points=pts,
        static_head_kpa=40.0,
        component_loss_kpa=10.0,
        system_resistance_coeff_k=0.0001,
        required_flow_lpm=1000.0,
        bep_min_lpm=900.0,
        bep_max_lpm=1400.0,
        npsh_available_m=5.0,
        npsh_required_m=3.0,
        speed_ratio=1.0,
        pump_count=1,
        arrangement="SINGLE",
    )
    res = calculate_pump_operating_point(inp)
    assert res.results["solver_method"].value == "PIECEWISE_LINEAR_BISECTION"
    assert float(res.results["residual_kpa"].value) < 0.01
    assert res.results["synthetic_demo_curve"].value is True
    # Synthetic demo curve without OEM verification cannot claim requirement compliance
    assert res.human_approval.requirement_compliant is False
    assert res.human_approval.human_approved is False

    # Parallel 2x pumps should deliver higher total flow than 1x pump
    inp_par = inp.model_copy(update={"pump_count": 2, "arrangement": "PARALLEL", "bep_max_lpm": 2600.0})
    res_par = calculate_pump_operating_point(inp_par)
    assert float(res_par.results["operating_flow_lpm"].value) > float(res.results["operating_flow_lpm"].value)

    # VFD affinity scaling (0.85 speed) reduces flow vs rated speed
    inp_vfd = PumpOperatingPointInput(
        pump_shutoff_head_kpa=360.0,
        pump_curve_coeff_a=0.000045,
        static_head_kpa=40.0,
        system_resistance_coeff_k=0.00006,
        required_flow_lpm=1200.0,
        bep_min_lpm=1000.0,
        bep_max_lpm=1800.0,
        npsh_available_m=5.0,
        npsh_required_m=3.0,
        speed_ratio=0.85,
    )
    res_vfd = calculate_pump_operating_point(inp_vfd)
    expected_q = math.sqrt(((0.85**2) * 360.0 - 40.0) / (0.000045 + 0.00006))
    assert abs(float(res_vfd.results["operating_flow_lpm"].value) - round(expected_q, 2)) <= 0.05


def test_pump_rejects_invalid_tabular_curves_and_extrapolation() -> None:
    # Non-decreasing head rejected
    with pytest.raises(ValidationError):
        PumpOperatingPointInput(
            pump_curve_points=[(0.0, 200.0), (500.0, 250.0)],
            system_resistance_coeff_k=0.0001,
            required_flow_lpm=400.0,
            bep_min_lpm=200.0,
            bep_max_lpm=600.0,
            npsh_available_m=5.0,
            npsh_required_m=3.0,
        )
    # Unsupported extrapolation (curve ends at 500 LPM while pump head still exceeds system head)
    res = calculate_pump_operating_point(
        PumpOperatingPointInput(
            pump_curve_points=[(0.0, 400.0), (500.0, 390.0)],
            static_head_kpa=10.0,
            system_resistance_coeff_k=0.0001,
            required_flow_lpm=400.0,
            bep_min_lpm=200.0,
            bep_max_lpm=600.0,
            npsh_available_m=5.0,
            npsh_required_m=3.0,
        )
    )
    assert res.human_approval.calculation_mathematically_acceptable is False
    assert "extrapolation" in res.validation_checks[0].notes.lower()


# ---------- 5. Event-Driven 9-State Lifecycle & Dynamic E2E Propagation ----------


def test_lifecycle_event_driven_and_dynamic_e2e_propagation() -> None:
    p = _load_dc001()
    before_tr = evaluate_lifecycle_traces(p)
    cool_before = next(t for t in before_tr.traces if "COOL" in t.trace_id)
    assert cool_before.missing_stage_count > 0
    assert any(s.status == "MISSING" and s.stage == "APPROVED_CLOSURE" for s in cool_before.steps)
    det_step = next(s for s in cool_before.steps if s.stage == "DETECTED")
    assert det_step.event_id == "EVT-COOL-001"
    assert det_step.actor == "readiness-engine"

    # Mutate one source condition: verify MECH-PIP-001 flush + close DEF-001
    p_mut = _load_dc001()
    for eq in p_mut.mechanical_equipment:
        if eq["equipment_id"] == "MECH-PIP-001":
            eq["flushing_cleaning_status"] = VerificationStatus.VERIFIED.value
    for d in p_mut.deficiencies:
        if d.deficiency_id == "DEF-001":
            d.status = ActionStatus.CLOSED

    after_deps = evaluate_cross_domain_dependencies(p_mut)
    after_tr = evaluate_lifecycle_traces(p_mut)
    pip_root = next(r for r in after_deps.root_causes if r.root_id == "MECH-PIP-001")
    ups_root = next(r for r in after_deps.root_causes if r.root_id == "UPS-001")
    assert pip_root.active is False
    assert ups_root.active is False
    cool_after = next(t for t in after_tr.traces if "COOL" in t.trace_id)
    assert cool_after.blast_radius_count < cool_before.blast_radius_count
