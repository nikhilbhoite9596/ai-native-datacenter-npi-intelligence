"""Phase 4 Deterministic L1-L5 Commissioning & Operational Handover Engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.domain.enums import ActionStatus, CommissioningLevel, GateStatus, Severity
from app.engines.readiness import evaluate_asset
from app.schemas.contracts import ProjectCreate

_LEVEL_ORDER = [
    CommissioningLevel.L1_FAT,
    CommissioningLevel.L2_RECEIPT,
    CommissioningLevel.L3_PRE_FUNC,
    CommissioningLevel.L4_FPT,
    CommissioningLevel.L5_IST,
]


class AssetCommissioningStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str
    asset_name: str
    target_cx_level: CommissioningLevel
    open_deficiencies: int
    open_critical_deficiencies: int
    gate_status: GateStatus
    handover_eligible: bool
    blocking_items: list[str]


class CommissioningOverview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    level_distribution: dict[str, int]
    total_open_deficiencies: int
    handover_ready: bool
    assets: list[AssetCommissioningStatus]
    advisory_only: bool = True


def evaluate_commissioning(
    project: ProjectCreate,
    evaluation_time: Optional[datetime] = None,
) -> CommissioningOverview:
    eval_time = (
        evaluation_time.astimezone(timezone.utc)
        if evaluation_time is not None
        else datetime.now(timezone.utc)
    )
    level_dist = {lvl.value: 0 for lvl in _LEVEL_ORDER}
    statuses: list[AssetCommissioningStatus] = []
    total_open_defs = 0

    for asset in project.assets:
        level_dist[asset.target_cx_level.value] += 1
        report = evaluate_asset(project, asset, eval_time)
        open_defs = [
            d
            for d in project.deficiencies
            if d.asset_id == asset.asset_id and d.status != ActionStatus.CLOSED
        ]
        crit_defs = [d for d in open_defs if d.severity == Severity.CRITICAL]
        total_open_defs += len(open_defs)

        blockers = [
            f"{f.finding_code}: {f.summary}"
            for f in report.findings
            if f.gate_status == GateStatus.CRITICAL_BLOCK
        ]
        handover_ok = (
            report.overall_gate_status == GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL
            and len(crit_defs) == 0
        )

        statuses.append(
            AssetCommissioningStatus(
                asset_id=asset.asset_id,
                asset_name=asset.name,
                target_cx_level=asset.target_cx_level,
                open_deficiencies=len(open_defs),
                open_critical_deficiencies=len(crit_defs),
                gate_status=report.overall_gate_status,
                handover_eligible=handover_ok,
                blocking_items=blockers,
            )
        )

    handover_ready = bool(statuses) and all(s.handover_eligible for s in statuses)
    return CommissioningOverview(
        project_id=project.project_id,
        evaluated_at=eval_time,
        level_distribution=level_dist,
        total_open_deficiencies=total_open_defs,
        handover_ready=handover_ready,
        assets=statuses,
        advisory_only=True,
    )
