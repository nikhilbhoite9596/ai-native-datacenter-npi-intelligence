"""Versioned /api/v1 REST endpoints for DataCenter IQ."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from app.db.repository import DataRepository
from app.engines.readiness import evaluate_asset, evaluate_project_readiness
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


@router.get("/health")
def health(repo: DataRepository = Depends(get_repo)) -> dict[str, object]:
    projects = repo.list_projects()
    return {
        "status": "ok",
        "service": "datacenter-iq",
        "projects_loaded": len(projects),
    }


@router.get("/projects", response_model=list[ProjectSummary])
def list_projects(repo: DataRepository = Depends(get_repo)) -> list[ProjectSummary]:
    return repo.list_projects()


@router.post("/projects", response_model=ProjectSummary, status_code=201)
def create_project(
    payload: ProjectCreate, repo: DataRepository = Depends(get_repo)
) -> ProjectSummary:
    return repo.upsert_project(payload)


def _require_project(repo: DataRepository, project_id: str) -> ProjectCreate:
    project = repo.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")
    return project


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


@router.get("/projects/{project_id}/risks", response_model=list[RiskRecord])
def get_risks(project_id: str, repo: DataRepository = Depends(get_repo)) -> list[RiskRecord]:
    risks = _require_project(repo, project_id).risks
    return sorted(risks, key=lambda r: r.exposure_score, reverse=True)


@router.get("/projects/{project_id}/readiness", response_model=ProjectReadinessResponse)
def get_project_readiness(
    project_id: str, repo: DataRepository = Depends(get_repo)
) -> ProjectReadinessResponse:
    project = _require_project(repo, project_id)
    return evaluate_project_readiness(project)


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
    from datetime import datetime, timezone

    project = _require_project(repo, project_id)
    matching = [a for a in project.assets if a.asset_id == asset_id]
    if not matching:
        raise HTTPException(status_code=404, detail=f"Asset '{asset_id}' not found.")

    report = evaluate_asset(project, matching[0], datetime.now(timezone.utc))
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
