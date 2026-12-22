"""DataCenter IQ v1.5.2 — Final Engineering Integrity Closure Regression Suite."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from app.domain.engineering_contract import build_project_engineering_assessments
from app.domain.enums import ActionStatus, VerificationStatus
from app.domain.evidence_integrity import evaluate_evidence_by_id
from app.engines.dependencies import (
    evaluate_cross_domain_dependencies,
    evaluate_lifecycle_traces,
)
from app.engines.gates import evaluate_lifecycle_gates
from app.engines.mechanical import PumpOperatingPointInput, calculate_pump_operating_point
from app.engines.npi import evaluate_npi_readiness
from app.engines.supplier_evidence import evaluate_suppliers_and_evidence
from app.engines.traceability import evaluate_requirements_traceability
from app.schemas.contracts import ProjectCreate

SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "dc001" / "dc001_seed.json"


def _load_dc001() -> ProjectCreate:
    return ProjectCreate.model_validate(json.loads(SEED_PATH.read_text(encoding="utf-8")))


def test_v152_shared_evidence_integrity_consistent_across_all_5_modules() -> None:
    p = _load_dc001()
    # Canonical result for EVD-RCK-001A (superseded REV-1.0) & EVD-CDU-001 (no bytes -> UNVERIFIED)
    c_rck = evaluate_evidence_by_id(p, "EVD-RCK-001A")
    c_cdu = evaluate_evidence_by_id(p, "EVD-CDU-001")
    assert c_rck.status == "SUPERSEDED"
    assert c_cdu.status == "UNVERIFIED"
    assert c_cdu.verified is False
    assert evaluate_evidence_by_id(p, "NO-SUCH-EVD").status == "MISSING_ARTIFACT"

    # 1) engineering_contract
    uea = build_project_engineering_assessments(p)
    cdu_a = next(a for a in uea.assessments if a.asset_id == "CDU-001")
    assert cdu_a.supporting_evidence[0].integrity_status == c_cdu.status

    # 2) traceability
    tr = evaluate_requirements_traceability(p)
    cdu_tr = next(c for c in tr.chains if c.requirement_id == "CDU-R-001")
    assert cdu_tr.evidence_ids[0].trace_status == c_cdu.status
    rck_tr = next(c for c in tr.chains if c.requirement_id == "RCK-R-001")
    rck_a_ref = next(e for e in rck_tr.evidence_ids if e.evidence_id == "EVD-RCK-001A")
    assert rck_a_ref.trace_status == c_rck.status

    # 3) dependencies
    deps = evaluate_cross_domain_dependencies(p)
    dep6 = next(e for e in deps.edges if e.entity_id == "DEP-006")
    assert dep6.evidence_statuses["EVD-CDU-001"] == c_cdu.status

    # 4) lifecycle traces
    lc = evaluate_lifecycle_traces(p)
    cool = next(t for t in lc.traces if "MECH-PIP-001" in t.root_cause_entities)
    assert cool.steps[0].evidence_statuses["EVD-CDU-001"] == c_cdu.status

    # 5) supplier_evidence / Evidence Center
    se = evaluate_suppliers_and_evidence(p)
    cdu_cov = next(c for c in se.evidence_coverage if c.requirement_id == "CDU-R-001")
    assert cdu_cov.canonical_statuses["EVD-CDU-001"] == c_cdu.status


def test_v152_traceability_stale_rev_wrong_asset_missing_hash_fail_closed() -> None:
    p = _load_dc001()
    for c in p.calculation_executions:
        if c["calculation_id"] == "CALC-SWG-001":
            c["requirement_revision"] = "REV-0.1"
        elif c["calculation_id"] == "CALC-CDU-001":
            c["asset_id"] = "UPS-001"
        elif c["calculation_id"] == "CALC-UPS-R-001":
            c["input_snapshot_hash"] = "not-a-sha256"
    tr = evaluate_requirements_traceability(p)
    by_id = {c.requirement_id: c for c in tr.chains}
    assert by_id["SWG-R-001"].calculation_status == "REVISION_MISMATCH"
    assert by_id["CDU-R-001"].calculation_status == "ASSET_MISMATCH"
    assert by_id["UPS-R-001"].calculation_status == "STALE_EXECUTION"
    assert by_id["UPS-R-001"].trace_complete is False


def test_v152_three_valued_dependencies_topo_dp_and_cycle_block() -> None:
    p = _load_dc001()
    p.dependency_rules.append(
        {
            "entity_id": "DEP-UNK",
            "source_entity": "SWG-001",
            "target_entity": "G6",
            "activation_condition": "UNSUPPORTED_EXPR:FOO",
            "applicable_gates": ["G6"],
        }
    )
    res = evaluate_cross_domain_dependencies(p)
    assert res.unknown_edge_count == 1
    unk = next(e for e in res.edges if e.entity_id == "DEP-UNK")
    assert unk.activation_state == "UNKNOWN"
    assert res.critical_path_blocked_by_cycle is False
    assert len(res.critical_path) >= 3

    # Introducing a cycle must block DP critical path explicitly
    p_cyc = copy.deepcopy(p)
    p_cyc.dependency_rules.extend(
        [
            {"entity_id": "C1", "source_entity": "X", "target_entity": "Y", "activation_condition": "TRUE"},
            {"entity_id": "C2", "source_entity": "Y", "target_entity": "X", "activation_condition": "TRUE"},
        ]
    )
    cyc_res = evaluate_cross_domain_dependencies(p_cyc)
    assert cyc_res.critical_path_blocked_by_cycle is True
    assert cyc_res.critical_path == []


def test_v152_lifecycle_validation_ai_approval_duplicates_and_timestamps() -> None:
    p = _load_dc001()
    p.lifecycle_events.extend(
        [
            {
                "event_id": "EVT-COOL-004",  # duplicate ID
                "trace_id": "TRACE-COOLING-CDU-PIP",
                "event_type": "CLOSURE",
                "timestamp": "2026-12-19T10:00:00Z",  # earlier timestamp
                "source_record": "APPR-BAD",
                "actor": "AI_AGENT_AUTO_APPROVE",
                "evidence_references": [],
                "previous_state": "VERIFICATION_FAILED",
                "new_state": "APPROVED_CLOSURE",
                "responsible_owner": "COMMISSIONING_LEAD",
                "summary": "Unauthorized AI closure attempt.",
            }
        ]
    )
    res = evaluate_lifecycle_traces(p)
    cool = next(t for t in res.traces if t.trace_id == "TRACE-COOLING-CDU-PIP")
    assert cool.valid_lifecycle is False
    joined = " ".join(cool.validation_alerts)
    assert "Duplicate event_id" in joined
    assert "Inconsistent timestamp" in joined
    assert "AI actor" in joined
    assert "without VERIFIED" in joined
    assert "without AWAITING_HUMAN_APPROVAL" in joined


def test_v152_pump_solver_convergence_and_no_intersection() -> None:
    ok_res = calculate_pump_operating_point(
        PumpOperatingPointInput(
            pump_shutoff_head_kpa=360.0,
            pump_curve_coeff_a=0.000045,
            static_head_kpa=40.0,
            system_resistance_coeff_k=0.00006,
            required_flow_lpm=1500.0,
            bep_min_lpm=1400.0,
            bep_max_lpm=1900.0,
            npsh_available_m=4.5,
            npsh_required_m=3.0,
            residual_tolerance_kpa=0.05,
        )
    )
    assert ok_res.results["converged"].value is True
    assert ok_res.results["curve_classification"].value == "SYNTHETIC_DEMO"
    assert float(ok_res.results["residual_kpa"].value) <= 0.05

    no_int = calculate_pump_operating_point(
        PumpOperatingPointInput(
            pump_shutoff_head_kpa=80.0,
            pump_curve_coeff_a=0.000045,
            static_head_kpa=120.0,
            system_resistance_coeff_k=0.00006,
            required_flow_lpm=1500.0,
            bep_min_lpm=1400.0,
            bep_max_lpm=1900.0,
            npsh_available_m=4.5,
            npsh_required_m=3.0,
        )
    )
    assert no_int.status == "FAILED"
    assert no_int.results["converged"].value is False


def test_v152_missing_threshold_provenance_fails_closed() -> None:
    p = _load_dc001()
    p.threshold_provenance = [t for t in p.threshold_provenance if t["applicable_asset"] != "SWG-001"]
    res = build_project_engineering_assessments(p)
    swg = next(a for a in res.assessments if a.asset_id == "SWG-001")
    assert swg.status == "UNRESOLVED_CRITERIA"
    assert any(f.finding_code == "UNRESOLVED_CRITERIA" for f in swg.findings)
    assert swg.human_approval.calculation_mathematically_acceptable is False


def test_v152_end_to_end_mutation_propagation() -> None:
    p_base = _load_dc001()
    p_mod = _load_dc001()
    for d in p_mod.deficiencies:
        if d.deficiency_id == "DEF-001":
            d.status = ActionStatus.CLOSED
    for eq in p_mod.mechanical_equipment:
        if eq["equipment_id"] == "MECH-PIP-001":
            eq["flushing_cleaning_status"] = VerificationStatus.VERIFIED.value

    base_deps = evaluate_cross_domain_dependencies(p_base)
    mod_deps = evaluate_cross_domain_dependencies(p_mod)
    assert mod_deps.active_root_cause_count < base_deps.active_root_cause_count

    base_npi = evaluate_npi_readiness(p_base)
    mod_npi = evaluate_npi_readiness(p_mod)
    assert mod_npi.overall_npi_score > base_npi.overall_npi_score

    base_g = evaluate_lifecycle_gates(p_base)
    mod_g = evaluate_lifecycle_gates(p_mod)
    g5_base = next(g for g in base_g.gates if g.gate_id == "G5")
    g5_mod = next(g for g in mod_g.gates if g.gate_id == "G5")
    assert len(g5_mod.blocking_reasons) < len(g5_base.blocking_reasons)
