"""Phase 1 NPI Readiness unit and API integration tests for DataCenter IQ."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.domain.enums import AssetDomain, CommissioningLevel, GateStatus, SupplierStatus
from app.engines.npi import evaluate_npi_readiness
from app.main import create_app
from app.schemas.contracts import Asset, EvidenceArtifact, ProjectCreate, Requirement, Supplier


def _client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def test_dc001_npi_readiness_scores_and_fail_closed_gate() -> None:
    client = _client()
    r = client.get("/api/v1/projects/DC-001/npi/readiness")
    assert r.status_code == 200
    data = r.json()

    assert data["project_id"] == "DC-001"
    assert data["overall_gate_status"] == "CRITICAL_BLOCK"
    assert data["config_conflict_count"] == 1
    assert data["open_critical_items"] >= 5
    assert data["advisory_only"] is True

    by_asset = {a["asset_id"]: a for a in data["asset_scores"]}
    # RCK-001 has QUALITY_HOLD supplier (0), config conflict (0), 0 verified reqs, and high risk
    assert by_asset["RCK-001"]["config_baseline_score"] == 0.0
    assert by_asset["RCK-001"]["supplier_readiness_score"] == 0.0
    assert by_asset["RCK-001"]["npi_readiness_score"] < 20.0
    assert by_asset["RCK-001"]["gate_status"] == "CRITICAL_BLOCK"


def test_dc001_config_conflicts_detects_rck001_bom_revision_conflict() -> None:
    client = _client()
    r = client.get("/api/v1/projects/DC-001/npi/config-conflicts")
    assert r.status_code == 200
    conflicts = r.json()

    assert len(conflicts) == 1
    c = conflicts[0]
    assert c["asset_id"] == "RCK-001"
    assert c["requirement_id"] == "RCK-R-001"
    assert c["conflict_type"] == "MULTIPLE_CONFLICTING_REVISIONS"
    assert c["submitted_revisions"] == ["REV-1.0", "REV-1.2"]
    assert set(c["conflicting_evidence_ids"]) == {"EVD-RCK-001A", "EVD-RCK-001B"}


def test_dc001_open_items_prioritizes_critical_items_first() -> None:
    client = _client()
    r = client.get("/api/v1/projects/DC-001/npi/open-items")
    assert r.status_code == 200
    items = r.json()

    assert len(items) >= 6
    assert items[0]["severity"] == "CRITICAL"
    item_ids = {i["item_id"] for i in items}
    assert "DEF-001" in item_ids


def test_clean_npi_asset_scores_100_and_is_eligible_for_human_approval() -> None:
    now = datetime(2026, 12, 21, 18, 0, 0, tzinfo=timezone.utc)
    project = ProjectCreate(
        project_id="DC-CLEAN",
        name="Synthetic Clean NPI Baseline",
        site="Austin",
        facility="Building-02",
        suppliers=[
            Supplier(
                supplier_id="SUP-CLEAN",
                name="CleanPower Synthetic",
                category="Electrical",
                qualification_status=SupplierStatus.QUALIFIED,
                open_ncr_count=0,
                quality_score=98.0,
            )
        ],
        assets=[
            Asset(
                asset_id="RCK-CLEAN",
                name="Verified AI Compute Rack",
                domain=AssetDomain.HARDWARE_NPI,
                system="IT Infrastructure",
                subsystem="Compute Rack",
                supplier_id="SUP-CLEAN",
                site="Austin",
                facility="Building-02",
                target_cx_level=CommissioningLevel.L3_PRE_FUNC,
            )
        ],
        requirements=[
            Requirement(
                requirement_id="RCK-CLEAN-R1",
                asset_id="RCK-CLEAN",
                domain=AssetDomain.HARDWARE_NPI,
                title="Locked BOM Baseline",
                cx_level=CommissioningLevel.L3_PRE_FUNC,
                required_spec_revision="REV-1.0",
                mandatory=True,
                applicable=True,
                requires_calibration=False,
            )
        ],
        evidence=[
            EvidenceArtifact(
                evidence_id="EVD-CLEAN-1",
                title="Signed BOM Baseline",
                asset_id="RCK-CLEAN",
                requirement_id="RCK-CLEAN-R1",
                cx_level=CommissioningLevel.L3_PRE_FUNC,
                spec_revision="REV-1.0",
                supplier_id="SUP-CLEAN",
                sha256="1" * 64,
                submitted_at=now,
                is_complete=True,
            )
        ],
    )

    res = evaluate_npi_readiness(project, evaluation_time=now)
    assert res.overall_npi_score == 100.0
    assert res.overall_gate_status == GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL
    assert res.config_conflict_count == 0
    assert res.open_critical_items == 0
