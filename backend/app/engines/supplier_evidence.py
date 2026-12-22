"""Phase 2 Deterministic Supplier Qualification & Evidence Intelligence Engine."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import CommissioningLevel, Severity, SupplierStatus
from app.domain.evidence_integrity import evaluate_project_evidence_integrity
from app.schemas.contracts import EvidenceArtifact, ProjectCreate


class SupplierAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: str
    name: str
    category: str
    qualification_status: SupplierStatus
    quality_score: float
    open_ncr_count: int
    evidence_submitted_count: int
    incomplete_evidence_count: int
    risk_tier: Severity
    blocks_program_readiness: bool
    recommended_action: str
    # v1.2 CAPA, delivery, technical compliance, equipment-specific qualification
    capa_open_count: int = 0
    capa_overdue_count: int = 0
    on_time_delivery_pct: float = 100.0
    technical_compliance_score: float = 100.0
    qualified_equipment_types: list[str] = Field(default_factory=list)
    delivery_risk_flag: bool = False


class EvidenceCoverageItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    asset_id: str
    required_revision: str
    evidence_ids: list[str]
    canonical_statuses: dict[str, str] = Field(default_factory=dict)
    status: str  # COVERED | MISSING | INCOMPLETE | CONFLICTING_REVISION


class SupplierEvidenceSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    suppliers: list[SupplierAssessment]
    evidence_coverage: list[EvidenceCoverageItem]
    missing_evidence_count: int
    conflicting_evidence_count: int
    advisory_only: bool = True


class EvidenceIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    requirement_id: str = Field(..., min_length=1)
    cx_level: CommissioningLevel
    spec_revision: str = Field(..., min_length=1)
    supplier_id: str = Field(..., min_length=1)
    raw_content: str = Field(..., min_length=1)
    description: str | None = None
    is_complete: bool = True
    calibration_valid_until: datetime | None = None


def evaluate_suppliers_and_evidence(
    project: ProjectCreate,
    artifact_dir: Path | None = None,
) -> SupplierEvidenceSummary:
    canon_results = evaluate_project_evidence_integrity(project, artifact_dir=artifact_dir)
    canon_by_id = {r.evidence_id: r.status for r in canon_results}
    evd_by_supplier: dict[str, list[EvidenceArtifact]] = {}
    evd_by_req: dict[tuple[str, str], list[EvidenceArtifact]] = {}
    for e in project.evidence:
        evd_by_supplier.setdefault(e.supplier_id, []).append(e)
        evd_by_req.setdefault((e.asset_id, e.requirement_id), []).append(e)

    assessments: list[SupplierAssessment] = []
    for s in project.suppliers:
        evds = evd_by_supplier.get(s.supplier_id, [])
        incomplete = sum(1 for e in evds if not e.is_complete)
        if s.qualification_status in (SupplierStatus.QUALITY_HOLD, SupplierStatus.DISQUALIFIED):
            tier = Severity.CRITICAL
            blocks = True
            rec = f"Maintain hold on {s.supplier_id}; close {s.open_ncr_count} NCR(s) and re-audit."
        elif s.capa_overdue_count > 0:
            tier = Severity.CRITICAL
            blocks = True
            rec = f"Resolve {s.capa_overdue_count} overdue CAPA(s) for {s.supplier_id}."
        elif s.qualification_status == SupplierStatus.CONDITIONAL or s.open_ncr_count > 0:
            tier = Severity.MAJOR
            blocks = False
            rec = f"Track conditional closure for {s.supplier_id} ({s.open_ncr_count} open NCRs)."
        else:
            tier = Severity.INFO
            blocks = False
            rec = "Maintain standard incoming inspection cadence."

        assessments.append(
            SupplierAssessment(
                supplier_id=s.supplier_id,
                name=s.name,
                category=s.category,
                qualification_status=s.qualification_status,
                quality_score=s.quality_score,
                open_ncr_count=s.open_ncr_count,
                evidence_submitted_count=len(evds),
                incomplete_evidence_count=incomplete,
                risk_tier=tier,
                blocks_program_readiness=blocks,
                recommended_action=rec,
                capa_open_count=s.capa_open_count,
                capa_overdue_count=s.capa_overdue_count,
                on_time_delivery_pct=s.on_time_delivery_pct,
                technical_compliance_score=s.technical_compliance_score,
                qualified_equipment_types=s.qualified_equipment_types,
                delivery_risk_flag=s.on_time_delivery_pct < 90.0,
            )
        )

    coverage: list[EvidenceCoverageItem] = []
    missing_cnt = 0
    conflict_cnt = 0
    for r in project.requirements:
        evds = evd_by_req.get((r.asset_id, r.requirement_id), [])
        revs = sorted({e.spec_revision for e in evds})
        if not evds:
            st = "MISSING"
            missing_cnt += 1
        elif len(revs) > 1:
            st = "CONFLICTING_REVISION"
            conflict_cnt += 1
        elif any(not e.is_complete for e in evds):
            st = "INCOMPLETE"
        else:
            st = "COVERED"

        coverage.append(
            EvidenceCoverageItem(
                requirement_id=r.requirement_id,
                asset_id=r.asset_id,
                required_revision=r.required_spec_revision,
                evidence_ids=[e.evidence_id for e in evds],
                canonical_statuses={e.evidence_id: canon_by_id.get(e.evidence_id, "UNVERIFIED") for e in evds},
                status=st,
            )
        )

    return SupplierEvidenceSummary(
        project_id=project.project_id,
        suppliers=assessments,
        evidence_coverage=coverage,
        missing_evidence_count=missing_cnt,
        conflicting_evidence_count=conflict_cnt,
        advisory_only=True,
    )


def build_ingested_artifact(req: EvidenceIngestRequest) -> EvidenceArtifact:
    digest = hashlib.sha256(req.raw_content.encode("utf-8")).hexdigest()
    return EvidenceArtifact(
        evidence_id=req.evidence_id,
        title=req.title,
        asset_id=req.asset_id,
        requirement_id=req.requirement_id,
        cx_level=req.cx_level,
        spec_revision=req.spec_revision,
        supplier_id=req.supplier_id,
        sha256=digest,
        submitted_at=datetime.now(UTC),
        calibration_valid_until=req.calibration_valid_until,
        is_complete=req.is_complete,
        description=req.description,
        raw_content=req.raw_content,
        measurements=[],
    )
