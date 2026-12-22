"""Phase 1 Deterministic NPI Readiness, Config Baseline Diff & Open-Item Engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import ActionStatus, GateStatus, Severity, SupplierStatus, VerificationStatus
from app.engines.readiness import evaluate_asset
from app.schemas.contracts import ProjectCreate

_SEVERITY_RANK: dict[Severity, int] = {
    Severity.CRITICAL: 0,
    Severity.MAJOR: 1,
    Severity.WARNING: 2,
    Severity.INFO: 3,
}

_SUPPLIER_SCORE: dict[SupplierStatus, float] = {
    SupplierStatus.QUALIFIED: 100.0,
    SupplierStatus.CONDITIONAL: 50.0,
    SupplierStatus.QUALITY_HOLD: 0.0,
    SupplierStatus.DISQUALIFIED: 0.0,
}


class ConfigBaselineConflict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str
    requirement_id: str
    required_revision: str
    submitted_revisions: list[str]
    conflicting_evidence_ids: list[str]
    conflict_type: str
    change_impact_severity: Severity
    recommended_ecn_action: str


class OpenItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    source_type: str
    asset_id: str
    severity: Severity
    owner_role: str
    description: str
    due_days: Optional[int] = None
    status: ActionStatus = ActionStatus.OPEN


class AssetNPIScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str
    asset_name: str
    npi_readiness_score: float = Field(..., ge=0.0, le=100.0)
    requirement_score: float
    config_baseline_score: float
    supplier_readiness_score: float
    risk_deficiency_score: float
    gate_status: GateStatus
    blocking_reasons: list[str] = Field(default_factory=list)


class NPIReadinessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    overall_npi_score: float = Field(..., ge=0.0, le=100.0)
    overall_gate_status: GateStatus
    asset_scores: list[AssetNPIScore]
    config_conflict_count: int
    open_critical_items: int
    advisory_only: bool = True


def detect_config_conflicts(project: ProjectCreate) -> list[ConfigBaselineConflict]:
    """Deterministically detect BOM/configuration revision conflicts and spec mismatches."""
    conflicts: list[ConfigBaselineConflict] = []
    evd_by_req: dict[tuple[str, str], list] = {}
    for evd in project.evidence:
        evd_by_req.setdefault((evd.asset_id, evd.requirement_id), []).append(evd)

    for req in project.requirements:
        artifacts = evd_by_req.get((req.asset_id, req.requirement_id), [])
        if not artifacts:
            continue

        submitted_revs = sorted({a.spec_revision for a in artifacts})
        if len(submitted_revs) > 1:
            conflicts.append(
                ConfigBaselineConflict(
                    asset_id=req.asset_id,
                    requirement_id=req.requirement_id,
                    required_revision=req.required_spec_revision,
                    submitted_revisions=submitted_revs,
                    conflicting_evidence_ids=[a.evidence_id for a in artifacts],
                    conflict_type="MULTIPLE_CONFLICTING_REVISIONS",
                    change_impact_severity=Severity.CRITICAL,
                    recommended_ecn_action=(
                        f"Freeze baseline at {req.required_spec_revision}, supersede non-matching "
                        f"artifacts among {submitted_revs}, and verify hardware build state."
                    ),
                )
            )
        elif submitted_revs[0] != req.required_spec_revision:
            conflicts.append(
                ConfigBaselineConflict(
                    asset_id=req.asset_id,
                    requirement_id=req.requirement_id,
                    required_revision=req.required_spec_revision,
                    submitted_revisions=submitted_revs,
                    conflicting_evidence_ids=[a.evidence_id for a in artifacts],
                    conflict_type="SPEC_REVISION_DRIFT",
                    change_impact_severity=Severity.MAJOR,
                    recommended_ecn_action=(
                        f"Re-qualify {req.asset_id} against {req.required_spec_revision} or "
                        "issue formal ECN approval."
                    ),
                )
            )
    return conflicts


def collect_open_items(
    project: ProjectCreate,
    evaluation_time: Optional[datetime] = None,
) -> list[OpenItem]:
    """Aggregate and prioritize open actions from findings and commissioning deficiencies."""
    eval_time = (
        evaluation_time.astimezone(timezone.utc)
        if evaluation_time is not None
        else datetime.now(timezone.utc)
    )
    items: list[OpenItem] = []

    for asset in project.assets:
        report = evaluate_asset(project, asset, eval_time)
        finding_sev = {f.finding_id: f.severity for f in report.findings}
        for act in report.actions:
            if act.status != ActionStatus.CLOSED:
                items.append(
                    OpenItem(
                        item_id=act.action_id,
                        source_type="READINESS_ACTION",
                        asset_id=act.asset_id,
                        severity=finding_sev.get(act.finding_id, Severity.MAJOR),
                        owner_role=act.owner_role,
                        description=act.description,
                        due_days=act.due_days,
                        status=act.status,
                    )
                )

    for d in project.deficiencies:
        if d.status != ActionStatus.CLOSED:
            items.append(
                OpenItem(
                    item_id=d.deficiency_id,
                    source_type="COMMISSIONING_DEFICIENCY",
                    asset_id=d.asset_id,
                    severity=d.severity,
                    owner_role="COMMISSIONING_ENGINEER",
                    description=d.description,
                    due_days=2 if d.severity == Severity.CRITICAL else 5,
                    status=d.status,
                )
            )

    return sorted(items, key=lambda i: (_SEVERITY_RANK[i.severity], i.due_days or 99, i.item_id))


def evaluate_npi_readiness(
    project: ProjectCreate,
    evaluation_time: Optional[datetime] = None,
) -> NPIReadinessResponse:
    """Compute weighted deterministic NPI readiness scores while honoring fail-closed gates."""
    eval_time = (
        evaluation_time.astimezone(timezone.utc)
        if evaluation_time is not None
        else datetime.now(timezone.utc)
    )
    suppliers = {s.supplier_id: s for s in project.suppliers}
    conflicts = detect_config_conflicts(project)
    conflicts_by_asset: dict[str, list[ConfigBaselineConflict]] = {}
    for c in conflicts:
        conflicts_by_asset.setdefault(c.asset_id, []).append(c)

    open_items = collect_open_items(project, eval_time)

    asset_scores: list[AssetNPIScore] = []
    overall_gate = GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL

    for asset in project.assets:
        report = evaluate_asset(project, asset, eval_time)
        applicable_reqs = [
            r for r in report.requirements if r.verification_status != VerificationStatus.NOT_APPLICABLE
        ]
        if not applicable_reqs:
            req_score = 0.0
        else:
            verified = sum(
                1 for r in applicable_reqs if r.verification_status == VerificationStatus.VERIFIED
            )
            req_score = round(100.0 * verified / len(applicable_reqs), 1)

        asset_conflicts = conflicts_by_asset.get(asset.asset_id, [])
        config_score = 0.0 if asset_conflicts else 100.0

        sup = suppliers.get(asset.supplier_id)
        sup_score = _SUPPLIER_SCORE.get(sup.qualification_status, 0.0) if sup else 0.0

        open_defs = [
            d
            for d in project.deficiencies
            if d.asset_id == asset.asset_id and d.status != ActionStatus.CLOSED
        ]
        high_risks = [
            r
            for r in project.risks
            if r.asset_id == asset.asset_id and r.status == "OPEN" and r.exposure_score >= 15
        ]
        penalty = min(100.0, len(open_defs) * 40.0 + len(high_risks) * 25.0)
        risk_def_score = round(100.0 - penalty, 1)

        weighted = round(
            0.45 * req_score + 0.25 * config_score + 0.15 * sup_score + 0.15 * risk_def_score,
            1,
        )

        blocking_reasons = [
            f"{f.finding_code} ({f.requirement_id})"
            for f in report.findings
            if f.gate_status == GateStatus.CRITICAL_BLOCK
        ]

        if report.overall_gate_status == GateStatus.CRITICAL_BLOCK:
            overall_gate = GateStatus.CRITICAL_BLOCK
        elif (
            report.overall_gate_status == GateStatus.REVIEW_REQUIRED
            and overall_gate != GateStatus.CRITICAL_BLOCK
        ):
            overall_gate = GateStatus.REVIEW_REQUIRED

        asset_scores.append(
            AssetNPIScore(
                asset_id=asset.asset_id,
                asset_name=asset.name,
                npi_readiness_score=weighted,
                requirement_score=req_score,
                config_baseline_score=config_score,
                supplier_readiness_score=sup_score,
                risk_deficiency_score=risk_def_score,
                gate_status=report.overall_gate_status,
                blocking_reasons=blocking_reasons,
            )
        )

    overall_score = (
        round(sum(a.npi_readiness_score for a in asset_scores) / len(asset_scores), 1)
        if asset_scores
        else 0.0
    )
    open_critical = sum(1 for item in open_items if item.severity == Severity.CRITICAL)

    return NPIReadinessResponse(
        project_id=project.project_id,
        evaluated_at=eval_time,
        overall_npi_score=overall_score,
        overall_gate_status=overall_gate,
        asset_scores=asset_scores,
        config_conflict_count=len(conflicts),
        open_critical_items=open_critical,
        advisory_only=True,
    )
