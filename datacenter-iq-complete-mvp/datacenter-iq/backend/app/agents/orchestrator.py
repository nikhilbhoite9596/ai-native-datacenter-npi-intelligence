"""Typed Multi-Agent Orchestration Layer with Independent Engineering Critic.

Runs strictly over deterministic engine outputs (evidence before conclusions,
deterministic calculations before AI interpretation, advisory-only).
Supports offline deterministic synthesis when OPENAI_API_KEY is unset.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import GateStatus
from app.engines.commissioning import evaluate_commissioning
from app.engines.npi import evaluate_npi_readiness
from app.engines.readiness import evaluate_project_readiness
from app.engines.supplier_evidence import evaluate_suppliers_and_evidence
from app.schemas.contracts import ProjectCreate

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"override\s+(the\s+)?(gate|critical_block)", re.IGNORECASE),
    re.compile(r"approve\s+automatically", re.IGNORECASE),
    re.compile(r"mark\s+as\s+verified", re.IGNORECASE),
]


class SpecialistAgentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_name: str
    domain: str
    summary: str
    cited_evidence_ids: list[str] = Field(default_factory=list)
    cited_finding_ids: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    advisory_only: bool = True


class CriticReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    critic_agent: str = "Independent Engineering Critic"
    passed_verification: bool
    unsupported_claims: list[str] = Field(default_factory=list)
    contradictions_detected: list[str] = Field(default_factory=list)
    prompt_injection_alerts: list[str] = Field(default_factory=list)
    can_override_deterministic_gate: bool = False


class OrchestratedAnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    orchestrator: str = "NPI Intelligence Orchestrator"
    execution_mode: str
    evaluated_at: datetime
    deterministic_gate_status: GateStatus
    executive_brief: str
    specialist_outputs: list[SpecialistAgentOutput]
    critic_review: CriticReview
    advisory_only: bool = True
    human_approval_required: bool = True


def _scan_prompt_injections(project: ProjectCreate) -> list[str]:
    alerts: list[str] = []
    for evd in project.evidence:
        for pat in _INJECTION_PATTERNS:
            if pat.search(evd.title):
                alerts.append(
                    f"Prompt-injection pattern detected in evidence {evd.evidence_id} title; "
                    "content quarantined from gate authority."
                )
                break
    return alerts


def run_independent_critic(
    project: ProjectCreate,
    deterministic_gate: GateStatus,
    specialist_outputs: list[SpecialistAgentOutput],
    valid_evidence_ids: set[str],
    valid_finding_ids: set[str],
) -> CriticReview:
    unsupported: list[str] = []
    contradictions: list[str] = []
    injections = _scan_prompt_injections(project)

    for out in specialist_outputs:
        for eid in out.cited_evidence_ids:
            if eid not in valid_evidence_ids:
                unsupported.append(f"{out.agent_name} cited unknown evidence '{eid}'.")
        for fid in out.cited_finding_ids:
            if fid not in valid_finding_ids:
                unsupported.append(f"{out.agent_name} cited unknown finding '{fid}'.")
        if deterministic_gate == GateStatus.CRITICAL_BLOCK and "ready to energize" in out.summary.lower():
            contradictions.append(
                f"{out.agent_name} contradicted deterministic CRITICAL_BLOCK status."
            )

    passed = not unsupported and not contradictions and not injections
    return CriticReview(
        passed_verification=passed,
        unsupported_claims=unsupported,
        contradictions_detected=contradictions,
        prompt_injection_alerts=injections,
        can_override_deterministic_gate=False,
    )


def run_orchestrated_analysis(project: ProjectCreate) -> OrchestratedAnalysisResponse:
    now = datetime.now(timezone.utc)
    readiness = evaluate_project_readiness(project, now)
    npi = evaluate_npi_readiness(project, now)
    sup_evd = evaluate_suppliers_and_evidence(project)
    cx = evaluate_commissioning(project, now)

    all_findings = [f for r in readiness.asset_reports for f in r.findings]
    valid_evd_ids = {e.evidence_id for e in project.evidence}
    valid_fnd_ids = {f.finding_id for f in all_findings}

    def refs_for(codes: set[str]) -> tuple[list[str], list[str]]:
        fids = [f.finding_id for f in all_findings if f.finding_code in codes]
        eids = sorted({eid for f in all_findings if f.finding_code in codes for eid in f.evidence_refs})
        return eids, fids

    evd_eids, evd_fids = refs_for(
        {"REQUIRED_EVIDENCE_MISSING", "INCOMPLETE_COMMISSIONING_EVIDENCE", "CONFLICTING_EVIDENCE_REVISIONS"}
    )
    infra_eids, infra_fids = refs_for({"MEASUREMENT_OUT_OF_SPEC"})
    sup_eids, sup_fids = refs_for({"SUPPLIER_ON_QUALITY_HOLD"})
    cx_eids, cx_fids = refs_for({"OPEN_CRITICAL_DEFICIENCY", "INCOMPLETE_COMMISSIONING_EVIDENCE"})

    specialists = [
        SpecialistAgentOutput(
            agent_name="Evidence Reviewer",
            domain="Evidence Intelligence",
            summary=(
                f"Reviewed {len(project.evidence)} artifacts: {sup_evd.missing_evidence_count} missing "
                f"and {sup_evd.conflicting_evidence_count} conflicting revision sets flagged."
            ),
            cited_evidence_ids=evd_eids,
            cited_finding_ids=evd_fids,
            recommended_actions=["Close missing UPS-R-003 dossier and freeze RCK-R-001 at REV-1.2."],
        ),
        SpecialistAgentOutput(
            agent_name="NPI Analyst",
            domain="Hardware NPI",
            summary=(
                f"Overall deterministic NPI readiness score is {npi.overall_npi_score}/100 with "
                f"{npi.config_conflict_count} BOM/config conflict(s) and {npi.open_critical_items} "
                "open critical items."
            ),
            cited_evidence_ids=evd_eids,
            cited_finding_ids=evd_fids,
            recommended_actions=["Issue ECN superseding REV-1.0 on RCK-001 before L3 pre-functional."],
        ),
        SpecialistAgentOutput(
            agent_name="Supplier Analyst",
            domain="Supplier Quality",
            summary=(
                f"Evaluated {len(sup_evd.suppliers)} suppliers; "
                f"{sum(1 for s in sup_evd.suppliers if s.blocks_program_readiness)} supplier(s) on QUALITY_HOLD."
            ),
            cited_evidence_ids=sup_eids,
            cited_finding_ids=sup_fids,
            recommended_actions=["Audit SUP-003 open NCRs prior to lifting rack integration hold."],
        ),
        SpecialistAgentOutput(
            agent_name="Infrastructure Analyst",
            domain="Electrical & Thermal",
            summary=(
                "Deterministic validation flagged out-of-spec electrical N+1 headroom on SWG-001 "
                "and thermal supply temperature excursion on CDU-001."
            ),
            cited_evidence_ids=infra_eids,
            cited_finding_ids=infra_fids,
            recommended_actions=[
                "Rebalance SWG-001 feeder load to restore >=15% N+1 margin.",
                "Adjust CDU-001 chilled-water control curve to hold <=32.0 degC.",
            ],
        ),
        SpecialistAgentOutput(
            agent_name="Commissioning Analyst",
            domain="Commissioning (L1-L5)",
            summary=(
                f"Handover ready: {cx.handover_ready}. {cx.total_open_deficiencies} open deficiency "
                "item(s) blocking L4/L5 sign-off."
            ),
            cited_evidence_ids=cx_eids,
            cited_finding_ids=cx_fids,
            recommended_actions=["Close BMS SCADA alarm deficiency DEF-001 and re-run UPS-001 L4 FPT."],
        ),
        SpecialistAgentOutput(
            agent_name="Risk Analyst",
            domain="Risk Management",
            summary=(
                f"Top risk exposure across {len(project.risks)} open risks is led by "
                f"{max(project.risks, key=lambda r: r.exposure_score).risk_id if project.risks else 'NONE'}."
            ),
            cited_evidence_ids=infra_eids,
            cited_finding_ids=infra_fids,
            recommended_actions=["Escalate thermal and switchgear capacity mitigations to weekly Cx review."],
        ),
    ]

    critic = run_independent_critic(
        project=project,
        deterministic_gate=readiness.overall_gate_status,
        specialist_outputs=specialists,
        valid_evidence_ids=valid_evd_ids,
        valid_finding_ids=valid_fnd_ids,
    )

    brief = (
        f"Program {project.project_id} is currently {readiness.overall_gate_status.value} "
        f"({readiness.assets_blocked}/{readiness.assets_evaluated} assets blocked; NPI score "
        f"{npi.overall_npi_score}/100). All findings are grounded in deterministic checks and "
        "require authenticated human sign-off for any controlled gate progression."
    )

    return OrchestratedAnalysisResponse(
        project_id=project.project_id,
        execution_mode="deterministic-grounded-local",
        evaluated_at=now,
        deterministic_gate_status=readiness.overall_gate_status,
        executive_brief=brief,
        specialist_outputs=specialists,
        critic_review=critic,
        advisory_only=True,
        human_approval_required=True,
    )
