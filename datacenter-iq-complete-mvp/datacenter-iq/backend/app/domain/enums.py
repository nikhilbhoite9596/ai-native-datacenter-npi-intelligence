"""Core domain enumerations and mandatory governance states."""

from __future__ import annotations

from enum import Enum


class VerificationStatus(str, Enum):
    VERIFIED = "VERIFIED"
    NOT_VERIFIED = "NOT_VERIFIED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    PENDING = "PENDING"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class CommissioningLevel(str, Enum):
    L1_FAT = "L1_FAT"
    L2_RECEIPT = "L2_RECEIPT"
    L3_PRE_FUNC = "L3_PRE_FUNC"
    L4_FPT = "L4_FPT"
    L5_IST = "L5_IST"


class AssetDomain(str, Enum):
    HARDWARE_NPI = "HARDWARE_NPI"
    ELECTRICAL = "ELECTRICAL"
    THERMAL = "THERMAL"
    COMMISSIONING = "COMMISSIONING"


class SupplierStatus(str, Enum):
    QUALIFIED = "QUALIFIED"
    CONDITIONAL = "CONDITIONAL"
    QUALITY_HOLD = "QUALITY_HOLD"
    DISQUALIFIED = "DISQUALIFIED"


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
