"""DataCenter IQ v1.5.0 — Unified 9-Part Contract, Pump Curve, Traceability & Dependencies."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from fastapi.testclient import TestClient

from app.domain.engineering_contract import ENGINE_VERSION_V1_5, UnifiedEngineeringAssessment
from app.engines.mechanical import PumpOperatingPointInput, calculate_pump_operating_point
from app.engines.thermal import solve_pump_operating_point
from app.main import create_app


def _client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def _base_pump_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "equipment_id": "MECH-PMP-001",
        "asset_id": "CDU-001",
        "pump_shutoff_head_kpa": 360.0,
        "pump_curve_coeff_a": 0.000045,
        "static_head_kpa": 40.0,
        "system_resistance_coeff_k": 0.00006,
        "required_flow_lpm": 1500.0,
        "bep_min_lpm": 1400.0,
        "bep_max_lpm": 1900.0,
        "npsh_available_m": 4.5,
        "npsh_required_m": 3.0,
        "glycol_pct": 0.0,
        "glycol_adjusted_curve_provided": False,
        "evidence_ids": ["EVD-CDU-001"],
        "evidence_sha256s": ["d" * 64],
    }
    payload.update(overrides)
    return payload


def test_v15_unified_engineering_assessments_endpoint() -> None:
    client = _client()
    r = client.get("/api/v1/projects/DC-001/engineering-assessments")
    assert r.status_code == 200
    data = r.json()
    assert data["engine_version"] == ENGINE_VERSION_V1_5
    assert data["engineering_approved_count"] == 0
    assert data["assessment_count"] >= 7  # SWG-001, UPS-001, CDU-001, 4 MECH-*
    domains = {a["domain"] for a in data["assessments"]}
    assert domains == {"ELECTRICAL", "THERMAL", "MECHANICAL"}
    required_nine = {
        "inputs",
        "applicable_requirements",
        "calculations",
        "results",
        "validation_checks",
        "missing_information",
        "findings",
        "supporting_evidence",
        "human_approval",
    }
    for item in data["assessments"]:
        assert required_nine.issubset(item.keys())
        assert item["calculations"]["engine_version"] == "1.5.1-verified"
        assert item["human_approval"]["engineering_approved"] is False
        assert item["human_approval"]["human_approved"] is False
        assert item["human_approval"]["advisory_only"] is True


def test_v15_pump_operating_point_pass_math_vs_human_approval() -> None:
    inp = PumpOperatingPointInput(**_base_pump_payload())
    res = calculate_pump_operating_point(inp)
    assert isinstance(res, UnifiedEngineeringAssessment)
    expected_q = math.sqrt((360.0 - 40.0) / (0.000045 + 0.00006))
    expected_h = 40.0 + 0.00006 * (expected_q ** 2)
    assert abs(float(res.results["operating_flow_lpm"].value) - round(expected_q, 2)) <= 0.01
    assert abs(float(res.results["operating_head_kpa"].value) - round(expected_h, 2)) <= 0.01
    assert res.human_approval.calculation_mathematically_acceptable is True
    assert res.human_approval.engineering_approved is False
    assert res.human_approval.advisory_only is True


def test_v15_pump_operating_point_bep_violation() -> None:
    res = calculate_pump_operating_point(
        PumpOperatingPointInput(**_base_pump_payload(bep_min_lpm=1900.0, bep_max_lpm=2200.0))
    )
    assert res.human_approval.calculation_mathematically_acceptable is False
    assert any(f.finding_code == "PUMP_WITHIN_BEP_ENVELOPE" for f in res.findings)


def test_v15_pump_operating_point_npsh_cavitation_fail() -> None:
    res = calculate_pump_operating_point(
        PumpOperatingPointInput(**_base_pump_payload(npsh_available_m=3.2, npsh_required_m=3.0))
    )
    assert res.human_approval.calculation_mathematically_acceptable is False
    assert any(f.finding_code == "NPSH_CAVITATION_MARGIN" for f in res.findings)


def test_v15_pump_operating_point_glycol_warning_and_override() -> None:
    warn_res = calculate_pump_operating_point(
        PumpOperatingPointInput(**_base_pump_payload(glycol_pct=30.0))
    )
    assert warn_res.human_approval.calculation_mathematically_acceptable is False
    assert any(f.finding_code == "GLYCOL_CURVE_DERATING" for f in warn_res.findings)
    assert any("glycol" in m.lower() for m in warn_res.missing_information)

    ok_res = calculate_pump_operating_point(
        PumpOperatingPointInput(
            **_base_pump_payload(glycol_pct=30.0, glycol_adjusted_curve_provided=True)
        )
    )
    assert ok_res.human_approval.calculation_mathematically_acceptable is True
    assert ok_res.human_approval.engineering_approved is False


def test_v15_pump_operating_point_static_exceeds_shutoff_fails_closed() -> None:
    res = calculate_pump_operating_point(
        PumpOperatingPointInput(**_base_pump_payload(pump_shutoff_head_kpa=100.0, static_head_kpa=120.0))
    )
    assert float(res.results["operating_flow_lpm"].value) == 0.0
    assert res.human_approval.calculation_mathematically_acceptable is False


def test_v15_pump_operating_point_api_and_thermal_delegate() -> None:
    client = _client()
    r = client.post("/api/v1/calculations/mechanical/pump-operating-point", json=_base_pump_payload())
    assert r.status_code == 200
    body = r.json()
    assert body["human_approval"]["calculation_mathematically_acceptable"] is True
    assert body["human_approval"]["engineering_approved"] is False

    bad = client.post(
        "/api/v1/calculations/mechanical/pump-operating-point",
        json=_base_pump_payload(bep_min_lpm=2000.0, bep_max_lpm=1500.0),
    )
    assert bad.status_code == 422

    delegated = solve_pump_operating_point(**_base_pump_payload())
    assert isinstance(delegated, UnifiedEngineeringAssessment)


def test_v15_requirements_traceability_endpoint() -> None:
    client = _client()
    r = client.get("/api/v1/projects/DC-001/traceability")
    assert r.status_code == 200
    data = r.json()
    assert data["requirement_count"] == 6
    by_id = {c["requirement_id"]: c for c in data["chains"]}
    assert by_id["UPS-R-001"]["trace_complete"] is True
    assert by_id["UPS-R-003"]["trace_complete"] is False
    assert by_id["CDU-R-001"]["approval_status"] == "CRITICAL_BLOCK"
    assert "G4" in by_id["CDU-R-001"]["impacted_gates"]
    assert all(e["sha256_valid"] for e in by_id["SWG-R-001"]["evidence_ids"])


def test_v15_cross_domain_dependencies_blast_radius() -> None:
    client = _client()
    r = client.get("/api/v1/projects/DC-001/dependencies")
    assert r.status_code == 200
    data = r.json()
    assert data["edge_count"] >= 10
    assert data["active_root_cause_count"] == 5
    roots = {rc["root_id"]: rc for rc in data["root_causes"]}
    assert "RCK-001" in roots["MECH-PIP-001"]["downstream_nodes"]
    assert "G6" in roots["SUP-003"]["impacted_gates"]
    assert roots["SWG-001"]["blast_radius_count"] >= 5


def test_v15_lifecycle_trace_endpoint_seven_steps() -> None:
    client = _client()
    r = client.get("/api/v1/projects/DC-001/lifecycle-trace")
    assert r.status_code == 200
    data = r.json()
    assert data["trace_count"] == 2
    for trace in data["traces"]:
        assert len(trace["steps"]) == 9
        assert trace["steps"][0]["stage"] == "DETECTED"
        assert trace["steps"][8]["stage"] == "APPROVED_CLOSURE"
        assert trace["steps"][8]["status"] == "MISSING"


def test_v15_canonical_lf_manifest_hash_mode() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    manifest = json.loads((repo_root / "docs" / "release_manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "1.5.1"
    assert manifest["engine_version"] == "1.5.1-verified"
    assert manifest.get("hash_mode") == "canonical-lf"
    for rel, meta in manifest["files"].items():
        canon = (repo_root / rel).read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        assert hashlib.sha256(canon).hexdigest() == meta["sha256"]


def test_v15_missing_project_returns_404_on_new_endpoints() -> None:
    client = _client()
    for path in (
        "/api/v1/projects/NOPE/engineering-assessments",
        "/api/v1/projects/NOPE/traceability",
        "/api/v1/projects/NOPE/dependencies",
        "/api/v1/projects/NOPE/lifecycle-trace",
    ):
        assert client.get(path).status_code == 404
