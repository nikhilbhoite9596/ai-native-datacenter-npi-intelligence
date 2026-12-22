"""Versioned Pydantic v2 domain contracts for DataCenter IQ."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


class CommissioningLevel(str, Enum):
    L1_FAT = "L1_FAT"
    L2_RECEIPT = "L2_RECEIPT"
    L3_PRE_FUNC = "L3_PRE_FUNC"
    L4_FPT = "L4_FPT"
    L5_IST = "L5_IST"


class Severity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    MAJOR = "MAJOR"
    CRITICAL = "CRITICAL"


class GateStatus(str, Enum):
    ELIGIBLE_FOR_HUMAN_APPROVAL = "ELIGIBLE_FOR_HUMAN_APPROVAL"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    CRITICAL_BLOCK = "CRITICAL_BLOCK"


class ActionStatus(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    CLOSED = "CLOSED"


class ApprovalDecision(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WAIVED_WITH_CONDITIONS = "WAIVED_WITH_CONDITIONS"


def _require_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware (UTC).")
    return value.astimezone(timezone.utc)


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
    def _strip_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned

    @field_validator("recorded_at")
    @classmethod
    def _validate_utc(cls, v: datetime) -> datetime:
        return _require_utc(v)


class EvidenceArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    requirement_id: str = Field(..., min_length=1)
    cx_level: CommissioningLevel
    spec_revision: str = Field(..., min_length=1)
    source_supplier: str = Field(..., min_length=1)
    sha256: str
    submitted_at: datetime
    calibration_valid_until: Optional[datetime] = None
    is_complete: bool = True
    measurements: list[Measurement] = Field(default_factory=list)

    @field_validator("sha256")
    @classmethod
    def _validate_sha256(cls, v: str) -> str:
        if not SHA256_RE.match(v):
            raise ValueError("sha256 must be a 64-character lowercase hexadecimal digest.")
        return v

    @field_validator("submitted_at")
    @classmethod
    def _validate_submitted_at(cls, v: datetime) -> datetime:
        return _require_utc(v)

    @field_validator("calibration_valid_until")
    @classmethod
    def _validate_calibration(cls, v: Optional[datetime]) -> Optional[datetime]:
        return _require_utc(v) if v is not None else None


class AcceptanceLimit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_value: Optional[float] = None
    max_value: Optional[float] = None
    expected_unit: str = Field(..., min_length=1)


class Requirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    cx_level: CommissioningLevel
    required_spec_revision: str = Field(..., min_length=1)
    mandatory: bool = True
    requires_calibration: bool = False
    acceptance_limits: dict[str, AcceptanceLimit] = Field(default_factory=dict)


class Asset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    system: str = Field(..., min_length=1)
    subsystem: str = Field(..., min_length=1)
    supplier: str = Field(..., min_length=1)
    site: str = Field(..., min_length=1)
    facility: str = Field(..., min_length=1)
    target_cx_level: CommissioningLevel


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    site: str = Field(..., min_length=1)
    facility: str = Field(..., min_length=1)
    synthetic_data_flag: bool = True
    assets: list[Asset]
    requirements: list[Requirement]
    evidence: list[EvidenceArtifact] = Field(default_factory=list)


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    requirement_id: str = Field(..., min_length=1)
    finding_code: str = Field(..., min_length=1)
    severity: Severity
    summary: str = Field(..., min_length=1)
    evidence_refs: list[str] = Field(default_factory=list)
    evidence_hashes: list[str] = Field(default_factory=list)
    gate_status: GateStatus
    advisory_only: bool = True


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str = Field(..., min_length=1)
    finding_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    owner_role: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    due_days: int = Field(..., ge=1)
    status: ActionStatus = ActionStatus.OPEN


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    target_cx_level: CommissioningLevel
    approver_id: str = Field(..., min_length=1)
    approver_role: str = Field(..., min_length=1)
    decision: ApprovalDecision
    rationale: str = Field(..., min_length=10)
    decided_at: datetime

    @field_validator("decided_at")
    @classmethod
    def _validate_decided_at(cls, v: datetime) -> datetime:
        return _require_utc(v)


class ReadinessReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_id: str = Field(..., min_length=1)
    project_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    target_cx_level: CommissioningLevel
    evaluated_at: datetime
    overall_gate_status: GateStatus
    requirements_total: int = Field(..., ge=0)
    requirements_passed: int = Field(..., ge=0)
    findings: list[Finding] = Field(default_factory=list)
    actions: list[Action] = Field(default_factory=list)
    advisory_only: bool = True
    human_approval_required: bool = True

    @field_validator("evaluated_at")
    @classmethod
    def _validate_evaluated_at(cls, v: datetime) -> datetime:
        return _require_utc(v)
