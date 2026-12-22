"""Phase 0 unit & API integration tests for DataCenter IQ."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app


def _client() -> TestClient:
    app = create_app(db_path=":memory:")
    return TestClient(app)


def test_health_and_seeded_dc001_project() -> None:
    client = _client()
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["projects_loaded"] == 1

    projects = client.get("/api/v1/projects").json()
    assert len(projects) == 1
    assert projects[0]["project_id"] == "DC-001"
    assert projects[0]["synthetic_data_flag"] is True
    assert projects[0]["asset_count"] == 4
    assert projects[0]["supplier_count"] == 3


def test_dc001_readiness_detects_all_intentional_failure_modes() -> None:
    client = _client()
    resp = client.get("/api/v1/projects/DC-001/readiness")
    assert resp.status_code == 200
    data = resp.json()

    assert data["overall_gate_status"] == "CRITICAL_BLOCK"
    assert data["assets_evaluated"] == 4
    assert data["assets_blocked"] == 4
    assert data["advisory_only"] is True

    by_asset = {a["asset_id"]: a for a in data["asset_reports"]}

    # UPS-001: passing L1 FAT + incomplete L4 + missing IR thermography + open critical deficiency
    ups_codes = {f["finding_code"] for f in by_asset["UPS-001"]["findings"]}
    assert "REQUIRED_EVIDENCE_MISSING" in ups_codes
    assert "INCOMPLETE_COMMISSIONING_EVIDENCE" in ups_codes
    assert "OPEN_CRITICAL_DEFICIENCY" in ups_codes
    assert by_asset["UPS-001"]["verification_breakdown"]["VERIFIED"] == 1

    # SWG-001: electrical N+1 headroom constraint (11.2% < 15.0%)
    swg_codes = {f["finding_code"] for f in by_asset["SWG-001"]["findings"]}
    assert "MEASUREMENT_OUT_OF_SPEC" in swg_codes

    # CDU-001: thermal supply temp out of spec (34.8 degC > 32.0 degC)
    cdu_codes = {f["finding_code"] for f in by_asset["CDU-001"]["findings"]}
    assert "MEASUREMENT_OUT_OF_SPEC" in cdu_codes

    # RCK-001: supplier on QUALITY_HOLD + conflicting BOM revisions (REV-1.0 vs REV-1.2)
    rck_codes = {f["finding_code"] for f in by_asset["RCK-001"]["findings"]}
    assert "SUPPLIER_ON_QUALITY_HOLD" in rck_codes
    assert "CONFLICTING_EVIDENCE_REVISIONS" in rck_codes


def test_fail_closed_approval_blocks_ai_and_direct_override_and_logs_audit() -> None:
    client = _client()

    # 1. AI agent attempt must be denied
    r_ai = client.post(
        "/api/v1/projects/DC-001/assets/UPS-001/approvals",
        json={
            "approver_id": "orchestrator-agent",
            "approver_role": "AI_AGENT",
            "decision": "APPROVED",
            "rationale": "Attempting automated approval of UPS-001.",
        },
    )
    assert r_ai.status_code == 200
    assert r_ai.json()["allowed"] is False

    # 2. Direct APPROVED by Commissioning Lead on CRITICAL_BLOCK must be denied
    r_direct = client.post(
        "/api/v1/projects/DC-001/assets/UPS-001/approvals",
        json={
            "approver_id": "cx-lead-01",
            "approver_role": "COMMISSIONING_LEAD",
            "decision": "APPROVED",
            "rationale": "Trying to bypass critical block without conditional waiver.",
        },
    )
    assert r_direct.status_code == 200
    assert r_direct.json()["allowed"] is False

    # 3. Executive conditional waiver by INFRASTRUCTURE_DIRECTOR is allowed and audited
    r_waiver = client.post(
        "/api/v1/projects/DC-001/assets/UPS-001/approvals",
        json={
            "approver_id": "dir-infra-01",
            "approver_role": "INFRASTRUCTURE_DIRECTOR",
            "decision": "WAIVED_WITH_CONDITIONS",
            "rationale": "Temporary L3 energization waiver with 48h BMS SCADA closure condition.",
        },
    )
    assert r_waiver.status_code == 200
    assert r_waiver.json()["allowed"] is True

    # 4. Verify immutable audit trail captured all 3 attempts + initial seed
    audits = client.get("/api/v1/projects/DC-001/audit-events").json()
    assert len(audits) >= 4
    outcomes = [e["outcome"] for e in audits]
    assert "DENIED" in outcomes
    assert "ALLOWED" in outcomes


def test_risks_sorted_by_exposure_score() -> None:
    client = _client()
    risks = client.get("/api/v1/projects/DC-001/risks").json()
    assert len(risks) == 3
    scores = [r["severity_score"] * r["likelihood_score"] for r in risks]
    assert scores == sorted(scores, reverse=True)
    assert risks[0]["risk_id"] == "RSK-001"
