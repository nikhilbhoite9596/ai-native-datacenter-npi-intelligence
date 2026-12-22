"""DataCenter IQ v1.2 Principal Engineering Hardening & Domain Expansion Tests."""

from __future__ import annotations

import math
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.domain.enums import (
    ActionStatus,
    AssetDomain,
    CommissioningLevel,
    GateStatus,
    SupplierStatus,
    VerificationStatus,
)
from app.engines.commissioning import evaluate_commissioning
from app.engines.electrical import (
    ValidatedElectricalCalcInput,
    calculate_validated_electrical,
)
from app.engines.gates import evaluate_lifecycle_gates
from app.engines.mechanical import evaluate_mechanical_systems
from app.engines.supplier_evidence import evaluate_suppliers_and_evidence
from app.engines.thermal import (
    ASHRAEWaterClass,
    ValidatedThermalCalcInput,
    calculate_validated_thermal,
)
from app.main import create_app
from app.schemas.contracts import (
    Asset,
    EvidenceArtifact,
    ProjectCreate,
    Requirement,
    Supplier,
)


def _client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def _val_electrical(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "asset_id": "SWG-001",
        "total_modules": 5,
        "module_capacity_kw": 500.0,
        "required_capacity_kw": 1200.0,
        "line_voltage_v": 480.0,
        "power_factor": 0.95,
        "ups_efficiency_pct": 96.0,
        "min_remaining_margin_pct": 15.0,
        "maintenance_operating_condition": False,
        "single_point_of_failure_risk": False,
        "pcc_location": "MV-BUS-A",
        "voltage_class": "1kV-69kV",
        "isc_il_ratio": 30.0,
        "voltage_thd_pct": 2.1,
        "current_tdd_pct": 4.2,
        "available_fault_current_ka": 70.0,
        "switchgear_aic_rating_ka": 100.0,
        "project_reserve_margin_pct": 10.0,
        "short_time_withstand_verified": True,
        "peak_withstand_verified": True,
        "coordination_study_verified": True,
        "arc_flash_study_verified": True,
        "ambient_temp_c": 40.0,
        "busbar_rated_temp_c": 40.0,
        "busbar_rated_amps": 2000.0,
        "derating_pct_per_deg_c": 1.0,
        "altitude_m": 150.0,
        "enclosure_type": "NEMA_1",
        "manufacturer_curve_factor": 1.0,
    }
    payload.update(overrides)
    return payload


def _val_thermal(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "asset_id": "CDU-001",
        "ashrae_class": "W32",
        "supply_temp_c": 27.5,
        "delta_t_c": 10.0,
        "connected_load_kw": 1100.0,
        "design_peak_load_kw": 1000.0,
        "actual_operating_load_kw": 820.0,
        "nominal_cdu_capacity_kw": 1500.0,
        "available_redundant_capacity_kw": 1250.0,
        "min_capacity_margin_pct": 15.0,
        "configured_flow_lpm": 1550.0,
        "loop_dp_kpa": 110.0,
        "filter_dp_kpa": 20.0,
        "fouling_allowance_kpa": 15.0,
        "pump_head_at_required_flow_kpa": 200.0,
        "min_pump_head_margin_pct": 15.0,
        "test_procedure_id": "PROC-HYDRO-001",
        "test_medium": "HYDROSTATIC",
        "temp_stabilized": True,
        "instrument_accuracy_kpa": 0.25,
        "leak_test_initial_pressure_kpa": 400.0,
        "leak_test_final_pressure_kpa": 399.0,
        "hold_duration_min": 120.0,
        "max_pressure_decay_kpa": 2.0,
        "max_pressure_decay_rate_kpa_per_hr": 1.0,
    }
    payload.update(overrides)
    return payload


def _clean_v1_2_project() -> ProjectCreate:
    now = datetime(2026, 12, 21, 18, 0, 0, tzinfo=UTC)
    digest = "a" * 64
    return ProjectCreate(
        project_id="DC-V12-CLEAN",
        name="Clean v1.2 Reference Facility",
        site="Austin",
        facility="Hall-C",
        suppliers=[
            Supplier(
                supplier_id="SUP-1",
                name="Prime Power & Cooling",
                category="Electrical/Thermal",
                qualification_status=SupplierStatus.QUALIFIED,
                open_ncr_count=0,
                quality_score=98.0,
                capa_open_count=0,
                capa_overdue_count=0,
                on_time_delivery_pct=97.0,
                technical_compliance_score=99.0,
                qualified_equipment_types=["PUMP", "CDU_INSTALL"],
            )
        ],
        assets=[
            Asset(
                asset_id="AST-1",
                name="Verified CDU & Pump Skid",
                domain=AssetDomain.THERMAL,
                system="Mechanical",
                subsystem="Liquid Cooling",
                supplier_id="SUP-1",
                site="Austin",
                facility="Hall-C",
                target_cx_level=CommissioningLevel.L4_FPT,
            )
        ],
        requirements=[
            Requirement(
                requirement_id="REQ-L3",
                asset_id="AST-1",
                domain=AssetDomain.THERMAL,
                title="L3 Pre-Functional Pressure & Flush",
                cx_level=CommissioningLevel.L3_PRE_FUNC,
                required_spec_revision="REV-1.0",
                mandatory=True,
                applicable=True,
            ),
            Requirement(
                requirement_id="REQ-L4",
                asset_id="AST-1",
                domain=AssetDomain.THERMAL,
                title="L4 Thermal Load Soak",
                cx_level=CommissioningLevel.L4_FPT,
                required_spec_revision="REV-1.0",
                mandatory=True,
                applicable=True,
            ),
        ],
        evidence=[
            EvidenceArtifact(
                evidence_id="EVD-1",
                title="L3 Pressure & Flush Signed",
                asset_id="AST-1",
                requirement_id="REQ-L3",
                cx_level=CommissioningLevel.L3_PRE_FUNC,
                spec_revision="REV-1.0",
                supplier_id="SUP-1",
                sha256=digest,
                submitted_at=now,
                is_complete=True,
            ),
            EvidenceArtifact(
                evidence_id="EVD-2",
                title="L4 Load Soak Signed",
                asset_id="AST-1",
                requirement_id="REQ-L4",
                cx_level=CommissioningLevel.L4_FPT,
                spec_revision="REV-1.0",
                supplier_id="SUP-1",
                sha256=digest,
                submitted_at=now,
                is_complete=True,
            ),
        ],
        mechanical_equipment=[
            {
                "equipment_id": "MECH-1",
                "asset_id": "AST-1",
                "equipment_type": "PUMP",
                "description": "Primary Coolant Pump",
                "installation_inspection_status": "VERIFIED",
                "pressure_test_medium": "HYDROSTATIC",
                "pressure_test_passed": True,
                "pressure_test_kpa": 400.0,
                "flushing_cleaning_status": "VERIFIED",
                "vibration_rms_mm_s": 1.6,
                "vibration_limit_mm_s": 2.8,
                "evidence_ids": ["EVD-1"],
                "evidence_sha256s": [digest],
            }
        ],
        witness_records=[{"witness_id": "WIT-1", "asset_id": "AST-1", "status": "SIGNED"}],
    )


# ============================================================================
# 1. HARDENED ELECTRICAL VALIDATION
# ============================================================================


def test_v1_2_electrical_validated_pass_and_traceable_records() -> None:
    client = _client()
    r = client.post("/api/v1/calculations/electrical/validated", json=_val_electrical())
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "VERIFIED"
    assert data["apparent_power_kva"] == round(1200.0 / 0.95, 2)
    assert data["post_failure_capacity_kw"] == 2000.0
    assert data["remaining_margin_pct"] == 40.0
    assert data["loading_pct"] == 60.0
    assert len(data["checks"]) == 5
    assert all(c["equation"] and c["assumptions"] for c in data["checks"])


@pytest.mark.parametrize(
    ("v_class", "isc_il", "expected_v_thd", "expected_i_tdd"),
    [
        ("<=1kV", 15.0, 8.0, 5.0),
        ("1kV-69kV", 30.0, 5.0, 8.0),
        ("69kV-161kV", 120.0, 2.5, 7.5),
    ],
)
def test_v1_2_ieee_519_class_bands(
    v_class: str, isc_il: float, expected_v_thd: float, expected_i_tdd: float
) -> None:
    res = calculate_validated_electrical(
        ValidatedElectricalCalcInput(
            **_val_electrical(voltage_class=v_class, isc_il_ratio=isc_il)
        )
    )
    assert res.derived_voltage_thd_limit_pct == expected_v_thd
    assert res.derived_current_tdd_limit_pct == expected_i_tdd


def test_v1_2_electrical_maintenance_mode_and_spof_risk() -> None:
    res = calculate_validated_electrical(
        ValidatedElectricalCalcInput(
            **_val_electrical(
                required_capacity_kw=1400.0,
                maintenance_operating_condition=True,
                single_point_of_failure_risk=True,
            )
        )
    )
    # 5 modules - 2 (contingency + maintenance) = 3 * 500 = 1500 kW
    assert res.post_failure_capacity_kw == 1500.0
    assert res.status == "FAILED"
    assert "N_PLUS_1_CAPACITY_AND_PATH" in res.checks_failed


@pytest.mark.parametrize(
    "study_flag",
    [
        "short_time_withstand_verified",
        "peak_withstand_verified",
        "coordination_study_verified",
        "arc_flash_study_verified",
    ],
)
def test_v1_2_fault_study_completeness_fails_closed(study_flag: str) -> None:
    res = calculate_validated_electrical(
        ValidatedElectricalCalcInput(**_val_electrical(**{study_flag: False}))
    )
    assert res.fault_suitability_pass is True
    assert res.all_fault_studies_verified is False
    assert "SHORT_CIRCUIT_SUITABILITY_AND_STUDIES" in res.checks_failed


def test_v1_2_busbar_altitude_enclosure_and_mfg_derating() -> None:
    res = calculate_validated_electrical(
        ValidatedElectricalCalcInput(
            **_val_electrical(
                ambient_temp_c=45.0,
                altitude_m=2000.0,
                enclosure_type="NEMA_12",
                manufacturer_curve_factor=0.95,
            )
        )
    )
    expected_f = 0.95 * 0.90 * 0.92 * 0.95
    assert math.isclose(res.busbar_derating_factor, expected_f, abs_tol=0.001)
    assert "BUSBAR_COMBINED_DERATING" in res.checks_failed


def test_v1_2_electrical_missing_pcc_rejected() -> None:
    with pytest.raises(ValidationError):
        ValidatedElectricalCalcInput(**_val_electrical(pcc_location=""))


# ============================================================================
# 2. HARDENED THERMAL VALIDATION
# ============================================================================


def test_v1_2_thermal_validated_pass_and_temp_dependent_properties() -> None:
    client = _client()
    r = client.post("/api/v1/calculations/thermal/validated", json=_val_thermal())
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "VERIFIED"
    assert data["total_system_dp_kpa"] == 145.0
    assert data["mean_coolant_temp_c"] == 32.5
    assert 4.17 <= data["coolant_cp_kj_per_kg_k"] <= 4.19
    assert 0.990 <= data["coolant_density_kg_per_l"] <= 0.998
    assert len(data["checks"]) == 5


def test_v1_2_thermal_temp_dependent_density_shifts_with_class() -> None:
    cold = calculate_validated_thermal(
        ValidatedThermalCalcInput(**_val_thermal(ashrae_class=ASHRAEWaterClass.W17.value, supply_temp_c=12.0))
    )
    warm = calculate_validated_thermal(
        ValidatedThermalCalcInput(**_val_thermal(ashrae_class=ASHRAEWaterClass.W45.value, supply_temp_c=40.0))
    )
    assert cold.coolant_density_kg_per_l > warm.coolant_density_kg_per_l


def test_v1_2_thermal_redundancy_loss_and_flow_shortfall() -> None:
    res = calculate_validated_thermal(
        ValidatedThermalCalcInput(
            **_val_thermal(
                available_redundant_capacity_kw=950.0,
                configured_flow_lpm=1200.0,
            )
        )
    )
    assert res.status == "FAILED"
    assert "CDU_REDUNDANT_CAPACITY" in res.checks_failed
    assert "FLOW_ENERGY_BALANCE" in res.checks_failed


def test_v1_2_hydraulic_fouling_allowance_causes_fail() -> None:
    res = calculate_validated_thermal(
        ValidatedThermalCalcInput(**_val_thermal(fouling_allowance_kpa=55.0))
    )
    assert res.total_system_dp_kpa == 185.0
    assert "PRESSURE_HEAD_MARGIN_ASSESSMENT" in res.checks_failed


@pytest.mark.parametrize(
    "override",
    [
        {"temp_stabilized": False},
        {"instrument_accuracy_kpa": 2.5},
        {"leak_test_final_pressure_kpa": 401.0},
    ],
)
def test_v1_2_leak_test_fails_closed(override: dict[str, object]) -> None:
    res = calculate_validated_thermal(ValidatedThermalCalcInput(**_val_thermal(**override)))
    assert "LEAK_TEST_PROCEDURE" in res.checks_failed


# ============================================================================
# 3. MECHANICAL SYSTEMS ENGINE & ENDPOINT
# ============================================================================


def test_v1_2_dc001_mechanical_endpoint_flags_pending_flush() -> None:
    client = _client()
    r = client.get("/api/v1/projects/DC-001/mechanical")
    assert r.status_code == 200
    data = r.json()
    assert data["equipment_count"] == 4
    assert data["equipment_blocked"] == 1
    assert data["overall_gate_status"] == "CRITICAL_BLOCK"
    by_id = {e["equipment_id"]: e for e in data["equipment"]}
    assert by_id["MECH-PMP-001"]["gate_status"] == "ELIGIBLE_FOR_HUMAN_APPROVAL"
    assert by_id["MECH-PIP-001"]["flushing_cleaning_status"] == "PENDING"
    assert by_id["MECH-PIP-001"]["gate_status"] == "CRITICAL_BLOCK"


def test_v1_2_mechanical_vibration_and_sha_mismatch_block() -> None:
    project = _clean_v1_2_project()
    project.mechanical_equipment[0]["vibration_rms_mm_s"] = 4.2
    project.mechanical_equipment[0]["evidence_sha256s"] = ["f" * 64]
    res = evaluate_mechanical_systems(project)
    assert res.overall_gate_status == GateStatus.CRITICAL_BLOCK
    reasons = " ".join(res.equipment[0].blocking_reasons)
    assert "Vibration" in reasons
    assert "SHA-256 mismatch" in reasons


# ============================================================================
# 4. UNIFIED LIFECYCLE GATES (G0-G6)
# ============================================================================


def test_v1_2_dc001_lifecycle_gates_fail_closed() -> None:
    client = _client()
    r = client.get("/api/v1/projects/DC-001/gates")
    assert r.status_code == 200
    data = r.json()
    assert len(data["gates"]) == 7
    assert [g["gate_id"] for g in data["gates"]] == ["G0", "G1", "G2", "G3", "G4", "G5", "G6"]
    assert data["overall_gate_status"] == "CRITICAL_BLOCK"
    assert data["current_gate"] == "G1"
    by_g = {g["gate_id"]: g for g in data["gates"]}
    assert by_g["G0"]["progressed"] is True
    assert by_g["G2"]["progressed"] is False
    assert by_g["G3"]["progressed"] is False
    assert by_g["G6"]["progressed"] is False


def test_v1_2_clean_project_progresses_all_g0_to_g6_gates() -> None:
    project = _clean_v1_2_project()
    res = evaluate_lifecycle_gates(project, audit_event_count=2)
    assert res.overall_gate_status == GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL
    assert all(g.progressed for g in res.gates)


# ============================================================================
# 5. SUPPLIER CAPA, COMMISSIONING CHECKLIST & GOVERNANCE
# ============================================================================


def test_v1_2_supplier_capa_delivery_and_equipment_qualification() -> None:
    client = _client()
    data = client.get("/api/v1/projects/DC-001/suppliers/assessment").json()
    by_id = {s["supplier_id"]: s for s in data["suppliers"]}
    assert by_id["SUP-003"]["capa_overdue_count"] == 1
    assert by_id["SUP-003"]["delivery_risk_flag"] is True
    assert by_id["SUP-002"]["delivery_risk_flag"] is True
    assert "UPS" in by_id["SUP-001"]["qualified_equipment_types"]

    # Overdue CAPA alone blocks readiness even if status is CONDITIONAL
    p = _clean_v1_2_project()
    p.suppliers[0].capa_overdue_count = 1
    res = evaluate_suppliers_and_evidence(p)
    assert res.suppliers[0].blocks_program_readiness is True


def test_v1_2_commissioning_gate_defs_witness_retest_and_checklist() -> None:
    client = _client()
    data = client.get("/api/v1/projects/DC-001/commissioning").json()
    assert len(data["gate_definitions"]) == 5
    assert data["witness_record_count"] == 1
    assert data["retest_record_count"] == 1
    assert len(data["handover_checklist"]) == 4
    checklist = {item["item_id"]: item for item in data["handover_checklist"]}
    assert checklist["HO-003"]["complete"] is True
    assert checklist["HO-004"]["complete"] is False

    # Clean project passes handover checklist
    p = _clean_v1_2_project()
    p.deficiencies = []
    cx = evaluate_commissioning(p)
    assert cx.handover_ready is True
    assert all(item.complete for item in cx.handover_checklist)


def test_v1_2_ai_agent_still_hard_blocked_even_on_clean_project() -> None:
    client = _client()
    clean = _clean_v1_2_project()
    client.post("/api/v1/projects", json=clean.model_dump(mode="json"))
    r = client.post(
        "/api/v1/projects/DC-V12-CLEAN/assets/AST-1/approvals",
        json={
            "approver_id": "agent-01",
            "approver_role": "AI_AGENT",
            "decision": "APPROVED",
            "rationale": "Attempting automated AI sign-off on clean facility.",
        },
    )
    assert r.status_code == 200
    assert r.json()["allowed"] is False


def test_v1_2_deficiency_status_enum_preserved() -> None:
    assert ActionStatus.CLOSED.value == "CLOSED"
    assert VerificationStatus.VERIFIED.value == "VERIFIED"
