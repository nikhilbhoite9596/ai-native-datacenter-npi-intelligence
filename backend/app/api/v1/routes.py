"""Complete Versioned /api/v1 REST endpoints for DataCenter IQ (Phases 0-7)."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request

from app.agents.orchestrator import OrchestratedAnalysisResponse, run_orchestrated_analysis
from app.core.config import get_settings
from app.db.repository import DataRepository
from app.domain.engineering_contract import (
    ENGINE_VERSION_V1_5,
    ProjectEngineeringAssessmentsResponse,
    UnifiedEngineeringAssessment,
    build_project_engineering_assessments,
)
from app.engines.commissioning import CommissioningOverview, evaluate_commissioning
from app.engines.dependencies import (
    CrossDomainDependenciesResponse,
    LifecycleTracesResponse,
    evaluate_cross_domain_dependencies,
    evaluate_lifecycle_traces,
)
from app.engines.electrical import (
    AdvancedElectricalCalcInput,
    AdvancedElectricalCalcResult,
    ElectricalCalcInput,
    ElectricalCalcResult,
    ValidatedElectricalCalcInput,
    ValidatedElectricalCalcResult,
    calculate_advanced_electrical,
    calculate_electrical_capacity,
    calculate_validated_electrical,
)
from app.engines.gates import LifecycleGatesResponse, evaluate_lifecycle_gates
from app.engines.mechanical import (
    MechanicalOverview,
    PumpOperatingPointInput,
    calculate_pump_operating_point,
    evaluate_mechanical_systems,
)
from app.engines.npi import (
    ConfigBaselineConflict,
    NPIReadinessResponse,
    OpenItem,
    collect_open_items,
    detect_config_conflicts,
    evaluate_npi_readiness,
)
from app.engines.readiness import evaluate_asset, evaluate_project_readiness
from app.engines.supplier_evidence import (
    EvidenceIngestRequest,
    SupplierEvidenceSummary,
    build_ingested_artifact,
    evaluate_suppliers_and_evidence,
)
from app.engines.thermal import (
    AdvancedThermalCalcInput,
    AdvancedThermalCalcResult,
    ThermalCalcInput,
    ThermalCalcResult,
    ValidatedThermalCalcInput,
    ValidatedThermalCalcResult,
    calculate_advanced_thermal,
    calculate_thermal_envelope,
    calculate_validated_thermal,
)
from app.engines.traceability import (
    RequirementsTraceabilityResponse,
    evaluate_requirements_traceability,
)
from app.governance.policy import evaluate_human_approval
from app.schemas.contracts import (
    ApprovalRequest,
    ApprovalResult,
    Asset,
    AuditEvent,
    EvidenceArtifact,
    ProjectCreate,
    ProjectReadinessResponse,
    ProjectSummary,
    Requirement,
    RiskRecord,
    Supplier,
)

router = APIRouter(prefix="/api/v1", tags=["DataCenter IQ v1"])


def get_repo(request: Request) -> DataRepository:
    return request.app.state.repo


def _require_project(repo: DataRepository, project_id: str) -> ProjectCreate:
    project = repo.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")
    return project


def _get_commit_sha() -> str:
    try:
        repo_root = Path(__file__).resolve().parents[4]
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        )
        return out.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


@router.get("/health")
def health(repo: DataRepository = Depends(get_repo)) -> dict[str, object]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "datacenter-iq",
        "version": settings.app_version,
        "commit_sha": _get_commit_sha(),
        "engine_version": ENGINE_VERSION_V1_5,
        "projects_loaded": len(repo.list_projects()),
    }


@router.get("/projects", response_model=list[ProjectSummary])
def list_projects(repo: DataRepository = Depends(get_repo)) -> list[ProjectSummary]:
    return repo.list_projects()


@router.post("/projects", response_model=ProjectSummary, status_code=201)
def create_project(
    payload: ProjectCreate, repo: DataRepository = Depends(get_repo)
) -> ProjectSummary:
    return repo.upsert_project(payload)


@router.get("/projects/{project_id}", response_model=ProjectCreate)
def get_project(project_id: str, repo: DataRepository = Depends(get_repo)) -> ProjectCreate:
    return _require_project(repo, project_id)


@router.get("/projects/{project_id}/assets", response_model=list[Asset])
def get_assets(project_id: str, repo: DataRepository = Depends(get_repo)) -> list[Asset]:
    return _require_project(repo, project_id).assets


@router.get("/projects/{project_id}/suppliers", response_model=list[Supplier])
def get_suppliers(project_id: str, repo: DataRepository = Depends(get_repo)) -> list[Supplier]:
    return _require_project(repo, project_id).suppliers


@router.get("/projects/{project_id}/requirements", response_model=list[Requirement])
def get_requirements(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> list[Requirement]:
    return _require_project(repo, project_id).requirements


@router.get("/projects/{project_id}/evidence", response_model=list[EvidenceArtifact])
def get_evidence(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> list[EvidenceArtifact]:
    return _require_project(repo, project_id).evidence


@router.post(
    "/projects/{project_id}/evidence",
    response_model=EvidenceArtifact,
    status_code=201,
)
def ingest_evidence(
    project_id: str,
    payload: EvidenceIngestRequest,
    repo: DataRepository = Depends(get_repo),
) -> EvidenceArtifact:
    project = _require_project(repo, project_id)
    artifact = build_ingested_artifact(payload)
    project.evidence.append(artifact)
    repo.upsert_project(project)
    repo.record_audit_event(
        project_id=project_id,
        actor_id="evidence-ingestion",
        actor_role="SYSTEM",
        event_type="EVIDENCE_INGESTED",
        target_id=artifact.evidence_id,
        outcome="SUCCESS",
        details=f"Registered SHA-256 {artifact.sha256[:12]}... for {artifact.requirement_id}",
    )
    return artifact


@router.get("/projects/{project_id}/risks", response_model=list[RiskRecord])
def get_risks(project_id: str, repo: DataRepository = Depends(get_repo)) -> list[RiskRecord]:
    return sorted(_require_project(repo, project_id).risks, key=lambda r: r.exposure_score, reverse=True)


@router.get("/projects/{project_id}/readiness", response_model=ProjectReadinessResponse)
def get_project_readiness(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> ProjectReadinessResponse:
    return evaluate_project_readiness(_require_project(repo, project_id))


@router.get("/projects/{project_id}/npi/readiness", response_model=NPIReadinessResponse)
def get_npi_readiness(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> NPIReadinessResponse:
    return evaluate_npi_readiness(_require_project(repo, project_id))


@router.get(
    "/projects/{project_id}/npi/config-conflicts",
    response_model=list[ConfigBaselineConflict],
)
def get_npi_config_conflicts(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> list[ConfigBaselineConflict]:
    return detect_config_conflicts(_require_project(repo, project_id))


@router.get("/projects/{project_id}/npi/open-items", response_model=list[OpenItem])
def get_npi_open_items(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> list[OpenItem]:
    return collect_open_items(_require_project(repo, project_id))


@router.get(
    "/projects/{project_id}/suppliers/assessment",
    response_model=SupplierEvidenceSummary,
)
def get_supplier_evidence_assessment(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> SupplierEvidenceSummary:
    return evaluate_suppliers_and_evidence(_require_project(repo, project_id))


@router.post("/calculations/electrical", response_model=ElectricalCalcResult, deprecated=True)
def run_electrical_calc(payload: ElectricalCalcInput) -> ElectricalCalcResult:
    return calculate_electrical_capacity(payload)


@router.post(
    "/calculations/electrical/advanced",
    response_model=AdvancedElectricalCalcResult,
    deprecated=True,
)
def run_electrical_calc_advanced(
    payload: AdvancedElectricalCalcInput,
) -> AdvancedElectricalCalcResult:
    return calculate_advanced_electrical(payload)


@router.post("/calculations/electrical/validated", response_model=ValidatedElectricalCalcResult)
def run_electrical_calc_validated(
    payload: ValidatedElectricalCalcInput,
) -> ValidatedElectricalCalcResult:
    return calculate_validated_electrical(payload)


@router.post("/calculations/thermal", response_model=ThermalCalcResult, deprecated=True)
def run_thermal_calc(payload: ThermalCalcInput) -> ThermalCalcResult:
    return calculate_thermal_envelope(payload)


@router.post(
    "/calculations/thermal/advanced",
    response_model=AdvancedThermalCalcResult,
    deprecated=True,
)
def run_thermal_calc_advanced(
    payload: AdvancedThermalCalcInput,
) -> AdvancedThermalCalcResult:
    return calculate_advanced_thermal(payload)


@router.post("/calculations/thermal/validated", response_model=ValidatedThermalCalcResult)
def run_thermal_calc_validated(
    payload: ValidatedThermalCalcInput,
) -> ValidatedThermalCalcResult:
    return calculate_validated_thermal(payload)


@router.get("/projects/{project_id}/mechanical", response_model=MechanicalOverview)
def get_mechanical_overview(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> MechanicalOverview:
    return evaluate_mechanical_systems(_require_project(repo, project_id))


@router.post(
    "/calculations/mechanical/pump-operating-point",
    response_model=UnifiedEngineeringAssessment,
)
def run_pump_operating_point(
    payload: PumpOperatingPointInput,
) -> UnifiedEngineeringAssessment:
    return calculate_pump_operating_point(payload)


@router.get(
    "/projects/{project_id}/engineering-assessments",
    response_model=ProjectEngineeringAssessmentsResponse,
)
def get_engineering_assessments(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> ProjectEngineeringAssessmentsResponse:
    return build_project_engineering_assessments(_require_project(repo, project_id))


@router.get(
    "/projects/{project_id}/traceability",
    response_model=RequirementsTraceabilityResponse,
)
def get_requirements_traceability(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> RequirementsTraceabilityResponse:
    return evaluate_requirements_traceability(_require_project(repo, project_id))


@router.get(
    "/projects/{project_id}/dependencies",
    response_model=CrossDomainDependenciesResponse,
)
def get_cross_domain_dependencies(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> CrossDomainDependenciesResponse:
    return evaluate_cross_domain_dependencies(_require_project(repo, project_id))


@router.get(
    "/projects/{project_id}/lifecycle-trace",
    response_model=LifecycleTracesResponse,
)
def get_lifecycle_traces(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> LifecycleTracesResponse:
    return evaluate_lifecycle_traces(_require_project(repo, project_id))


@router.get("/projects/{project_id}/gates", response_model=LifecycleGatesResponse)
def get_lifecycle_gates(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> LifecycleGatesResponse:
    project = _require_project(repo, project_id)
    audit_count = len(repo.list_audit_events(project_id))
    return evaluate_lifecycle_gates(project, audit_event_count=audit_count)


@router.get("/projects/{project_id}/commissioning", response_model=CommissioningOverview)
def get_commissioning_overview(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> CommissioningOverview:
    return evaluate_commissioning(_require_project(repo, project_id))


@router.get("/projects/{project_id}/ai/analyze", response_model=OrchestratedAnalysisResponse)
def get_ai_analysis(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> OrchestratedAnalysisResponse:
    return run_orchestrated_analysis(_require_project(repo, project_id))


@router.post(
    "/projects/{project_id}/assets/{asset_id}/approvals",
    response_model=ApprovalResult,
)
def submit_approval(
    project_id: str,
    asset_id: str,
    approval_req: ApprovalRequest,
    repo: DataRepository = Depends(get_repo),
) -> ApprovalResult:
    project = _require_project(repo, project_id)
    matching = [a for a in project.assets if a.asset_id == asset_id]
    if not matching:
        raise HTTPException(status_code=404, detail=f"Asset '{asset_id}' not found.")

    report = evaluate_asset(project, matching[0], datetime.now(UTC))
    allowed, reason = evaluate_human_approval(report, approval_req)
    return repo.record_approval(
        project_id=project_id,
        asset_id=asset_id,
        req=approval_req,
        allowed=allowed,
        reason=reason,
        gate_status_at_decision=report.overall_gate_status.value,
    )


@router.get("/projects/{project_id}/audit-events", response_model=list[AuditEvent])
def get_audit_events(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> list[AuditEvent]:
    _require_project(repo, project_id)
    return repo.list_audit_events(project_id)
