"""Mandatory fail-closed engineering governance policy enforcement."""

from __future__ import annotations

from app.domain.enums import ApprovalDecision, GateStatus, VerificationStatus
from app.schemas.contracts import ApprovalRequest, AssetReadinessReport, Finding

AUTHORIZED_APPROVAL_ROLES: frozenset[str] = frozenset(
    {
        "COMMISSIONING_LEAD",
        "INFRASTRUCTURE_DIRECTOR",
        "ELECTRICAL_PE",
        "PROGRAM_MANAGER",
    }
)

AUTHORIZED_WAIVER_ROLES: frozenset[str] = frozenset(
    {
        "COMMISSIONING_LEAD",
        "INFRASTRUCTURE_DIRECTOR",
    }
)

NO_EVIDENCE_CODES: frozenset[str] = frozenset(
    {"REQUIRED_EVIDENCE_MISSING", "SUPPLIER_ON_QUALITY_HOLD", "OPEN_CRITICAL_DEFICIENCY"}
)


class GovernanceViolationError(ValueError):
    """Raised when an internal engine emits a finding violating fail-closed invariants."""


def verify_finding_invariants(finding: Finding) -> None:
    if not finding.advisory_only:
        raise GovernanceViolationError(f"Finding {finding.finding_id} must be advisory_only=True.")

    if finding.finding_code == "REQUIRED_EVIDENCE_MISSING":
        if finding.gate_status != GateStatus.CRITICAL_BLOCK:
            raise GovernanceViolationError("Missing mandatory evidence must trigger CRITICAL_BLOCK.")
        if finding.verification_status != VerificationStatus.BLOCKED:
            raise GovernanceViolationError("Missing mandatory evidence must be BLOCKED.")
        return

    if finding.finding_code not in NO_EVIDENCE_CODES and (
        not finding.evidence_refs or len(finding.evidence_refs) != len(finding.evidence_hashes)
    ):
        raise GovernanceViolationError(
            f"Finding {finding.finding_id} ({finding.finding_code}) requires matching "
            "evidence_refs and evidence_hashes."
        )


def evaluate_human_approval(
    report: AssetReadinessReport,
    request: ApprovalRequest,
) -> tuple[bool, str]:
    """Enforce fail-closed human authority on controlled commissioning gates."""
    if request.approver_role not in AUTHORIZED_APPROVAL_ROLES:
        return (
            False,
            f"Denied: role '{request.approver_role}' is not authorized for gate approvals.",
        )

    if request.decision == ApprovalDecision.REJECTED:
        return (False, f"Rejected by {request.approver_id} ({request.approver_role}).")

    if report.overall_gate_status == GateStatus.CRITICAL_BLOCK:
        if request.decision == ApprovalDecision.APPROVED:
            return (
                False,
                (
                    "Denied: CRITICAL_BLOCK asset cannot be Approved directly. Resolve blockers or "
                    "submit an executive WAIVED_WITH_CONDITIONS decision."
                ),
            )
        if request.approver_role not in AUTHORIZED_WAIVER_ROLES:
            return (
                False,
                (
                    f"Denied: role '{request.approver_role}' cannot issue conditional waivers for "
                    "CRITICAL_BLOCK gates."
                ),
            )
        return (
            True,
            f"Conditional waiver logged by {request.approver_id} ({request.approver_role}).",
        )

    return (True, f"Gate approved by {request.approver_id} ({request.approver_role}).")
