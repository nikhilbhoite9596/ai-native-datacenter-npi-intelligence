"""v1.2 Unified Lifecycle Readiness Gates Engine (G0-G6).

Implements configurable, fail-closed project gates:
  G0: Requirements Defined
  G1: Design Ready
  G2: Supplier Ready
  G3: Installation Ready
  G4: Validation Ready
  G5: Commissioning Ready
  G6: Operational Handover
"""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict

from app.domain.enums import (
    ActionStatus,
    CommissioningLevel,
    GateStatus,
    Severity,
    SupplierStatus,
    VerificationStatus,
)
from app.engines.commissioning import evaluate_commissioning
from app.engines.mechanical import evaluate_mechanical_systems
from app.engines.npi import detect_config_conflicts
from app.engines.readiness import evaluate_project_readiness
from app.schemas.contracts import ProjectCreate


class LifecycleGateEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gate_id: str  # G0..G6
    gate_name: str
    owner_role: str
    approval_authority: str
    mandatory_requirements: list[str]
    required_evidence_ids: list[str]
    missing_evidence_ids: list[str]
    open_deficiencies: list[str]
    high_risk_ids: list[str]
    blocking_reasons: list[str]
    audit_event_count: int
    gate_status: GateStatus
    progressed: bool


class LifecycleGatesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    current_gate: str
    overall_gate_status: GateStatus
    gates: list[LifecycleGateEvaluation]
    advisory_only: bool = True


def evaluate_lifecycle_gates(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
    audit_event_count: int = 0,
) -> LifecycleGatesResponse:
    """Evaluate fail-closed lifecycle gates G0-G6 over deterministic domain engines."""
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    readiness = evaluate_project_readiness(project, eval_time)
    conflicts = detect_config_conflicts(project)
    cx = evaluate_commissioning(project, eval_time)
    mech = evaluate_mechanical_systems(project, eval_time) if project.mechanical_equipment else None

    evd_by_req: dict[str, list[str]] = {}
    for evd in project.evidence:
        evd_by_req.setdefault(evd.requirement_id, []).append(evd.evidence_id)

    open_crit_defs = [
        d.deficiency_id
        for d in project.deficiencies
        if d.status != ActionStatus.CLOSED and d.severity == Severity.CRITICAL
    ]
    open_high_risks = [
        r.risk_id
        for r in project.risks
        if r.status == "OPEN" and r.exposure_score >= 15
    ]

    mandatory_reqs = [r for r in project.requirements if r.mandatory and r.applicable]
    missing_req_evd = [r.requirement_id for r in mandatory_reqs if not evd_by_req.get(r.requirement_id)]
    present_evd_ids = [e.evidence_id for e in project.evidence]

    def _make_gate(
        gid: str,
        name: str,
        owner: str,
        authority: str,
        req_ids: list[str],
        req_evd: list[str],
        missing: list[str],
        defs: list[str],
        risks: list[str],
        blockers: list[str],
    ) -> LifecycleGateEvaluation:
        status = GateStatus.CRITICAL_BLOCK if blockers else GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL
        return LifecycleGateEvaluation(
            gate_id=gid,
            gate_name=name,
            owner_role=owner,
            approval_authority=authority,
            mandatory_requirements=req_ids,
            required_evidence_ids=req_evd,
            missing_evidence_ids=missing,
            open_deficiencies=defs,
            high_risk_ids=risks,
            blocking_reasons=blockers,
            audit_event_count=audit_event_count,
            gate_status=status,
            progressed=status == GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL,
        )

    g0_blockers: list[str] = []
    if not mandatory_reqs:
        g0_blockers.append("No mandatory requirements registered for project.")

    g1_blockers = [
        f"Config conflict on {c.asset_id}/{c.requirement_id}: {c.submitted_revisions}."
        for c in conflicts
    ]

    hold_suppliers = [
        s.supplier_id
        for s in project.suppliers
        if s.qualification_status in (SupplierStatus.QUALITY_HOLD, SupplierStatus.DISQUALIFIED)
    ]
    g2_blockers = [f"Supplier {sid} is on QUALITY_HOLD or DISQUALIFIED." for sid in hold_suppliers]
    for s in project.suppliers:
        if s.capa_overdue_count > 0:
            g2_blockers.append(f"Supplier {s.supplier_id} has {s.capa_overdue_count} overdue CAPA(s).")

    l3_reqs = [r for r in mandatory_reqs if r.cx_level == CommissioningLevel.L3_PRE_FUNC]
    l3_missing = [r.requirement_id for r in l3_reqs if not evd_by_req.get(r.requirement_id)]
    g3_blockers = [f"Missing L3 pre-functional evidence for {rid}." for rid in l3_missing]
    if mech and mech.overall_gate_status == GateStatus.CRITICAL_BLOCK:
        g3_blockers.append(
            f"{mech.equipment_blocked} mechanical equipment item(s) blocked on inspection/test/vibration."
        )

    failed_findings = [
        f"{r.asset_id}:{f.finding_code}"
        for r in readiness.asset_reports
        for f in r.findings
        if f.verification_status == VerificationStatus.FAILED
    ]
    g4_blockers = [f"Validation failure: {ff}." for ff in failed_findings]
    if missing_req_evd:
        g4_blockers.extend(f"Missing mandatory evidence: {rid}." for rid in missing_req_evd)

    g5_blockers = [f"Open critical deficiency: {did}." for did in open_crit_defs]
    incomplete_evd = [e.evidence_id for e in project.evidence if not e.is_complete]
    g5_blockers.extend(f"Incomplete commissioning evidence: {eid}." for eid in incomplete_evd)

    g6_blockers: list[str] = []
    if not cx.handover_ready:
        g6_blockers.append("Commissioning handover is blocked by open asset/deficiency items.")
    if readiness.assets_blocked > 0:
        g6_blockers.append(f"{readiness.assets_blocked} asset(s) remain in CRITICAL_BLOCK.")

    gates = [
        _make_gate(
            "G0", "Requirements Defined", "PROGRAM_MANAGER", "INFRASTRUCTURE_DIRECTOR",
            [r.requirement_id for r in mandatory_reqs], [], [], [], [], g0_blockers,
        ),
        _make_gate(
            "G1", "Design Ready", "ELECTRICAL_PE", "INFRASTRUCTURE_DIRECTOR",
            [r.requirement_id for r in mandatory_reqs], present_evd_ids, [], [], open_high_risks, g1_blockers,
        ),
        _make_gate(
            "G2", "Supplier Ready", "SUPPLIER_QUALITY_ENGINEER", "PROGRAM_MANAGER",
            [s.supplier_id for s in project.suppliers], present_evd_ids, [], [], open_high_risks, g2_blockers,
        ),
        _make_gate(
            "G3", "Installation Ready", "COMMISSIONING_LEAD", "COMMISSIONING_LEAD",
            [r.requirement_id for r in l3_reqs], present_evd_ids, l3_missing, [], open_high_risks, g3_blockers,
        ),
        _make_gate(
            "G4", "Validation Ready", "ELECTRICAL_PE", "COMMISSIONING_LEAD",
            [r.requirement_id for r in mandatory_reqs], present_evd_ids, missing_req_evd, [], open_high_risks, g4_blockers,
        ),
        _make_gate(
            "G5", "Commissioning Ready", "COMMISSIONING_LEAD", "INFRASTRUCTURE_DIRECTOR",
            [r.requirement_id for r in mandatory_reqs], present_evd_ids, missing_req_evd, open_crit_defs, open_high_risks, g5_blockers,
        ),
        _make_gate(
            "G6", "Operational Handover", "INFRASTRUCTURE_DIRECTOR", "INFRASTRUCTURE_DIRECTOR",
            [a.asset_id for a in project.assets], present_evd_ids, missing_req_evd, open_crit_defs, open_high_risks, g6_blockers,
        ),
    ]

    first_blocked = next((g.gate_id for g in gates if not g.progressed), "G6")
    overall = (
        GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL
        if all(g.progressed for g in gates)
        else GateStatus.CRITICAL_BLOCK
    )

    return LifecycleGatesResponse(
        project_id=project.project_id,
        evaluated_at=eval_time,
        current_gate=first_blocked,
        overall_gate_status=overall,
        gates=gates,
        advisory_only=True,
    )
