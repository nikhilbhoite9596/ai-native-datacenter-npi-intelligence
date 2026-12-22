"""v1.2 Mechanical Systems Engineering Module.

Covers mechanical equipment registry (pumps, piping, valves, heat exchangers, CDU installs),
installation inspection status, hydrostatic/pneumatic pressure testing, flushing/cleaning records,
vibration assessment (mm/s RMS vs. synthetic ISO-style project limit), and SHA-256 evidence links.
"""

from __future__ import annotations

import math
import re
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.engineering_contract import (
    ApplicableRequirementRef,
    AssessmentFinding,
    CalculationMetadata,
    EvidenceDigestRef,
    HumanApprovalStatus,
    QuantityValue,
    UnifiedEngineeringAssessment,
)
from app.domain.enums import GateStatus, Severity, VerificationStatus
from app.engines.electrical import CalculationCheckRecord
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


# ============================================================================
# v1.5.0 PUMP-CURVE VS. SYSTEM-RESISTANCE-CURVE OPERATING POINT SOLVER
# ============================================================================


class PumpOperatingPointInput(BaseModel):
    """Inputs for quadratic pump-curve vs. system-resistance-curve intersection."""

    model_config = ConfigDict(extra="forbid")

    equipment_id: str = Field("MECH-PMP-001", min_length=1)
    asset_id: str = Field("CDU-001", min_length=1)
    pump_shutoff_head_kpa: float = Field(..., gt=0.0, description="H0 (kPa) at Q=0.")
    pump_curve_coeff_a: float = Field(..., gt=0.0, description="A in H_pump(Q) = H0 - A*Q^2.")
    static_head_kpa: float = Field(0.0, ge=0.0, description="Static elevation head Hs (kPa).")
    system_resistance_coeff_k: float = Field(
        ..., gt=0.0, description="K in H_sys(Q) = Hs + K*Q^2."
    )
    required_flow_lpm: float = Field(..., gt=0.0, description="Required flow Q_req (L/min).")
    bep_min_lpm: float = Field(..., gt=0.0, description="OEM BEP lower flow bound (L/min).")
    bep_max_lpm: float = Field(..., gt=0.0, description="OEM BEP upper flow bound (L/min).")
    npsh_available_m: float = Field(..., gt=0.0, description="Available NPSH (m).")
    npsh_required_m: float = Field(..., gt=0.0, description="Required NPSH (m).")
    glycol_pct: float = Field(0.0, ge=0.0, le=50.0, description="Glycol concentration (% vol).")
    glycol_adjusted_curve_provided: bool = False
    evidence_ids: list[str] = Field(default_factory=list)
    evidence_sha256s: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_bep_bounds(self) -> PumpOperatingPointInput:
        if self.bep_max_lpm < self.bep_min_lpm:
            raise ValueError("bep_max_lpm must be >= bep_min_lpm.")
        return self


def calculate_pump_operating_point(
    inp: PumpOperatingPointInput,
    evaluation_time: datetime | None = None,
) -> UnifiedEngineeringAssessment:
    """Analytically solve Q_op = sqrt((H0 - Hs) / (A + K)) and return unified 9-part contract."""
    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    head_delta = inp.pump_shutoff_head_kpa - inp.static_head_kpa
    denom = inp.pump_curve_coeff_a + inp.system_resistance_coeff_k

    intersection_valid = head_delta > 0.0
    if intersection_valid:
        q_op = math.sqrt(head_delta / denom)
        h_op = inp.static_head_kpa + inp.system_resistance_coeff_k * (q_op * q_op)
    else:
        q_op = 0.0
        h_op = inp.pump_shutoff_head_kpa

    npsh_margin_m = inp.npsh_available_m - inp.npsh_required_m
    flow_ok = intersection_valid and q_op >= inp.required_flow_lpm
    bep_ok = intersection_valid and (inp.bep_min_lpm <= q_op <= inp.bep_max_lpm)
    npsh_ok = npsh_margin_m >= 0.5
    glycol_ok = inp.glycol_pct == 0.0 or inp.glycol_adjusted_curve_provided

    checks: list[CalculationCheckRecord] = [
        CalculationCheckRecord(
            check_name="PUMP_SYSTEM_CURVE_INTERSECTION",
            equation="Q_op = sqrt((H0 - Hs) / (A + K)); H_op = Hs + K * Q_op^2",
            calculated_value=round(q_op, 2),
            limit_value=round(inp.required_flow_lpm, 2),
            unit="L/min",
            passed=flow_ok,
            classification="SYNTHETIC_DC001_SPEC",
            assumptions=[
                "Quadratic pump curve H_pump(Q) = H0 - A*Q^2 and system curve H_sys(Q) = Hs + K*Q^2.",
                "Constant-speed single-pump intersection; verify VFD affinity laws separately.",
            ],
            notes=(
                "Pump shutoff head cannot overcome static head (H0 <= Hs)."
                if not intersection_valid
                else f"Operating point: {q_op:.1f} L/min @ {h_op:.1f} kPa (req >= {inp.required_flow_lpm:.1f} L/min)."
            ),
        ),
        CalculationCheckRecord(
            check_name="PUMP_WITHIN_BEP_ENVELOPE",
            equation="bep_min_lpm <= Q_op <= bep_max_lpm",
            calculated_value=round(q_op, 2),
            limit_value=f"[{inp.bep_min_lpm:.1f}, {inp.bep_max_lpm:.1f}]",
            unit="L/min",
            passed=bep_ok,
            classification="INDUSTRY_FRAMEWORK_GUIDANCE",
            assumptions=["Manufacturer Best Efficiency Point (BEP) operating window."],
            notes=(
                "Operating point inside OEM BEP envelope."
                if bep_ok
                else f"Operating point {q_op:.1f} L/min outside BEP window [{inp.bep_min_lpm:.1f}, {inp.bep_max_lpm:.1f}] L/min."
            ),
        ),
        CalculationCheckRecord(
            check_name="NPSH_CAVITATION_MARGIN",
            equation="NPSHa - NPSHr >= 0.5 m",
            calculated_value=round(npsh_margin_m, 2),
            limit_value=0.5,
            unit="m",
            passed=npsh_ok,
            classification="INDUSTRY_FRAMEWORK_GUIDANCE",
            assumptions=["Minimum 0.5 m cavitation safety margin applied to suction line."],
            notes=f"NPSHa={inp.npsh_available_m:.2f} m, NPSHr={inp.npsh_required_m:.2f} m.",
        ),
        CalculationCheckRecord(
            check_name="GLYCOL_CURVE_DERATING",
            equation="glycol_pct == 0 OR glycol_adjusted_curve_provided == True",
            calculated_value=round(inp.glycol_pct, 1),
            limit_value="0% or adjusted curve",
            unit="% vol",
            passed=glycol_ok,
            classification="INDUSTRY_FRAMEWORK_GUIDANCE",
            assumptions=[
                "Glycol increases fluid viscosity and density, reducing pump head/flow and efficiency vs. pure water."
            ],
            notes=(
                "Pure-water curve applicable (0% glycol)."
                if inp.glycol_pct == 0.0
                else (
                    f"Glycol-adjusted OEM curve supplied for {inp.glycol_pct:.1f}% glycol."
                    if inp.glycol_adjusted_curve_provided
                    else f"WARNING: {inp.glycol_pct:.1f}% glycol specified without viscosity/density-adjusted OEM pump curve."
                )
            ),
        ),
    ]

    missing: list[str] = []
    if not glycol_ok:
        missing.append(
            f"OEM viscosity/density-adjusted pump curve required for {inp.glycol_pct:.1f}% glycol."
        )
    if not inp.evidence_ids:
        missing.append("No SHA-256 OEM pump curve or certified test report linked.")

    findings = [
        AssessmentFinding(
            finding_code=c.check_name,
            severity=Severity.CRITICAL if c.check_name != "PUMP_WITHIN_BEP_ENVELOPE" else Severity.MAJOR,
            summary=c.notes,
            gate_status=GateStatus.CRITICAL_BLOCK,
        )
        for c in checks
        if not c.passed
    ]

    evd_refs: list[EvidenceDigestRef] = []
    for idx, eid in enumerate(inp.evidence_ids):
        digest = inp.evidence_sha256s[idx] if idx < len(inp.evidence_sha256s) else ""
        evd_refs.append(
            EvidenceDigestRef(
                evidence_id=eid,
                sha256=digest,
                verified=bool(_SHA256_HEX_RE.match(digest)),
                spec_revision="CURVE-OEM",
            )
        )

    math_ok = all(c.passed for c in checks)
    return UnifiedEngineeringAssessment(
        assessment_id=f"UEA-PUMP-{inp.equipment_id}",
        domain="MECHANICAL",
        asset_id=inp.equipment_id,
        evaluated_at=eval_time,
        inputs=inp.model_dump(mode="json"),
        applicable_requirements=[
            ApplicableRequirementRef(
                requirement_id="CDU-R-001",
                title="CDU Secondary Loop Hydraulic Operating Point & Supply Envelope",
                required_spec_revision="REV-3.0",
                acceptance_criteria={
                    "required_flow_lpm": inp.required_flow_lpm,
                    "bep_window_lpm": [inp.bep_min_lpm, inp.bep_max_lpm],
                    "min_npsh_margin_m": 0.5,
                },
            )
        ],
        calculations=CalculationMetadata(
            equations=[c.equation for c in checks],
            assumptions=[
                "H_pump(Q) = H0 - A*Q^2 intersected analytically with H_sys(Q) = Hs + K*Q^2.",
                "Single constant-speed pump curve; verify parallel operation & VFD curves in final design.",
            ],
        ),
        results={
            "operating_flow_lpm": QuantityValue(value=round(q_op, 2), unit="L/min"),
            "operating_head_kpa": QuantityValue(value=round(h_op, 2), unit="kPa"),
            "flow_margin_lpm": QuantityValue(value=round(q_op - inp.required_flow_lpm, 2), unit="L/min"),
            "npsh_margin_m": QuantityValue(value=round(npsh_margin_m, 2), unit="m"),
            "within_bep": QuantityValue(value=bep_ok, unit="bool"),
            "glycol_pct": QuantityValue(value=round(inp.glycol_pct, 1), unit="% vol"),
        },
        validation_checks=checks,
        missing_information=missing,
        findings=findings,
        supporting_evidence=evd_refs,
        human_approval=HumanApprovalStatus(
            calculation_mathematically_acceptable=math_ok,
            engineering_approved=False,
            required_approver_role="COMMISSIONING_LEAD",
            rationale=(
                "Mathematical intersection passed all checks; human engineering approval remains REQUIRED."
                if math_ok
                else "One or more hydraulic/BEP/NPSH/glycol checks failed; engineering approval BLOCKED."
            ),
        ),
    )
