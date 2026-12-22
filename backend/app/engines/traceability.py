"""v1.5.1 Entity-Based Requirements Traceability Engine.

Zero hardcoded `_CALC_LINKS_BY_REQ` or fabricated commissioning test strings.
Links ONLY to real registered records stored in the project:
  Requirement -> Asset -> Calculation Execution -> Commissioning Execution ->
  Evidence Artifact -> Findings -> Risks -> Lifecycle Gates -> Human Approval
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import GateStatus, VerificationStatus
from app.engines.gates import evaluate_lifecycle_gates
from app.engines.readiness import evaluate_project_readiness
from app.schemas.contracts import ProjectCreate

_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")

# Explicit statuses:
# LINKED | VERIFIED | MISSING | NOT_EXECUTED | FAILED | REVISION_MISMATCH | PENDING_REVIEW | HUMAN_APPROVAL_REQUIRED


class EvidenceTraceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    spec_revision: str
    sha256: str
    sha256_valid: bool
    is_complete: bool
    trace_status: str  # VERIFIED | REVISION_MISMATCH | MISSING | FAILED


class RequirementTraceChain(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    title: str
    asset_id: str
    required_spec_revision: str
    verification_method: str
    calculation_status: str  # VERIFIED | FAILED | MISSING | NOT_REQUIRED
    commissioning_status: str  # VERIFIED | FAILED | NOT_EXECUTED | NOT_REQUIRED
    evidence_status: str  # VERIFIED | MISSING | REVISION_MISMATCH | FAILED | PENDING_REVIEW
    linked_calculations: list[str]
    commissioning_tests: list[str]
    evidence_ids: list[EvidenceTraceRef]
    duplicate_evidence_ids: list[str] = Field(default_factory=list)
    findings_and_risks: list[str]
    impacted_gates: list[str]
    approval_status: str  # HUMAN_APPROVAL_REQUIRED | MISSING | BLOCKED
    trace_status: str  # VERIFIED | MISSING | NOT_EXECUTED | FAILED | REVISION_MISMATCH | PENDING_REVIEW | HUMAN_APPROVAL_REQUIRED
    trace_complete: bool


class RequirementsTraceabilityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    requirement_count: int
    complete_trace_count: int
    incomplete_trace_count: int
    orphaned_calculations: list[str] = Field(default_factory=list)
    orphaned_commissioning_tests: list[str] = Field(default_factory=list)
    chains: list[RequirementTraceChain] = Field(default_factory=list)
    advisory_only: bool = True


def evaluate_requirements_traceability(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
) -> RequirementsTraceabilityResponse:
    """Compute entity-based traceability strictly from registered project records."""
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    readiness = evaluate_project_readiness(project, eval_time)
    gates = evaluate_lifecycle_gates(project, eval_time)
    req_ids = {r.requirement_id for r in project.requirements}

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

    # Index actual registered calculation executions
    calcs_by_req: dict[str, list[dict[str, object]]] = {}
    orphaned_calcs: list[str] = []
    for c in project.calculation_executions:
        c_reqs = [str(rid) for rid in c.get("requirement_ids", [])]
        if not c_reqs or any(rid not in req_ids for rid in c_reqs):
            orphaned_calcs.append(str(c.get("calculation_id", "UNKNOWN")))
        for rid in c_reqs:
            if rid in req_ids:
                calcs_by_req.setdefault(rid, []).append(c)

    # Index actual registered commissioning executions
    cx_by_req: dict[str, list[dict[str, object]]] = {}
    orphaned_cx: list[str] = []
    for cx in project.commissioning_executions:
        rid = str(cx.get("requirement_id", ""))
        if rid not in req_ids:
            orphaned_cx.append(str(cx.get("execution_id", "UNKNOWN")))
        else:
            cx_by_req.setdefault(rid, []).append(cx)

    # Index evidence + detect duplicates
    evd_by_req: dict[str, list[EvidenceTraceRef]] = {}
    dup_by_req: dict[str, list[str]] = {}
    seen_by_req: dict[str, set[str]] = {}
    for e in project.evidence:
        seen = seen_by_req.setdefault(e.requirement_id, set())
        if e.evidence_id in seen:
            dup_by_req.setdefault(e.requirement_id, []).append(e.evidence_id)
        seen.add(e.evidence_id)
        sha_ok = bool(_SHA256_RE.match(e.sha256))
        evd_by_req.setdefault(e.requirement_id, []).append(
            EvidenceTraceRef(
                evidence_id=e.evidence_id,
                spec_revision=e.spec_revision,
                sha256=e.sha256,
                sha256_valid=sha_ok,
                is_complete=e.is_complete,
                trace_status="VERIFIED" if (sha_ok and e.is_complete) else ("FAILED" if not sha_ok else "PENDING_REVIEW"),
            )
        )

    asset_ids = {a.asset_id for a in project.assets}
    chains: list[RequirementTraceChain] = []
    for req in project.requirements:
        # Calculation execution status
        c_recs = calcs_by_req.get(req.requirement_id, [])
        linked_calcs = [str(c.get("calculation_id")) for c in c_recs]
        if not req.requires_calculation:
            calc_status = "NOT_REQUIRED"
        elif not c_recs:
            calc_status = "MISSING"
        elif any(str(c.get("status")) == "VERIFIED" for c in c_recs):
            calc_status = "VERIFIED"
        else:
            calc_status = "FAILED"

        # Commissioning execution status
        x_recs = cx_by_req.get(req.requirement_id, [])
        cx_tests = [str(x.get("execution_id")) for x in x_recs]
        if not req.requires_commissioning_test:
            cx_status = "NOT_REQUIRED"
        elif not x_recs:
            cx_status = "NOT_EXECUTED"
        elif any(str(x.get("status")) == "VERIFIED" for x in x_recs):
            cx_status = "VERIFIED"
        else:
            cx_status = "FAILED"

        # Evidence status & revision check
        raw_evd_refs = evd_by_req.get(req.requirement_id, [])
        evd_refs: list[EvidenceTraceRef] = []
        for ref in raw_evd_refs:
            r_status = ref.trace_status
            if ref.spec_revision != req.required_spec_revision:
                r_status = "REVISION_MISMATCH"
            evd_refs.append(ref.model_copy(update={"trace_status": r_status}))

        dups = sorted(set(dup_by_req.get(req.requirement_id, [])))
        if not evd_refs:
            evd_status = "MISSING"
        elif any(r.spec_revision != req.required_spec_revision for r in evd_refs):
            evd_status = "REVISION_MISMATCH"
        elif any(not r.sha256_valid for r in evd_refs):
            evd_status = "FAILED"
        elif any(not r.is_complete for r in evd_refs):
            evd_status = "PENDING_REVIEW"
        else:
            evd_status = "VERIFIED"

        combined_findings = list(findings_by_req.get(req.requirement_id, []))
        combined_findings.extend(risks_by_asset.get(req.asset_id, []))

        impacted_gates = sorted(
            {
                g.gate_id
                for g in gates.gates
                if (
                    req.requirement_id in g.mandatory_requirements
                    or req.requirement_id in g.missing_evidence_ids
                    or any(req.requirement_id in b or req.asset_id in b for b in g.blocking_reasons)
                )
            }
        )

        st = req_status.get(req.requirement_id, VerificationStatus.BLOCKED)
        asset_exists = req.asset_id in asset_ids
        calc_ok = calc_status in ("VERIFIED", "NOT_REQUIRED")
        cx_ok = cx_status in ("VERIFIED", "NOT_REQUIRED")
        evd_ok = evd_status == "VERIFIED" and not dups

        trace_ok = (
            asset_exists
            and st == VerificationStatus.VERIFIED
            and calc_ok
            and cx_ok
            and evd_ok
        )

        if not asset_exists:
            overall_trace_status = "MISSING"
        elif evd_status == "REVISION_MISMATCH":
            overall_trace_status = "REVISION_MISMATCH"
        elif evd_status == "MISSING" or calc_status == "MISSING":
            overall_trace_status = "MISSING"
        elif cx_status == "NOT_EXECUTED":
            overall_trace_status = "NOT_EXECUTED"
        elif calc_status == "FAILED" or cx_status == "FAILED" or evd_status == "FAILED" or st == VerificationStatus.FAILED:
            overall_trace_status = "FAILED"
        elif evd_status == "PENDING_REVIEW":
            overall_trace_status = "PENDING_REVIEW"
        elif trace_ok:
            overall_trace_status = "HUMAN_APPROVAL_REQUIRED"
        else:
            overall_trace_status = "PENDING_REVIEW"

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
                verification_method=req.verification_method,
                calculation_status=calc_status,
                commissioning_status=cx_status,
                evidence_status=evd_status,
                linked_calculations=linked_calcs,
                commissioning_tests=cx_tests,
                evidence_ids=evd_refs,
                duplicate_evidence_ids=dups,
                findings_and_risks=combined_findings,
                impacted_gates=impacted_gates,
                approval_status=approval,
                trace_status=overall_trace_status,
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
        orphaned_calculations=orphaned_calcs,
        orphaned_commissioning_tests=orphaned_cx,
        chains=chains,
        advisory_only=True,
    )
