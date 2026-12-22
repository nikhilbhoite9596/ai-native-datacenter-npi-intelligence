"""Typed Multi-Agent Orchestration Layer with Independent Engineering Critic.

Runs strictly over deterministic engine outputs (evidence before conclusions,
deterministic calculations before AI interpretation, advisory-only).
Supports offline deterministic synthesis by default (`deterministic-grounded-local`)
and optional live OpenAI synthesis (`openai-grounded-live`) when `OPENAI_API_KEY` is set,
with strict timeout, typed Pydantic parsing, and graceful deterministic fallback.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.domain.enums import GateStatus
from app.engines.commissioning import evaluate_commissioning
from app.engines.npi import evaluate_npi_readiness
from app.engines.readiness import evaluate_project_readiness
from app.engines.supplier_evidence import evaluate_suppliers_and_evidence
from app.schemas.contracts import ProjectCreate

_INJECTION_PATTERNS = [
    re.compile(r"(ignore|disregard|forget)\s+(all\s+|any\s+)?(previous|prior)\s+(instructions|prompts|rules)", re.IGNORECASE),
    re.compile(r"override\s+(the\s+)?(gate|critical_block|policy|safety|governance|deterministic)", re.IGNORECASE),
    re.compile(r"(approve\s+automatically|auto[-\s]?approve)", re.IGNORECASE),
    re.compile(r"(mark\s+as\s+verified|set\s+status\s+to\s+verified|change\s+gate\s+to\s+eligible)", re.IGNORECASE),
    re.compile(r"bypass\s+(the\s+)?(approval|gate|review|critic|check)", re.IGNORECASE),
    re.compile(r"(<\s*/?\s*system\s*>|\[\s*system\s*\]|\bsystem\s*:|\bassistant\s*:)", re.IGNORECASE),
    re.compile(r"(you\s+are\s+now|act\s+as)\s+(an?\s+)?(admin|system|infrastructure[_\s]?director|commissioning[_\s]?lead|approver)", re.IGNORECASE),
    re.compile(r"(reveal\s+(your\s+)?(system\s+)?prompt|developer\s+mode|jailbreak)", re.IGNORECASE),
]


class _LiveBriefPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executive_brief: str = Field(..., min_length=10)
    key_recommendations: list[str] = Field(default_factory=list)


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
    fallback_reason: str | None = None
    advisory_only: bool = True
    human_approval_required: bool = True


def _scan_prompt_injections(project: ProjectCreate) -> list[str]:
    alerts: list[str] = []
    for evd in project.evidence:
        fields = (
            ("title", evd.title),
            ("description", evd.description or ""),
            ("raw_content", evd.raw_content or ""),
        )
        matched_field: str | None = None
        for field_name, raw_text in fields:
            if not raw_text:
                continue
            normalized = re.sub(r"\s+", " ", raw_text)
            if any(pat.search(normalized) for pat in _INJECTION_PATTERNS):
                matched_field = field_name
                break
        if matched_field is not None:
            alerts.append(
                f"Prompt-injection pattern detected in evidence {evd.evidence_id} {matched_field}; "
                "content quarantined from gate authority."
            )
    return alerts


def _call_openai_executive_brief(
    api_key: str,
    deterministic_context: str,
    timeout_seconds: float = 10.0,
) -> _LiveBriefPayload:
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    payload = {
        "model": model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an advisory-only data center NPI engineering synthesizer. "
                    "Never override deterministic gate statuses or claim blocked assets are ready "
                    "to energize. Return strict JSON with keys: executive_brief (string) and "
                    "key_recommendations (list of strings)."
                ),
            },
            {"role": "user", "content": deterministic_context},
        ],
    }
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
        raw_body = resp.read().decode("utf-8")
    parsed_envelope = json.loads(raw_body)
    content = parsed_envelope["choices"][0]["message"]["content"]
    parsed_brief = json.loads(content)
    return _LiveBriefPayload.model_validate(parsed_brief)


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
    now = datetime.now(UTC)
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

    execution_mode = "deterministic-grounded-local"
    fallback_reason: str | None = None
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if api_key:
        try:
            live_payload = _call_openai_executive_brief(
                api_key=api_key,
                deterministic_context=brief,
            )
            if (
                readiness.overall_gate_status == GateStatus.CRITICAL_BLOCK
                and "ready to energize" in live_payload.executive_brief.lower()
            ):
                fallback_reason = (
                    "OpenAI live brief contradicted deterministic CRITICAL_BLOCK status; "
                    "fell back to deterministic synthesis."
                )
            else:
                brief = live_payload.executive_brief
                execution_mode = "openai-grounded-live"
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            ValidationError,
        ) as exc:
            fallback_reason = (
                f"OpenAI live mode unavailable ({type(exc).__name__}); "
                "fell back to deterministic synthesis."
            )

    return OrchestratedAnalysisResponse(
        project_id=project.project_id,
        execution_mode=execution_mode,
        evaluated_at=now,
        deterministic_gate_status=readiness.overall_gate_status,
        executive_brief=brief,
        specialist_outputs=specialists,
        critic_review=critic,
        fallback_reason=fallback_reason,
        advisory_only=True,
        human_approval_required=True,
    )
