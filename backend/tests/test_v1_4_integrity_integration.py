"""DataCenter IQ v1.4 Integrity, Fail-Closed Defects (E-01/T-01/M-01/E-02) & Serving Tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.domain.enums import GateStatus
from app.engines.electrical import ValidatedElectricalCalcInput, calculate_validated_electrical
from app.engines.mechanical import evaluate_mechanical_systems
from app.engines.thermal import ValidatedThermalCalcInput, calculate_validated_thermal
from app.main import create_app


def _client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def test_e01_electrical_omitted_study_flags_fail_closed() -> None:
    inp = ValidatedElectricalCalcInput(
        asset_id="SWG-001",
        total_modules=5,
        module_capacity_kw=500.0,
        required_capacity_kw=1200.0,
        pcc_location="MV-BUS-A",
        voltage_class="1kV-69kV",
        isc_il_ratio=30.0,
        voltage_thd_pct=2.0,
        current_tdd_pct=3.5,
        available_fault_current_ka=70.0,
        switchgear_aic_rating_ka=100.0,
        busbar_rated_amps=2000.0,
    )
    assert inp.short_time_withstand_verified is False
    assert inp.peak_withstand_verified is False
    assert inp.coordination_study_verified is False
    assert inp.arc_flash_study_verified is False
    res = calculate_validated_electrical(inp)
    assert res.status == "FAILED"
    assert res.all_fault_studies_verified is False
    assert "SHORT_CIRCUIT_SUITABILITY_AND_STUDIES" in res.checks_failed
    assert res.engine_version == "1.4.0-validated"
    assert res.calculation_provenance == "deterministic-backend-v1.4"


def test_t01_thermal_omitted_temp_stabilized_fails_closed() -> None:
    inp = ValidatedThermalCalcInput(
        asset_id="CDU-001",
        supply_temp_c=27.5,
        delta_t_c=10.0,
        connected_load_kw=1100.0,
        design_peak_load_kw=1000.0,
        actual_operating_load_kw=820.0,
        nominal_cdu_capacity_kw=1500.0,
        available_redundant_capacity_kw=1250.0,
        configured_flow_lpm=1550.0,
        loop_dp_kpa=110.0,
        filter_dp_kpa=20.0,
        fouling_allowance_kpa=15.0,
        pump_head_at_required_flow_kpa=200.0,
        test_procedure_id="PROC-HYDRO-001",
        instrument_accuracy_kpa=0.25,
        leak_test_initial_pressure_kpa=400.0,
        leak_test_final_pressure_kpa=399.0,
        hold_duration_min=120.0,
    )
    assert inp.temp_stabilized is False
    res = calculate_validated_thermal(inp)
    assert res.status == "FAILED"
    assert "LEAK_TEST_PROCEDURE" in res.checks_failed
    assert res.engine_version == "1.4.0-validated"
    assert res.calculation_provenance == "deterministic-backend-v1.4"
    check_names = {c.check_name for c in res.checks}
    assert "PRESSURE_HEAD_MARGIN_ASSESSMENT" in check_names
    flow_check = next(c for c in res.checks if c.check_name == "FLOW_ENERGY_BALANCE")
    assert any("glycol" in a.lower() for a in flow_check.assumptions)


@pytest.mark.parametrize(
    ("bad_hashes", "expected_fragment"),
    [
        ([], "does not match"),
        (["d" * 64, "e" * 64], "does not match"),
        (["INVALID_SHORT_HASH"], "Malformed SHA-256"),
        (["D" * 64], "Malformed SHA-256"),
    ],
)
def test_m01_mechanical_strict_sha256_parity(
    bad_hashes: list[str], expected_fragment: str
) -> None:
    app = create_app(db_path=":memory:")
    project = app.state.repo.get_project("DC-001")
    project.mechanical_equipment[0]["evidence_sha256s"] = bad_hashes
    res = evaluate_mechanical_systems(project)
    assert res.overall_gate_status == GateStatus.CRITICAL_BLOCK
    pmp = next(e for e in res.equipment if e.equipment_id == "MECH-PMP-001")
    assert pmp.gate_status == GateStatus.CRITICAL_BLOCK
    assert expected_fragment in " ".join(pmp.blocking_reasons)


def test_e02_legacy_calc_routes_deprecated_in_openapi() -> None:
    client = _client()
    schema = client.get("/openapi.json").json()
    for path in (
        "/api/v1/calculations/electrical",
        "/api/v1/calculations/electrical/advanced",
        "/api/v1/calculations/thermal",
        "/api/v1/calculations/thermal/advanced",
    ):
        assert schema["paths"][path]["post"].get("deprecated") is True
    for path in (
        "/api/v1/calculations/electrical/validated",
        "/api/v1/calculations/thermal/validated",
    ):
        assert schema["paths"][path]["post"].get("deprecated") is not True


def test_v14_app_version_and_static_serving() -> None:
    client = _client()
    schema = client.get("/openapi.json").json()
    assert schema["info"]["version"] == "1.5.2"
    assert "v1.5.2" in client.get("/").text
    assert client.get("/assets/app.css").status_code == 200


def test_v141_health_exposes_version_commit_and_engine() -> None:
    client = _client()
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    data = r.json()
    assert data["version"] == "1.5.2"
    assert data["engine_version"] == "1.5.2-verified"
    assert isinstance(data["commit_sha"], str) and len(data["commit_sha"]) > 0


def test_v141_release_manifest_hashes_match_disk() -> None:
    import hashlib
    import json
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[2]
    manifest = json.loads((repo_root / "docs" / "release_manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "1.5.2"
    assert manifest["ruff_errors"] == 0
    for rel, meta in manifest["files"].items():
        canon = (repo_root / rel).read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        actual = hashlib.sha256(canon).hexdigest()
        assert actual == meta["sha256"], f"SHA-256 mismatch for {rel}"


def test_v141_validated_endpoints_fail_closed_when_flags_omitted() -> None:
    client = _client()
    el = client.post(
        "/api/v1/calculations/electrical/validated",
        json={
            "asset_id": "SWG-001",
            "total_modules": 5,
            "module_capacity_kw": 500.0,
            "required_capacity_kw": 1200.0,
            "pcc_location": "MV-BUS-A",
            "voltage_class": "1kV-69kV",
            "isc_il_ratio": 30.0,
            "voltage_thd_pct": 2.0,
            "current_tdd_pct": 3.5,
            "available_fault_current_ka": 70.0,
            "switchgear_aic_rating_ka": 100.0,
            "busbar_rated_amps": 2000.0,
        },
    )
    assert el.status_code == 200
    assert el.json()["status"] == "FAILED"
    assert "SHORT_CIRCUIT_SUITABILITY_AND_STUDIES" in el.json()["checks_failed"]

    th = client.post(
        "/api/v1/calculations/thermal/validated",
        json={
            "asset_id": "CDU-001",
            "supply_temp_c": 27.5,
            "delta_t_c": 10.0,
            "connected_load_kw": 1100.0,
            "design_peak_load_kw": 1000.0,
            "actual_operating_load_kw": 820.0,
            "nominal_cdu_capacity_kw": 1500.0,
            "available_redundant_capacity_kw": 1250.0,
            "configured_flow_lpm": 1550.0,
            "loop_dp_kpa": 110.0,
            "filter_dp_kpa": 20.0,
            "fouling_allowance_kpa": 15.0,
            "pump_head_at_required_flow_kpa": 200.0,
            "test_procedure_id": "PROC-HYDRO-001",
            "instrument_accuracy_kpa": 0.25,
            "leak_test_initial_pressure_kpa": 400.0,
            "leak_test_final_pressure_kpa": 399.0,
            "hold_duration_min": 120.0,
        },
    )
    assert th.status_code == 200
    assert th.json()["status"] == "FAILED"
    assert "LEAK_TEST_PROCEDURE" in th.json()["checks_failed"]
