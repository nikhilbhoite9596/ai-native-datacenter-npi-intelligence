"""Deterministic asset readiness and commissioning evidence evaluator."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from core.schemas import (
    Action,
    EvidenceArtifact,
    Finding,
    GateStatus,
    Project,
    ReadinessReport,
    Requirement,
    Severity,
)
from governance.gate_policy import verify_finding_provenance

_GATE_PRECEDENCE: dict[GateStatus, int] = {
    GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL: 0,
    GateStatus.REVIEW_REQUIRED: 1,
    GateStatus.CRITICAL_BLOCK: 2,
}


def _worst_gate(current: GateStatus, candidate: GateStatus) -> GateStatus:
    return candidate if _GATE_PRECEDENCE[candidate] > _GATE_PRECEDENCE[current] else current


def _evaluate_requirement(
    req: Requirement,
    artifacts: list[EvidenceArtifact],
    eval_time: datetime,
    finding_counter: list[int],
    action_counter: list[int],
) -> tuple[list[Finding], list[Action]]:
    findings: list[Finding] = []
    actions: list[Action] = []

    def next_finding_id() -> str:
        finding_counter[0] += 1
        return f"FND-{finding_counter[0]:04d}"

    def next_action_id() -> str:
        action_counter[0] += 1
        return f"ACT-{action_counter[0]:04d}"

    if not artifacts:
        fid = next_finding_id()
        findings.append(
            Finding(
                finding_id=fid,
                asset_id=req.asset_id,
                requirement_id=req.requirement_id,
                finding_code="REQUIRED_TEST_EVIDENCE_MISSING",
                severity=Severity.CRITICAL,
                summary=(
                    f"No evidence artifact registered for mandatory requirement "
                    f"{req.requirement_id} ({req.title})."
                ),
                evidence_refs=[],
                evidence_hashes=[],
                gate_status=GateStatus.CRITICAL_BLOCK,
                advisory_only=True,
            )
        )
        actions.append(
            Action(
                action_id=next_action_id(),
                finding_id=fid,
                asset_id=req.asset_id,
                owner_role="SUPPLIER_QUALITY_ENGINEER",
                description=(
                    f"Obtain and register signed evidence package for {req.requirement_id} "
                    f"(spec {req.required_spec_revision})."
                ),
                due_days=3,
            )
        )
        return findings, actions

    for evd in artifacts:
        if not evd.is_complete:
            fid = next_finding_id()
            findings.append(
                Finding(
                    finding_id=fid,
                    asset_id=req.asset_id,
                    requirement_id=req.requirement_id,
                    finding_code="INCOMPLETE_COMMISSIONING_EVIDENCE",
                    severity=Severity.CRITICAL,
                    summary=(
                        f"Evidence {evd.evidence_id} ({evd.title}) is marked incomplete "
                        f"for {req.cx_level.value}."
                    ),
                    evidence_refs=[evd.evidence_id],
                    evidence_hashes=[evd.sha256],
                    gate_status=GateStatus.CRITICAL_BLOCK,
                    advisory_only=True,
                )
            )
            actions.append(
                Action(
                    action_id=next_action_id(),
                    finding_id=fid,
                    asset_id=req.asset_id,
                    owner_role="COMMISSIONING_ENGINEER",
                    description=(
                        f"Complete remaining test steps and upload signed closure package "
                        f"for {evd.evidence_id}."
                    ),
                    due_days=2,
                )
            )

        if evd.spec_revision != req.required_spec_revision:
            fid = next_finding_id()
            gate = GateStatus.CRITICAL_BLOCK if req.mandatory else GateStatus.REVIEW_REQUIRED
            findings.append(
                Finding(
                    finding_id=fid,
                    asset_id=req.asset_id,
                    requirement_id=req.requirement_id,
                    finding_code="SPEC_REVISION_MISMATCH",
                    severity=Severity.MAJOR,
                    summary=(
                        f"Evidence {evd.evidence_id} references spec {evd.spec_revision}, "
                        f"but {req.requirement_id} requires {req.required_spec_revision}."
                    ),
                    evidence_refs=[evd.evidence_id],
                    evidence_hashes=[evd.sha256],
                    gate_status=gate,
                    advisory_only=True,
                )
            )
            actions.append(
                Action(
                    action_id=next_action_id(),
                    finding_id=fid,
                    asset_id=req.asset_id,
                    owner_role="NPI_ENGINEER",
                    description=(
                        f"Re-validate {req.requirement_id} against approved spec "
                        f"{req.required_spec_revision} or issue formal ECN disposition."
                    ),
                    due_days=5,
                )
            )

        if req.requires_calibration:
            if evd.calibration_valid_until is None or evd.calibration_valid_until < eval_time:
                fid = next_finding_id()
                findings.append(
                    Finding(
                        finding_id=fid,
                        asset_id=req.asset_id,
                        requirement_id=req.requirement_id,
                        finding_code="EXPIRED_TEST_CALIBRATION",
                        severity=Severity.CRITICAL,
                        summary=(
                            f"Test instrument calibration for {evd.evidence_id} is missing or "
                            f"expired as of {eval_time.isoformat()}."
                        ),
                        evidence_refs=[evd.evidence_id],
                        evidence_hashes=[evd.sha256],
                        gate_status=GateStatus.CRITICAL_BLOCK,
                        advisory_only=True,
                    )
                )
                actions.append(
                    Action(
                        action_id=next_action_id(),
                        finding_id=fid,
                        asset_id=req.asset_id,
                        owner_role="COMMISSIONING_ENGINEER",
                        description=(
                            f"Provide valid NIST-traceable calibration certificate and re-verify "
                            f"measurements for {evd.evidence_id}."
                        ),
                        due_days=3,
                    )
                )

        for meas in evd.measurements:
            limit = req.acceptance_limits.get(meas.parameter)
            if limit is None:
                continue

            if meas.unit != limit.expected_unit:
                fid = next_finding_id()
                findings.append(
                    Finding(
                        finding_id=fid,
                        asset_id=req.asset_id,
                        requirement_id=req.requirement_id,
                        finding_code="MEASUREMENT_UNIT_MISMATCH",
                        severity=Severity.MAJOR,
                        summary=(
                            f"Measurement {meas.measurement_id} ({meas.parameter}) recorded in "
                            f"'{meas.unit}', expected '{limit.expected_unit}'."
                        ),
                        evidence_refs=[evd.evidence_id],
                        evidence_hashes=[evd.sha256],
                        gate_status=GateStatus.CRITICAL_BLOCK,
                        advisory_only=True,
                    )
                )
                continue

            below_min = limit.min_value is not None and meas.value < limit.min_value
            above_max = limit.max_value is not None and meas.value > limit.max_value
            if below_min or above_max:
                fid = next_finding_id()
                bounds = f"[{limit.min_value}, {limit.max_value}] {limit.expected_unit}"
                findings.append(
                    Finding(
                        finding_id=fid,
                        asset_id=req.asset_id,
                        requirement_id=req.requirement_id,
                        finding_code="MEASUREMENT_OUT_OF_SPEC",
                        severity=Severity.CRITICAL,
                        summary=(
                            f"Measurement {meas.measurement_id} ({meas.parameter}={meas.value} "
                            f"{meas.unit}) is outside acceptance envelope {bounds}."
                        ),
                        evidence_refs=[evd.evidence_id],
                        evidence_hashes=[evd.sha256],
                        gate_status=GateStatus.CRITICAL_BLOCK,
                        advisory_only=True,
                    )
                )
                actions.append(
                    Action(
                        action_id=next_action_id(),
                        finding_id=fid,
                        asset_id=req.asset_id,
                        owner_role="INFRASTRUCTURE_ENGINEER",
                        description=(
                            f"Investigate out-of-spec {meas.parameter} ({meas.value} {meas.unit}) "
                            f"on {req.asset_id}, remediate root cause, and re-test."
                        ),
                        due_days=2,
                    )
                )

    return findings, actions


def evaluate_asset_readiness(
    project: Project,
    asset_id: str,
    evaluation_time: Optional[datetime] = None,
) -> ReadinessReport:
    """Deterministically evaluate all requirements and evidence for a single asset."""
    eval_time = (
        evaluation_time.astimezone(timezone.utc)
        if evaluation_time is not None
        else datetime.now(timezone.utc)
    )

    matching_assets = [a for a in project.assets if a.asset_id == asset_id]
    if not matching_assets:
        raise ValueError(f"Asset '{asset_id}' not found in project '{project.project_id}'.")
    asset = matching_assets[0]

    asset_reqs = [r for r in project.requirements if r.asset_id == asset_id]
    evidence_by_req: dict[str, list[EvidenceArtifact]] = {}
    for evd in project.evidence:
        if evd.asset_id == asset_id:
            evidence_by_req.setdefault(evd.requirement_id, []).append(evd)

    all_findings: list[Finding] = []
    all_actions: list[Action] = []
    finding_counter = [0]
    action_counter = [0]
    passed_count = 0
    overall_gate = GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL

    for req in asset_reqs:
        req_findings, req_actions = _evaluate_requirement(
            req=req,
            artifacts=evidence_by_req.get(req.requirement_id, []),
            eval_time=eval_time,
            finding_counter=finding_counter,
            action_counter=action_counter,
        )
        for finding in req_findings:
            verify_finding_provenance(finding)
            overall_gate = _worst_gate(overall_gate, finding.gate_status)

        if not req_findings:
            passed_count += 1

        all_findings.extend(req_findings)
        all_actions.extend(req_actions)

    return ReadinessReport(
        report_id=f"RPT-{project.project_id}-{asset.asset_id}",
        project_id=project.project_id,
        asset_id=asset.asset_id,
        target_cx_level=asset.target_cx_level,
        evaluated_at=eval_time,
        overall_gate_status=overall_gate,
        requirements_total=len(asset_reqs),
        requirements_passed=passed_count,
        findings=all_findings,
        actions=all_actions,
        advisory_only=True,
        human_approval_required=True,
    )


def render_markdown_report(report: ReadinessReport) -> str:
    """Render a traceable Markdown readiness brief for engineering review."""
    lines = [
        f"# Readiness Report: {report.asset_id} ({report.project_id})",
        "",
        f"- **Target Gate:** `{report.target_cx_level.value}`",
        f"- **Overall Gate Status:** `{report.overall_gate_status.value}`",
        f"- **Requirements Passed:** {report.requirements_passed}/{report.requirements_total}",
        f"- **Evaluated At (UTC):** {report.evaluated_at.isoformat()}",
        f"- **Authority Mode:** Advisory only — human sign-off required",
        "",
        "## Findings",
    ]
    if not report.findings:
        lines.append("- None. All mandatory requirements passed deterministic checks.")
    else:
        for f in report.findings:
            refs = ", ".join(f.evidence_refs) if f.evidence_refs else "NONE"
            lines.append(
                f"- **{f.finding_id}** [`{f.severity.value}` | `{f.gate_status.value}`] "
                f"`{f.finding_code}` ({f.requirement_id}) — {f.summary} *(Evidence: {refs})*"
            )

    lines.extend(["", "## Required Corrective Actions"])
    if not report.actions:
        lines.append("- None.")
    else:
        for a in report.actions:
            lines.append(
                f"- **{a.action_id}** ({a.owner_role}, due in {a.due_days}d) — {a.description} "
                f"*(Ref: {a.finding_id})*"
            )

    return "\n".join(lines)
