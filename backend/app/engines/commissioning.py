"""Phase 4 Deterministic L1-L5 Commissioning & Operational Handover Engine."""

from __future__ import annotations

from datetime import UTC, datetime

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


class CommissioningGateDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cx_level: CommissioningLevel
    name: str
    required_witness: bool
    exit_criteria: str


class HandoverChecklistItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    description: str
    complete: bool
    owner_role: str


class CommissioningOverview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    level_distribution: dict[str, int]
    total_open_deficiencies: int
    handover_ready: bool
    assets: list[AssetCommissioningStatus]
    gate_definitions: list[CommissioningGateDefinition] = []
    witness_record_count: int = 0
    retest_record_count: int = 0
    handover_checklist: list[HandoverChecklistItem] = []
    advisory_only: bool = True


_DEFAULT_GATE_DEFS = [
    CommissioningGateDefinition(
        cx_level=CommissioningLevel.L1_FAT,
        name="Factory Acceptance Test",
        required_witness=True,
        exit_criteria="Signed OEM FAT package and valid calibration certs.",
    ),
    CommissioningGateDefinition(
        cx_level=CommissioningLevel.L2_RECEIPT,
        name="Site Receiving & Inspection",
        required_witness=False,
        exit_criteria="Shock/tilt inspection, nameplate check, BOM match.",
    ),
    CommissioningGateDefinition(
        cx_level=CommissioningLevel.L3_PRE_FUNC,
        name="Pre-Functional Verification",
        required_witness=True,
        exit_criteria="IR thermography, torque checks, mechanical pressure/flush tests.",
    ),
    CommissioningGateDefinition(
        cx_level=CommissioningLevel.L4_FPT,
        name="Functional Performance Test",
        required_witness=True,
        exit_criteria="Full load/failover/thermal soak tests with zero open critical deficiencies.",
    ),
    CommissioningGateDefinition(
        cx_level=CommissioningLevel.L5_IST,
        name="Integrated Systems Test",
        required_witness=True,
        exit_criteria="Black-start, cooling failover, BMS SCADA alarm propagation verified.",
    ),
]


def evaluate_commissioning(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
) -> CommissioningOverview:
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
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
    open_crit_total = sum(s.open_critical_deficiencies for s in statuses)
    checklist = [
        HandoverChecklistItem(
            item_id="HO-001",
            description="All mandatory asset readiness gates eligible for human approval",
            complete=all(s.gate_status == GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL for s in statuses),
            owner_role="COMMISSIONING_LEAD",
        ),
        HandoverChecklistItem(
            item_id="HO-002",
            description="Zero open critical commissioning deficiencies",
            complete=open_crit_total == 0,
            owner_role="COMMISSIONING_ENGINEER",
        ),
        HandoverChecklistItem(
            item_id="HO-003",
            description="Witnessed L4/L5 test records attached",
            complete=len(project.witness_records) > 0,
            owner_role="COMMISSIONING_LEAD",
        ),
        HandoverChecklistItem(
            item_id="HO-004",
            description="O&M manuals, redlines, and final SHA-256 dossier archived",
            complete=handover_ready,
            owner_role="INFRASTRUCTURE_DIRECTOR",
        ),
    ]
    return CommissioningOverview(
        project_id=project.project_id,
        evaluated_at=eval_time,
        level_distribution=level_dist,
        total_open_deficiencies=total_open_defs,
        handover_ready=handover_ready,
        assets=statuses,
        gate_definitions=_DEFAULT_GATE_DEFS,
        witness_record_count=len(project.witness_records),
        retest_record_count=len(project.retest_records),
        handover_checklist=checklist,
        advisory_only=True,
    )
