"""Unit and governance invariant tests for DataCenter IQ Milestone 1."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from core.schemas import (
    AcceptanceLimit,
    Approval,
    ApprovalDecision,
    Asset,
    CommissioningLevel,
    EvidenceArtifact,
    Finding,
    GateStatus,
    Measurement,
    Project,
    Requirement,
    Severity,
)
from engineering.readiness_engine import evaluate_asset_readiness, render_markdown_report
from governance.gate_policy import (
    GovernanceViolationError,
    evaluate_gate_transition,
    verify_finding_provenance,
)

ROOT = Path(__file__).resolve().parents[1]
EVAL_TIME = datetime(2026, 12, 20, 18, 0, 0, tzinfo=timezone.utc)


def _load_dc001() -> Project:
    raw = json.loads((ROOT / "data" / "dc001_ups_sample.json").read_text(encoding="utf-8"))
    return Project.model_validate(raw)


def test_dc001_ups_readiness_triggers_critical_block() -> None:
    project = _load_dc001()
    report = evaluate_asset_readiness(project, asset_id="UPS-001", evaluation_time=EVAL_TIME)

    assert report.overall_gate_status == GateStatus.CRITICAL_BLOCK
    assert report.requirements_total == 4
    assert report.requirements_passed == 1
    assert report.advisory_only is True
    assert report.human_approval_required is True

    codes = {f.finding_code for f in report.findings}
    assert codes == {
        "INCOMPLETE_COMMISSIONING_EVIDENCE",
        "REQUIRED_TEST_EVIDENCE_MISSING",
        "MEASUREMENT_OUT_OF_SPEC",
    }
    assert len(report.actions) == 3

    md = render_markdown_report(report)
    assert "CRITICAL_BLOCK" in md
    assert "UPS-001" in md


def test_measurement_rejects_naive_timestamp_and_empty_unit() -> None:
    with pytest.raises(ValidationError):
        Measurement(
            measurement_id="M-1",
            asset_id="UPS-001",
            test_run_id="T-1",
            parameter="temp",
            value=25.0,
            unit="   ",
            recorded_at=EVAL_TIME,
        )

    with pytest.raises(ValidationError):
        Measurement(
            measurement_id="M-2",
            asset_id="UPS-001",
            test_run_id="T-1",
            parameter="temp",
            value=25.0,
            unit="degC",
            recorded_at=datetime(2026, 12, 20, 18, 0, 0),  # naive timestamp
        )


def test_expired_calibration_and_spec_mismatch_block_gate() -> None:
    project = Project(
        project_id="DC-TEST",
        name="Synthetic Calibration & Spec Test",
        site="Austin",
        facility="Building-02",
        assets=[
            Asset(
                asset_id="CDU-001",
                name="Liquid Cooling Distribution Unit",
                system="Mechanical",
                subsystem="Liquid Cooling",
                supplier="CoolFlow Synthetic",
                site="Austin",
                facility="Building-02",
                target_cx_level=CommissioningLevel.L4_FPT,
            )
        ],
        requirements=[
            Requirement(
                requirement_id="CDU-R-001",
                asset_id="CDU-001",
                title="CDU Supply Temp & Differential Pressure",
                cx_level=CommissioningLevel.L4_FPT,
                required_spec_revision="REV-3.0",
                mandatory=True,
                requires_calibration=True,
                acceptance_limits={
                    "supply_temp_c": AcceptanceLimit(
                        min_value=20.0, max_value=32.0, expected_unit="degC"
                    )
                },
            )
        ],
        evidence=[
            EvidenceArtifact(
                evidence_id="EVD-CDU-1",
                title="CDU FPT Log",
                asset_id="CDU-001",
                requirement_id="CDU-R-001",
                cx_level=CommissioningLevel.L4_FPT,
                spec_revision="REV-2.0",  # mismatch
                source_supplier="CoolFlow Synthetic",
                sha256="d" * 64,
                submitted_at=EVAL_TIME,
                calibration_valid_until=datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                is_complete=True,
                measurements=[
                    Measurement(
                        measurement_id="M-CDU-1",
                        asset_id="CDU-001",
                        test_run_id="CDU-FPT-001",
                        parameter="supply_temp_c",
                        value=25.5,
                        unit="degC",
                        recorded_at=EVAL_TIME,
                    )
                ],
            )
        ],
    )

    report = evaluate_asset_readiness(project, asset_id="CDU-001", evaluation_time=EVAL_TIME)
    codes = {f.finding_code for f in report.findings}
    assert report.overall_gate_status == GateStatus.CRITICAL_BLOCK
    assert "SPEC_REVISION_MISMATCH" in codes
    assert "EXPIRED_TEST_CALIBRATION" in codes


def test_clean_asset_is_eligible_for_human_approval_only_with_authorized_role() -> None:
    project = _load_dc001()
    # Keep only the passing requirement UPS-R-001
    project.requirements = [r for r in project.requirements if r.requirement_id == "UPS-R-001"]
    project.evidence = [e for e in project.evidence if e.requirement_id == "UPS-R-001"]

    report = evaluate_asset_readiness(project, asset_id="UPS-001", evaluation_time=EVAL_TIME)
    assert report.overall_gate_status == GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL
    assert report.findings == []

    # No approval -> denied
    allowed, _ = evaluate_gate_transition(report, None)
    assert allowed is False

    # AI agent approval -> denied
    ai_approval = Approval(
        approval_id="APR-1",
        asset_id="UPS-001",
        target_cx_level=CommissioningLevel.L4_FPT,
        approver_id="agent-01",
        approver_role="AI_AGENT",
        decision=ApprovalDecision.APPROVED,
        rationale="All requirements passed deterministic checks.",
        decided_at=EVAL_TIME,
    )
    allowed, _ = evaluate_gate_transition(report, ai_approval)
    assert allowed is False

    # Authorized human Commissioning Lead -> allowed
    human_approval = Approval(
        approval_id="APR-2",
        asset_id="UPS-001",
        target_cx_level=CommissioningLevel.L4_FPT,
        approver_id="eng-lead-42",
        approver_role="COMMISSIONING_LEAD",
        decision=ApprovalDecision.APPROVED,
        rationale="Reviewed FAT report EVD-0001 and verified calibration.",
        decided_at=EVAL_TIME,
    )
    allowed, _ = evaluate_gate_transition(report, human_approval)
    assert allowed is True


def test_critical_block_cannot_be_directly_approved_and_provenance_is_enforced() -> None:
    project = _load_dc001()
    report = evaluate_asset_readiness(project, asset_id="UPS-001", evaluation_time=EVAL_TIME)

    direct_approval = Approval(
        approval_id="APR-3",
        asset_id="UPS-001",
        target_cx_level=CommissioningLevel.L4_FPT,
        approver_id="eng-lead-42",
        approver_role="COMMISSIONING_LEAD",
        decision=ApprovalDecision.APPROVED,
        rationale="Trying to approve despite critical blocks.",
        decided_at=EVAL_TIME,
    )
    allowed, _ = evaluate_gate_transition(report, direct_approval)
    assert allowed is False

    # Provenance validator rejects findings without evidence hashes
    bad_finding = Finding(
        finding_id="FND-BAD",
        asset_id="UPS-001",
        requirement_id="UPS-R-004",
        finding_code="MEASUREMENT_OUT_OF_SPEC",
        severity=Severity.CRITICAL,
        summary="Claim without evidence reference.",
        evidence_refs=[],
        evidence_hashes=[],
        gate_status=GateStatus.CRITICAL_BLOCK,
        advisory_only=True,
    )
    with pytest.raises(GovernanceViolationError):
        verify_finding_provenance(bad_finding)
