"""v1.2 Mechanical Systems Engineering Module.

Covers mechanical equipment registry (pumps, piping, valves, heat exchangers, CDU installs),
installation inspection status, hydrostatic/pneumatic pressure testing, flushing/cleaning records,
vibration assessment (mm/s RMS vs. synthetic ISO-style project limit), and SHA-256 evidence links.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import GateStatus, VerificationStatus
from app.schemas.contracts import ProjectCreate

_SHA256_HEX_RE = re.compile(r"^[a-f0-9]{64}$")


class MechanicalEquipmentRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    equipment_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    equipment_type: str = Field(..., pattern="^(PUMP|PIPING|VALVE|HEAT_EXCHANGER|CDU_INSTALL)$")
    description: str = Field(..., min_length=1)
    installation_inspection_status: VerificationStatus = VerificationStatus.PENDING
    pressure_test_medium: str | None = Field(None, pattern="^(HYDROSTATIC|PNEUMATIC)$")
    pressure_test_passed: bool | None = None
    pressure_test_kpa: float | None = Field(None, ge=0.0)
    flushing_cleaning_status: VerificationStatus = VerificationStatus.PENDING
    vibration_rms_mm_s: float | None = Field(None, ge=0.0)
    vibration_limit_mm_s: float = Field(2.8, gt=0.0, description="Synthetic ISO-style project limit.")
    evidence_ids: list[str] = Field(default_factory=list)
    evidence_sha256s: list[str] = Field(default_factory=list)


class MechanicalEquipmentEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    equipment_id: str
    asset_id: str
    equipment_type: str
    description: str
    installation_inspection_status: VerificationStatus
    pressure_test_status: VerificationStatus
    flushing_cleaning_status: VerificationStatus
    vibration_status: VerificationStatus
    vibration_rms_mm_s: float | None
    vibration_limit_mm_s: float
    evidence_verified_count: int
    blocking_reasons: list[str]
    gate_status: GateStatus


class MechanicalOverview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    evaluated_at: datetime
    equipment_count: int
    equipment_blocked: int
    overall_gate_status: GateStatus
    equipment: list[MechanicalEquipmentEvaluation]
    advisory_only: bool = True


def evaluate_mechanical_systems(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
) -> MechanicalOverview:
    """Deterministically evaluate mechanical equipment records with SHA-256 evidence parity."""
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    evd_hashes = {e.evidence_id: e.sha256 for e in project.evidence}
    evals: list[MechanicalEquipmentEvaluation] = []
    blocked_cnt = 0

    for raw in project.mechanical_equipment:
        rec = MechanicalEquipmentRecord.model_validate(raw)
        reasons: list[str] = []

        if rec.installation_inspection_status != VerificationStatus.VERIFIED:
            reasons.append(
                f"Installation inspection is {rec.installation_inspection_status.value}."
            )

        if rec.pressure_test_passed is True:
            p_status = VerificationStatus.VERIFIED
        elif rec.pressure_test_passed is False:
            p_status = VerificationStatus.FAILED
            reasons.append(f"{rec.pressure_test_medium or 'Pressure'} test failed.")
        elif rec.equipment_type in ("PIPING", "VALVE", "HEAT_EXCHANGER", "CDU_INSTALL"):
            p_status = VerificationStatus.BLOCKED
            reasons.append("Mandatory pressure test record missing.")
        else:
            p_status = VerificationStatus.NOT_APPLICABLE

        if rec.flushing_cleaning_status == VerificationStatus.FAILED:
            reasons.append("Flushing/cleaning cleanliness criteria failed.")
        elif rec.flushing_cleaning_status not in (
            VerificationStatus.VERIFIED,
            VerificationStatus.NOT_APPLICABLE,
        ):
            reasons.append(
                f"Flushing/cleaning status is {rec.flushing_cleaning_status.value}."
            )

        if rec.vibration_rms_mm_s is None:
            v_status = (
                VerificationStatus.BLOCKED
                if rec.equipment_type in ("PUMP", "CDU_INSTALL")
                else VerificationStatus.NOT_APPLICABLE
            )
            if v_status == VerificationStatus.BLOCKED:
                reasons.append("Vibration RMS baseline missing for rotating equipment.")
        elif rec.vibration_rms_mm_s <= rec.vibration_limit_mm_s:
            v_status = VerificationStatus.VERIFIED
        else:
            v_status = VerificationStatus.FAILED
            reasons.append(
                f"Vibration {rec.vibration_rms_mm_s:.2f} mm/s RMS exceeds synthetic project limit "
                f"{rec.vibration_limit_mm_s:.2f} mm/s."
            )

        verified_evd = 0
        if not rec.evidence_ids:
            reasons.append("No SHA-256 evidence artifact linked.")
        elif len(rec.evidence_ids) != len(rec.evidence_sha256s):
            reasons.append(
                f"Evidence ID count ({len(rec.evidence_ids)}) does not match "
                f"SHA-256 hash count ({len(rec.evidence_sha256s)})."
            )
        else:
            for eid, provided_hash in zip(rec.evidence_ids, rec.evidence_sha256s, strict=True):
                expected_hash = evd_hashes.get(eid)
                if not _SHA256_HEX_RE.match(provided_hash or ""):
                    reasons.append(
                        f"Malformed SHA-256 hash for evidence '{eid}' (must be 64 lowercase hex chars)."
                    )
                elif expected_hash is None:
                    reasons.append(f"Referenced evidence '{eid}' not found in project registry.")
                elif provided_hash != expected_hash:
                    reasons.append(f"SHA-256 mismatch for evidence '{eid}'.")
                else:
                    verified_evd += 1

        gate = (
            GateStatus.CRITICAL_BLOCK
            if reasons
            else GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL
        )
        if gate == GateStatus.CRITICAL_BLOCK:
            blocked_cnt += 1

        evals.append(
            MechanicalEquipmentEvaluation(
                equipment_id=rec.equipment_id,
                asset_id=rec.asset_id,
                equipment_type=rec.equipment_type,
                description=rec.description,
                installation_inspection_status=rec.installation_inspection_status,
                pressure_test_status=p_status,
                flushing_cleaning_status=rec.flushing_cleaning_status,
                vibration_status=v_status,
                vibration_rms_mm_s=rec.vibration_rms_mm_s,
                vibration_limit_mm_s=rec.vibration_limit_mm_s,
                evidence_verified_count=verified_evd,
                blocking_reasons=reasons,
                gate_status=gate,
            )
        )

    overall = (
        GateStatus.CRITICAL_BLOCK
        if blocked_cnt > 0 or not evals
        else GateStatus.ELIGIBLE_FOR_HUMAN_APPROVAL
    )
    return MechanicalOverview(
        project_id=project.project_id,
        evaluated_at=eval_time,
        equipment_count=len(evals),
        equipment_blocked=blocked_cnt,
        overall_gate_status=overall,
        equipment=evals,
        advisory_only=True,
    )
