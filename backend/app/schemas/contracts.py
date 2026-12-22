"""Typed Pydantic v2 domain and API contracts for DataCenter IQ."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.enums import (
    ActionStatus,
    ApprovalDecision,
    AssetDomain,
    CommissioningLevel,
    GateStatus,
    Severity,
    SupplierStatus,
    VerificationStatus,
)

SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def _require_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware (UTC).")
    return value.astimezone(UTC)


class Measurement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    measurement_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    test_run_id: str = Field(..., min_length=1)
    parameter: str = Field(..., min_length=1)
    value: float
    unit: str = Field(..., min_length=1)
    recorded_at: datetime

    @field_validator("unit", "parameter", "asset_id", "test_run_id")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned

    @field_validator("recorded_at")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        return _require_utc(v)


class AcceptanceLimit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_value: float | None = None
    max_value: float | None = None
    expected_unit: str = Field(..., min_length=1)


class Supplier(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    qualification_status: SupplierStatus
    open_ncr_count: int = Field(0, ge=0)
    quality_score: float = Field(..., ge=0.0, le=100.0)
    # v1.2 supplier quality expansion (backward-compatible defaults)
    capa_open_count: int = Field(0, ge=0)
    capa_overdue_count: int = Field(0, ge=0)
    on_time_delivery_pct: float = Field(100.0, ge=0.0, le=100.0)
    technical_compliance_score: float = Field(100.0, ge=0.0, le=100.0)
    qualified_equipment_types: list[str] = Field(default_factory=list)


class Asset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    domain: AssetDomain
    system: str = Field(..., min_length=1)
    subsystem: str = Field(..., min_length=1)
    supplier_id: str = Field(..., min_length=1)
    site: str = Field(..., min_length=1)
    facility: str = Field(..., min_length=1)
    target_cx_level: CommissioningLevel


class Requirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    domain: AssetDomain
    title: str = Field(..., min_length=1)
    cx_level: CommissioningLevel
    required_spec_revision: str = Field(..., min_length=1)
    mandatory: bool = True
    applicable: bool = True
    requires_calibration: bool = False
    verification_method: str = "CALCULATION_AND_TEST"
    requires_calculation: bool = True
    requires_commissioning_test: bool = True
    acceptance_limits: dict[str, AcceptanceLimit] = Field(default_factory=dict)


class EvidenceArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    requirement_id: str = Field(..., min_length=1)
    cx_level: CommissioningLevel
    spec_revision: str = Field(..., min_length=1)
    supplier_id: str = Field(..., min_length=1)
    sha256: str
    submitted_at: datetime
    calibration_valid_until: datetime | None = None
    is_complete: bool = True
    description: str | None = None
    raw_content: str | None = None
    measurements: list[Measurement] = Field(default_factory=list)

    @field_validator("sha256")
    @classmethod
    def _sha256(cls, v: str) -> str:
        if not SHA256_RE.match(v):
            raise ValueError("sha256 must be a 64-character lowercase hex digest.")
        return v

    @field_validator("submitted_at")
    @classmethod
    def _submitted_utc(cls, v: datetime) -> datetime:
        return _require_utc(v)

    @field_validator("calibration_valid_until")
    @classmethod
    def _cal_utc(cls, v: datetime | None) -> datetime | None:
        return _require_utc(v) if v is not None else None


class RiskRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    domain: AssetDomain
    title: str = Field(..., min_length=1)
    severity_score: int = Field(..., ge=1, le=5)
    likelihood_score: int = Field(..., ge=1, le=5)
    mitigation_plan: str = Field(..., min_length=1)
    owner_role: str = Field(..., min_length=1)
    status: str = "OPEN"

    @property
    def exposure_score(self) -> int:
        return self.severity_score * self.likelihood_score


class Deficiency(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deficiency_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    cx_level: CommissioningLevel
    severity: Severity
    description: str = Field(..., min_length=1)
    status: ActionStatus = ActionStatus.OPEN


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    site: str = Field(..., min_length=1)
    facility: str = Field(..., min_length=1)
    synthetic_data_flag: bool = True
    suppliers: list[Supplier] = Field(default_factory=list)
    assets: list[Asset] = Field(default_factory=list)
    requirements: list[Requirement] = Field(default_factory=list)
    evidence: list[EvidenceArtifact] = Field(default_factory=list)
    risks: list[RiskRecord] = Field(default_factory=list)
    deficiencies: list[Deficiency] = Field(default_factory=list)
    # v1.2 extensions (backward-compatible defaults)
    mechanical_equipment: list[dict[str, Any]] = Field(default_factory=list)
    witness_records: list[dict[str, Any]] = Field(default_factory=list)
    retest_records: list[dict[str, Any]] = Field(default_factory=list)
    # v1.5.1 data-driven integrity records (backward-compatible defaults)
    engineering_inputs: dict[str, Any] = Field(default_factory=dict)
    calculation_executions: list[dict[str, Any]] = Field(default_factory=list)
    commissioning_executions: list[dict[str, Any]] = Field(default_factory=list)
    dependency_rules: list[dict[str, Any]] = Field(default_factory=list)
    lifecycle_events: list[dict[str, Any]] = Field(default_factory=list)
    verification_rules: dict[str, Any] = Field(default_factory=dict)
    # v1.5.2 traceable threshold provenance records (backward-compatible default)
    threshold_provenance: list[dict[str, Any]] = Field(default_factory=list)


class ProjectSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    name: str
    site: str
    facility: str
    synthetic_data_flag: bool
    asset_count: int
    supplier_count: int
    requirement_count: int
    evidence_count: int
    risk_count: int


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    requirement_id: str = Field(..., min_length=1)
    finding_code: str = Field(..., min_length=1)
    severity: Severity
    verification_status: VerificationStatus
    summary: str = Field(..., min_length=1)
    evidence_refs: list[str] = Field(default_factory=list)
    evidence_hashes: list[str] = Field(default_factory=list)
    gate_status: GateStatus
    advisory_only: bool = True


class ActionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str = Field(..., min_length=1)
    finding_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    owner_role: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    due_days: int = Field(..., ge=1)
    status: ActionStatus = ActionStatus.OPEN


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approver_id: str = Field(..., min_length=1)
    approver_role: str = Field(..., min_length=1)
    decision: ApprovalDecision
    rationale: str = Field(..., min_length=10)


class ApprovalResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: str
    project_id: str
    asset_id: str
    allowed: bool
    reason: str
    gate_status_at_decision: GateStatus
    decided_at: datetime


class AuditEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    project_id: str
    actor_id: str
    actor_role: str
    event_type: str
    target_id: str
    outcome: str
    details: str
    created_at: datetime


class RequirementEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    title: str
    verification_status: VerificationStatus
    finding_codes: list[str] = Field(default_factory=list)


class AssetReadinessReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_id: str
    project_id: str
    asset_id: str
    asset_name: str
    domain: AssetDomain
    target_cx_level: CommissioningLevel
    overall_gate_status: GateStatus
    verification_breakdown: dict[str, int]
    requirements: list[RequirementEvaluation]
    findings: list[Finding]
    actions: list[ActionItem]
    advisory_only: bool = True
    human_approval_required: bool = True


class ProjectReadinessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    overall_gate_status: GateStatus
    assets_evaluated: int
    assets_blocked: int
    asset_reports: list[AssetReadinessReport]
    advisory_only: bool = True
