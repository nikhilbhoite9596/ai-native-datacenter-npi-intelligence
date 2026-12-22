"""Phase 0 deterministic fail-closed readiness evaluator."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from app.domain.enums import (
    ActionStatus,
    GateStatus,
    Severity,
    SupplierStatus,
    VerificationStatus,
)
from app.governance.policy import verify_finding_invariants
from app.schemas.contracts import (
    ActionItem,
    Asset,
    AssetReadinessReport,
    EvidenceArtifact,
    Finding,
    ProjectCreate,
    ProjectReadinessResponse,
    Requirement,
    RequirementEvaluation,
)

_GATE_ORDER: dict[GateStatus, int] = {
    GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL: 0,
    GateStatus.REVIEW_REQUIRED: 1,
    GateStatus.CRITICAL_BLOCK: 2,
}


def _worst_gate(a: GateStatus, b: GateStatus) -> GateStatus:
    return b if _GATE_ORDER[b] > _GATE_ORDER[a] else a


def evaluate_asset(
    project: ProjectCreate,
    asset: Asset,
    eval_time: datetime,
) -> AssetReadinessReport:
    suppliers = {s.supplier_id: s for s in project.suppliers}
    reqs = [r for r in project.requirements if r.asset_id == asset.asset_id]
    evd_by_req: dict[str, list[EvidenceArtifact]] = {}
    for evd in project.evidence:
        if evd.asset_id == asset.asset_id:
            evd_by_req.setdefault(evd.requirement_id, []).append(evd)

    findings: list[Finding] = []
    actions: list[ActionItem] = []
    req_evals: list[RequirementEvaluation] = []
    breakdown: dict[str, int] = {status.value: 0 for status in VerificationStatus}
    overall_gate = GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL

    f_idx = 0
    a_idx = 0

    def add_finding(
        req_id: str,
        code: str,
        severity: Severity,
        v_status: VerificationStatus,
        summary: str,
        gate: GateStatus,
        owner_role: str,
        action_desc: str,
        due_days: int,
        evd_refs: Optional[list[str]] = None,
        evd_hashes: Optional[list[str]] = None,
    ) -> None:
        nonlocal f_idx, a_idx, overall_gate
        f_idx += 1
        a_idx += 1
        fid = f"FND-{asset.asset_id}-{f_idx:03d}"
        finding = Finding(
            finding_id=fid,
            asset_id=asset.asset_id,
            requirement_id=req_id,
            finding_code=code,
            severity=severity,
            verification_status=v_status,
            summary=summary,
            evidence_refs=evd_refs or [],
            evidence_hashes=evd_hashes or [],
            gate_status=gate,
            advisory_only=True,
        )
        verify_finding_invariants(finding)
        findings.append(finding)
        overall_gate = _worst_gate(overall_gate, gate)
        actions.append(
            ActionItem(
                action_id=f"ACT-{asset.asset_id}-{a_idx:03d}",
                finding_id=fid,
                asset_id=asset.asset_id,
                owner_role=owner_role,
                description=action_desc,
                due_days=due_days,
            )
        )

    # Supplier quality hold / conditional NCR check
    supplier = suppliers.get(asset.supplier_id)
    if supplier and supplier.qualification_status == SupplierStatus.QUALITY_HOLD:
        add_finding(
            req_id="SUPPLIER-QUAL",
            code="SUPPLIER_ON_QUALITY_HOLD",
            severity=Severity.CRITICAL,
            v_status=VerificationStatus.BLOCKED,
            summary=(
                f"Supplier {supplier.name} ({supplier.supplier_id}) is on QUALITY_HOLD "
                f"with {supplier.open_ncr_count} open NCR(s)."
            ),
            gate=GateStatus.CRITICAL_BLOCK,
            owner_role="SUPPLIER_QUALITY_ENGINEER",
            action_desc=f"Resolve open NCRs and lift quality hold for {supplier.supplier_id}.",
            due_days=3,
        )

    # Open critical commissioning deficiencies
    for d in project.deficiencies:
        if (
            d.asset_id == asset.asset_id
            and d.status != ActionStatus.CLOSED
            and d.severity == Severity.CRITICAL
        ):
            add_finding(
                req_id=d.deficiency_id,
                code="OPEN_CRITICAL_DEFICIENCY",
                severity=Severity.CRITICAL,
                v_status=VerificationStatus.BLOCKED,
                summary=f"Open critical deficiency {d.deficiency_id}: {d.description}",
                gate=GateStatus.CRITICAL_BLOCK,
                owner_role="COMMISSIONING_ENGINEER",
                action_desc=f"Remediate and close deficiency {d.deficiency_id}.",
                due_days=2,
            )

    for req in reqs:
        if not req.applicable:
            breakdown[VerificationStatus.NOT_APPLICABLE.value] += 1
            req_evals.append(
                RequirementEvaluation(
                    requirement_id=req.requirement_id,
                    title=req.title,
                    verification_status=VerificationStatus.NOT_APPLICABLE,
                )
            )
            continue

        artifacts = evd_by_req.get(req.requirement_id, [])
        req_codes: list[str] = []

        if not artifacts:
            code = "REQUIRED_EVIDENCE_MISSING"
            req_codes.append(code)
            add_finding(
                req_id=req.requirement_id,
                code=code,
                severity=Severity.CRITICAL,
                v_status=VerificationStatus.BLOCKED,
                summary=f"No evidence registered for mandatory requirement {req.requirement_id}.",
                gate=GateStatus.CRITICAL_BLOCK,
                owner_role="SUPPLIER_QUALITY_ENGINEER",
                action_desc=f"Upload signed evidence for {req.requirement_id} ({req.required_spec_revision}).",
                due_days=3,
            )
            breakdown[VerificationStatus.BLOCKED.value] += 1
            req_evals.append(
                RequirementEvaluation(
                    requirement_id=req.requirement_id,
                    title=req.title,
                    verification_status=VerificationStatus.BLOCKED,
                    finding_codes=req_codes,
                )
            )
            continue

        # Detect conflicting evidence revisions across submitted artifacts
        distinct_revs = sorted({a.spec_revision for a in artifacts})
        if len(distinct_revs) > 1:
            code = "CONFLICTING_EVIDENCE_REVISIONS"
            req_codes.append(code)
            add_finding(
                req_id=req.requirement_id,
                code=code,
                severity=Severity.CRITICAL,
                v_status=VerificationStatus.BLOCKED,
                summary=(
                    f"Conflicting evidence revisions {distinct_revs} submitted for "
                    f"{req.requirement_id} (required: {req.required_spec_revision})."
                ),
                gate=GateStatus.CRITICAL_BLOCK,
                owner_role="NPI_ENGINEER",
                action_desc=f"Reconcile conflicting revisions {distinct_revs} and supersede invalid artifact.",
                due_days=2,
                evd_refs=[a.evidence_id for a in artifacts],
                evd_hashes=[a.sha256 for a in artifacts],
            )

        req_failed = False
        req_blocked = len(distinct_revs) > 1

        for evd in artifacts:
            if not evd.is_complete:
                code = "INCOMPLETE_COMMISSIONING_EVIDENCE"
                req_codes.append(code)
                req_blocked = True
                add_finding(
                    req_id=req.requirement_id,
                    code=code,
                    severity=Severity.CRITICAL,
                    v_status=VerificationStatus.BLOCKED,
                    summary=f"Evidence {evd.evidence_id} is incomplete for {req.cx_level.value}.",
                    gate=GateStatus.CRITICAL_BLOCK,
                    owner_role="COMMISSIONING_ENGINEER",
                    action_desc=f"Complete remaining test steps and re-upload {evd.evidence_id}.",
                    due_days=2,
                    evd_refs=[evd.evidence_id],
                    evd_hashes=[evd.sha256],
                )

            if evd.spec_revision != req.required_spec_revision:
                code = "SPEC_REVISION_MISMATCH"
                req_codes.append(code)
                req_blocked = True
                add_finding(
                    req_id=req.requirement_id,
                    code=code,
                    severity=Severity.MAJOR,
                    v_status=VerificationStatus.BLOCKED,
                    summary=(
                        f"Evidence {evd.evidence_id} is {evd.spec_revision}, expected "
                        f"{req.required_spec_revision}."
                    ),
                    gate=GateStatus.CRITICAL_BLOCK if req.mandatory else GateStatus.REVIEW_REQUIRED,
                    owner_role="NPI_ENGINEER",
                    action_desc=f"Re-validate {req.requirement_id} against {req.required_spec_revision}.",
                    due_days=4,
                    evd_refs=[evd.evidence_id],
                    evd_hashes=[evd.sha256],
                )

            if req.requires_calibration and (
                evd.calibration_valid_until is None or evd.calibration_valid_until < eval_time
            ):
                code = "EXPIRED_TEST_CALIBRATION"
                req_codes.append(code)
                req_blocked = True
                add_finding(
                    req_id=req.requirement_id,
                    code=code,
                    severity=Severity.CRITICAL,
                    v_status=VerificationStatus.BLOCKED,
                    summary=f"Calibration certificate expired or missing for {evd.evidence_id}.",
                    gate=GateStatus.CRITICAL_BLOCK,
                    owner_role="COMMISSIONING_ENGINEER",
                    action_desc=f"Provide current calibration cert and re-verify {evd.evidence_id}.",
                    due_days=3,
                    evd_refs=[evd.evidence_id],
                    evd_hashes=[evd.sha256],
                )

            for meas in evd.measurements:
                limit = req.acceptance_limits.get(meas.parameter)
                if limit is None:
                    continue
                if meas.unit != limit.expected_unit:
                    code = "MEASUREMENT_UNIT_MISMATCH"
                    req_codes.append(code)
                    req_failed = True
                    add_finding(
                        req_id=req.requirement_id,
                        code=code,
                        severity=Severity.MAJOR,
                        v_status=VerificationStatus.FAILED,
                        summary=(
                            f"Measurement {meas.measurement_id} unit '{meas.unit}' != "
                            f"expected '{limit.expected_unit}'."
                        ),
                        gate=GateStatus.CRITICAL_BLOCK,
                        owner_role="INFRASTRUCTURE_ENGINEER",
                        action_desc=f"Correct unit conversion and re-submit {meas.measurement_id}.",
                        due_days=2,
                        evd_refs=[evd.evidence_id],
                        evd_hashes=[evd.sha256],
                    )
                    continue

                below = limit.min_value is not None and meas.value < limit.min_value
                above = limit.max_value is not None and meas.value > limit.max_value
                if below or above:
                    code = "MEASUREMENT_OUT_OF_SPEC"
                    req_codes.append(code)
                    req_failed = True
                    add_finding(
                        req_id=req.requirement_id,
                        code=code,
                        severity=Severity.CRITICAL,
                        v_status=VerificationStatus.FAILED,
                        summary=(
                            f"{meas.parameter}={meas.value} {meas.unit} outside "
                            f"[{limit.min_value}, {limit.max_value}] {limit.expected_unit}."
                        ),
                        gate=GateStatus.CRITICAL_BLOCK,
                        owner_role="INFRASTRUCTURE_ENGINEER",
                        action_desc=f"Remediate {meas.parameter} violation on {asset.asset_id} and re-test.",
                        due_days=2,
                        evd_refs=[evd.evidence_id],
                        evd_hashes=[evd.sha256],
                    )

        if req_failed:
            final_v = VerificationStatus.FAILED
        elif req_blocked:
            final_v = VerificationStatus.BLOCKED
        else:
            final_v = VerificationStatus.VERIFIED

        breakdown[final_v.value] += 1
        req_evals.append(
            RequirementEvaluation(
                requirement_id=req.requirement_id,
                title=req.title,
                verification_status=final_v,
                finding_codes=req_codes,
            )
        )

    return AssetReadinessReport(
        report_id=f"RPT-{project.project_id}-{asset.asset_id}",
        project_id=project.project_id,
        asset_id=asset.asset_id,
        asset_name=asset.name,
        domain=asset.domain,
        target_cx_level=asset.target_cx_level,
        overall_gate_status=overall_gate,
        verification_breakdown=breakdown,
        requirements=req_evals,
        findings=findings,
        actions=actions,
        advisory_only=True,
        human_approval_required=True,
    )


def evaluate_project_readiness(
    project: ProjectCreate,
    evaluation_time: Optional[datetime] = None,
) -> ProjectReadinessResponse:
    eval_time = (
        evaluation_time.astimezone(timezone.utc)
        if evaluation_time is not None
        else datetime.now(timezone.utc)
    )
    reports = [evaluate_asset(project, asset, eval_time) for asset in project.assets]
    overall = GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL
    blocked = 0
    for r in reports:
        overall = _worst_gate(overall, r.overall_gate_status)
        if r.overall_gate_status == GateStatus.CRITICAL_BLOCK:
            blocked += 1

    return ProjectReadinessResponse(
        project_id=project.project_id,
        evaluated_at=eval_time,
        overall_gate_status=overall,
        assets_evaluated=len(reports),
        assets_blocked=blocked,
        asset_reports=reports,
        advisory_only=True,
    )
