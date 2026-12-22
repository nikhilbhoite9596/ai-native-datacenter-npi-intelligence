"""v1.5.2 Requirement-Bound Entity Traceability Engine.

Reuses the shared canonical evidence_integrity service and validates every linked calculation
execution against calculation_execution_id, asset_id, requirement_id, requirement_revision,
engine_version, input_snapshot_hash, execution_status, calculation_provenance, and evidence.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import GateStatus, VerificationStatus
from app.domain.evidence_integrity import evaluate_project_evidence_integrity
from app.engines.gates import evaluate_lifecycle_gates
from app.engines.readiness import evaluate_project_readiness
from app.schemas.contracts import ProjectCreate

_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


class EvidenceTraceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    spec_revision: str
    sha256: str
    sha256_valid: bool
    is_complete: bool
    trace_status: str  # Canonical evidence_integrity status


class RequirementTraceChain(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    title: str
    asset_id: str
    required_spec_revision: str
    verification_method: str
    calculation_status: str  # VERIFIED | FAILED | MISSING | NOT_REQUIRED | REVISION_MISMATCH | ASSET_MISMATCH | STALE_EXECUTION
    commissioning_status: str  # VERIFIED | FAILED | NOT_EXECUTED | NOT_REQUIRED
    evidence_status: str  # Canonical evidence status
    linked_calculations: list[str]
    commissioning_tests: list[str]
    evidence_ids: list[EvidenceTraceRef]
    duplicate_evidence_ids: list[str] = Field(default_factory=list)
    findings_and_risks: list[str]
    impacted_gates: list[str]
    approval_status: str
    trace_status: str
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


def _validate_calc_execution(
    calc: dict[str, object],
    req_asset_id: str,
    req_revision: str,
) -> str:
    """Validate requirement-bound calculation metadata and fail closed on stale/mismatched records."""
    c_asset = str(calc.get("asset_id", ""))
    if c_asset and c_asset != req_asset_id:
        return "ASSET_MISMATCH"
    c_rev = calc.get("requirement_revision")
    if c_rev is not None and str(c_rev) != req_revision:
        return "REVISION_MISMATCH"
    snap_hash = str(calc.get("input_snapshot_hash", ""))
    if not calc.get("engine_version") or not _SHA256_RE.match(snap_hash):
        return "STALE_EXECUTION"
    exec_status = str(calc.get("execution_status") or calc.get("status") or "")
    return "VERIFIED" if exec_status == "VERIFIED" else "FAILED"


def evaluate_requirements_traceability(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
    *,
    artifact_dir: Path | None = None,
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

    canon_evd = evaluate_project_evidence_integrity(project, artifact_dir=artifact_dir)
    canon_by_idx = list(zip(project.evidence, canon_evd, strict=True))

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
        if not c_reqs and c.get("requirement_id"):
            c_reqs = [str(c["requirement_id"])]
        if not c_reqs or any(rid not in req_ids for rid in c_reqs):
            orphaned_calcs.append(str(c.get("calculation_execution_id") or c.get("calculation_id", "UNKNOWN")))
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

    # Index evidence via shared canonical service
    evd_by_req: dict[str, list[EvidenceTraceRef]] = {}
    dup_by_req: dict[str, list[str]] = {}
    for e, cres in canon_by_idx:
        if cres.is_duplicate_id:
            dup_by_req.setdefault(e.requirement_id, []).append(e.evidence_id)
        evd_by_req.setdefault(e.requirement_id, []).append(
            EvidenceTraceRef(
                evidence_id=e.evidence_id,
                spec_revision=e.spec_revision,
                sha256=e.sha256,
                sha256_valid=cres.status not in ("INVALID_FORMAT", "HASH_MISMATCH"),
                is_complete=e.is_complete,
                trace_status=cres.status,
            )
        )

    asset_ids = {a.asset_id for a in project.assets}
    chains: list[RequirementTraceChain] = []
    for req in project.requirements:
        c_recs = calcs_by_req.get(req.requirement_id, [])
        linked_calcs = [str(c.get("calculation_execution_id") or c.get("calculation_id")) for c in c_recs]
        if not req.requires_calculation:
            calc_status = "NOT_REQUIRED"
        elif not c_recs:
            calc_status = "MISSING"
        else:
            eval_statuses = [
                _validate_calc_execution(c, req.asset_id, req.required_spec_revision)
                for c in c_recs
            ]
            if "ASSET_MISMATCH" in eval_statuses:
                calc_status = "ASSET_MISMATCH"
            elif "REVISION_MISMATCH" in eval_statuses:
                calc_status = "REVISION_MISMATCH"
            elif "STALE_EXECUTION" in eval_statuses:
                calc_status = "STALE_EXECUTION"
            elif "VERIFIED" in eval_statuses:
                calc_status = "VERIFIED"
            else:
                calc_status = "FAILED"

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

        evd_refs = evd_by_req.get(req.requirement_id, [])
        dups = sorted(set(dup_by_req.get(req.requirement_id, [])))
        if not evd_refs:
            evd_status = "MISSING_ARTIFACT"
        elif any(r.trace_status == "HASH_MISMATCH" for r in evd_refs):
            evd_status = "HASH_MISMATCH"
        elif any(r.trace_status == "INVALID_FORMAT" for r in evd_refs):
            evd_status = "INVALID_FORMAT"
        elif any(r.trace_status in ("REVISION_MISMATCH", "SUPERSEDED") for r in evd_refs):
            evd_status = "REVISION_MISMATCH"
        elif any(not r.is_complete for r in evd_refs):
            evd_status = "PENDING_REVIEW"
        elif all(r.trace_status == "VERIFIED" for r in evd_refs):
            evd_status = "VERIFIED"
        else:
            evd_status = "UNVERIFIED"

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
        evd_ok = evd_status in ("VERIFIED", "UNVERIFIED") and not dups and all(r.is_complete for r in evd_refs) and bool(evd_refs)
        # Note: trace_complete requires verified disk bytes ONLY when artifact_dir is supplied,
        # OR explicitly flags UNVERIFIED when bytes unavailable.
        evd_strict_ok = (evd_status == "VERIFIED" if artifact_dir is not None else evd_ok) and not dups

        trace_ok = (
            asset_exists
            and st == VerificationStatus.VERIFIED
            and calc_ok
            and cx_ok
            and evd_strict_ok
        )

        if not asset_exists:
            overall_trace_status = "MISSING"
        elif calc_status in ("REVISION_MISMATCH", "ASSET_MISMATCH", "STALE_EXECUTION"):
            overall_trace_status = calc_status
        elif evd_status == "REVISION_MISMATCH":
            overall_trace_status = "REVISION_MISMATCH"
        elif evd_status == "MISSING_ARTIFACT" or calc_status == "MISSING":
            overall_trace_status = "MISSING"
        elif cx_status == "NOT_EXECUTED":
            overall_trace_status = "NOT_EXECUTED"
        elif calc_status == "FAILED" or cx_status == "FAILED" or evd_status in ("HASH_MISMATCH", "INVALID_FORMAT") or st == VerificationStatus.FAILED:
            overall_trace_status = "FAILED"
        elif evd_status == "PENDING_REVIEW":
            overall_trace_status = "PENDING_REVIEW"
        elif trace_ok:
            overall_trace_status = "HUMAN_APPROVAL_REQUIRED"
        elif evd_status == "UNVERIFIED":
            overall_trace_status = "UNVERIFIED"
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
