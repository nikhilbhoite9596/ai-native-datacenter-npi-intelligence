"""v1.5.0 Direct Requirements Traceability Engine.

Builds a complete end-to-end verification chain for every requirement (`REQ-*`):
  requirement_id -> asset_id -> linked_calculations -> commissioning_tests ->
  evidence_ids (SHA-256 verification state) -> findings_and_risks ->
  impacted_gates (G0-G6) -> approval_status -> trace_complete (bool)
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import CommissioningLevel, GateStatus, VerificationStatus
from app.engines.gates import evaluate_lifecycle_gates
from app.engines.readiness import evaluate_project_readiness
from app.schemas.contracts import ProjectCreate

_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")

_CALC_LINKS_BY_REQ: dict[str, list[str]] = {
    "UPS-R-001": ["UEA-UPS-001:HARMONICS_VOLTAGE_THD", "UEA-UPS-001:N_PLUS_1_CAPACITY_AND_PATH"],
    "UPS-R-002": ["UEA-UPS-001:EVIDENCE_AND_DEFICIENCY_COMPLETENESS"],
    "UPS-R-003": ["UEA-UPS-001:EVIDENCE_AND_DEFICIENCY_COMPLETENESS"],
    "SWG-R-001": ["UEA-SWG-001:N_PLUS_1_CAPACITY_AND_PATH", "UEA-SWG-001:SHORT_CIRCUIT_SUITABILITY_AND_STUDIES"],
    "CDU-R-001": ["UEA-CDU-001:ASHRAE_SUPPLY_ENVELOPE", "UEA-CDU-001:FLOW_ENERGY_BALANCE", "UEA-PUMP-MECH-PMP-001:PUMP_SYSTEM_CURVE_INTERSECTION"],
    "RCK-R-001": ["NPI:CONFIG_BASELINE_CONFLICT_CHECK", "SUPPLIER:QUALITY_HOLD_CHECK"],
}


class EvidenceTraceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    spec_revision: str
    sha256: str
    sha256_valid: bool
    is_complete: bool


class RequirementTraceChain(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    title: str
    asset_id: str
    required_spec_revision: str
    linked_calculations: list[str]
    commissioning_tests: list[str]
    evidence_ids: list[EvidenceTraceRef]
    findings_and_risks: list[str]
    impacted_gates: list[str]
    approval_status: str
    trace_complete: bool


class RequirementsTraceabilityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    requirement_count: int
    complete_trace_count: int
    incomplete_trace_count: int
    chains: list[RequirementTraceChain] = Field(default_factory=list)
    advisory_only: bool = True


def evaluate_requirements_traceability(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
) -> RequirementsTraceabilityResponse:
    """Compute end-to-end requirements traceability across assets, calcs, tests, evidence, and gates."""
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    readiness = evaluate_project_readiness(project, eval_time)
    gates = evaluate_lifecycle_gates(project, eval_time)

    findings_by_req: dict[str, list[str]] = {}
    req_status: dict[str, VerificationStatus] = {}
    for rep in readiness.asset_reports:
        for reval in rep.requirements:
            req_status[reval.requirement_id] = reval.verification_status
        for f in rep.findings:
            findings_by_req.setdefault(f.requirement_id, []).append(
                f"{f.finding_id} ({f.finding_code}: {f.severity.value})"
            )

    risks_by_asset: dict[str, list[str]] = {}
    for r in project.risks:
        risks_by_asset.setdefault(r.asset_id, []).append(f"{r.risk_id} (Exposure {r.exposure_score})")

    evd_by_req: dict[str, list[EvidenceTraceRef]] = {}
    for e in project.evidence:
        evd_by_req.setdefault(e.requirement_id, []).append(
            EvidenceTraceRef(
                evidence_id=e.evidence_id,
                spec_revision=e.spec_revision,
                sha256=e.sha256,
                sha256_valid=bool(_SHA256_RE.match(e.sha256)),
                is_complete=e.is_complete,
            )
        )

    chains: list[RequirementTraceChain] = []
    for req in project.requirements:
        evd_refs = evd_by_req.get(req.requirement_id, [])
        linked_calcs = list(_CALC_LINKS_BY_REQ.get(req.requirement_id, [f"READINESS:{req.asset_id}"]))
        cx_tests = [f"{req.cx_level.value}:{req.asset_id}"]
        if req.cx_level == CommissioningLevel.L4_FPT:
            cx_tests.append(f"L5_IST:{req.asset_id}")

        combined_findings = list(findings_by_req.get(req.requirement_id, []))
        combined_findings.extend(risks_by_asset.get(req.asset_id, []))

        impacted_gates: list[str] = []
        for g in gates.gates:
            if (
                req.requirement_id in g.mandatory_requirements
                or req.requirement_id in g.missing_evidence_ids
                or any(req.requirement_id in b or req.asset_id in b for b in g.blocking_reasons)
            ):
                impacted_gates.append(g.gate_id)

        st = req_status.get(req.requirement_id, VerificationStatus.BLOCKED)
        has_valid_complete_evd = bool(evd_refs) and all(
            ref.sha256_valid and ref.is_complete and ref.spec_revision == req.required_spec_revision
            for ref in evd_refs
        )
        trace_ok = (
            st == VerificationStatus.VERIFIED
            and has_valid_complete_evd
            and len(linked_calcs) > 0
            and len(cx_tests) > 0
        )
        approval = (
            GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL.value
            if trace_ok
            else GateStatus.CRITICAL_BLOCK.value
        )

        chains.append(
            RequirementTraceChain(
                requirement_id=req.requirement_id,
                title=req.title,
                asset_id=req.asset_id,
                required_spec_revision=req.required_spec_revision,
                linked_calculations=linked_calcs,
                commissioning_tests=cx_tests,
                evidence_ids=evd_refs,
                findings_and_risks=combined_findings,
                impacted_gates=sorted(set(impacted_gates)),
                approval_status=approval,
                trace_complete=trace_ok,
            )
        )

    complete_cnt = sum(1 for c in chains if c.trace_complete)
    return RequirementsTraceabilityResponse(
        project_id=project.project_id,
        evaluated_at=eval_time,
        requirement_count=len(chains),
        complete_trace_count=complete_cnt,
        incomplete_trace_count=len(chains) - complete_cnt,
        chains=chains,
        advisory_only=True,
    )
