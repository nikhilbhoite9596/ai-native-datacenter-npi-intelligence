"""Hard-coded governance invariants for DataCenter IQ readiness gates."""

from __future__ import annotations

from typing import Optional

from core.schemas import Approval, ApprovalDecision, Finding, GateStatus, ReadinessReport

AUTHORIZED_GATE_ROLES: frozenset[str] = frozenset(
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

MISSING_EVIDENCE_CODES: frozenset[str] = frozenset({"REQUIRED_TEST_EVIDENCE_MISSING"})


class GovernanceViolationError(ValueError):
    """Raised when an internal finding or transition violates a hard governance invariant."""


def verify_finding_provenance(finding: Finding) -> None:
    """Ensure every finding satisfies strict provenance and missing-evidence rules."""
    if not finding.advisory_only:
        raise GovernanceViolationError(
            f"Finding {finding.finding_id} must be advisory_only=True."
        )

    if finding.finding_code in MISSING_EVIDENCE_CODES:
        if finding.gate_status != GateStatus.CRITICAL_BLOCK:
            raise GovernanceViolationError(
                f"Missing evidence finding {finding.finding_id} must trigger CRITICAL_BLOCK."
            )
        return

    if not finding.evidence_refs or len(finding.evidence_refs) != len(finding.evidence_hashes):
        raise GovernanceViolationError(
            f"Finding {finding.finding_id} ({finding.finding_code}) must include matching "
            "evidence_refs and evidence_hashes."
        )


def evaluate_gate_transition(
    report: ReadinessReport,
    approval: Optional[Approval],
) -> tuple[bool, str]:
    """Determine whether a controlled commissioning gate transition is permitted.

    Returns (allowed, reason). Never permits autonomous transitions without an
    authenticated human Approval from an authorized role.
    """
    if approval is None:
        return (
            False,
            "Transition denied: human approval record is required for all controlled gates.",
        )

    if approval.asset_id != report.asset_id:
        return (
            False,
            f"Transition denied: approval asset ({approval.asset_id}) does not match "
            f"report asset ({report.asset_id}).",
        )

    if approval.approver_role not in AUTHORIZED_GATE_ROLES:
        return (
            False,
            f"Transition denied: role '{approval.approver_role}' is not authorized to approve "
            "commissioning gates.",
        )

    if approval.decision == ApprovalDecision.REJECTED:
        return (
            False,
            f"Transition rejected by {approval.approver_id} ({approval.approver_role}).",
        )

    if report.overall_gate_status == GateStatus.CRITICAL_BLOCK:
        if approval.decision == ApprovalDecision.APPROVED:
            return (
                False,
                "Transition denied: CRITICAL_BLOCK cannot be Approved directly; resolve blocking "
                "findings or issue an executive WAIVED_WITH_CONDITIONS record.",
            )
        if approval.decision == ApprovalDecision.WAIVED_WITH_CONDITIONS:
            if approval.approver_role not in AUTHORIZED_WAIVER_ROLES:
                return (
                    False,
                    f"Transition denied: role '{approval.approver_role}' cannot issue conditional "
                    "waivers for CRITICAL_BLOCK gates.",
                )
            return (
                True,
                f"Conditional waiver granted by {approval.approver_id} ({approval.approver_role}); "
                "logged for audit.",
            )

    return (
        True,
        f"Gate transition approved by {approval.approver_id} ({approval.approver_role}).",
    )
