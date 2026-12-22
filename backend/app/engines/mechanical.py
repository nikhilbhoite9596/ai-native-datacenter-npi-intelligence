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
    """Inputs for reference-validated pump-curve vs. system-resistance-curve intersection.

    Supports both quadratic curves (H0 - A*Q^2) and tabular OEM curves ([(Q_lpm, H_kpa), ...]),
    BEP + AOR envelopes, NPSH margins, fluid temperature/density/viscosity/glycol effects,
    VFD affinity-law speed scaling, and parallel/series multi-pump configurations.
    """

    model_config = ConfigDict(extra="forbid")

    equipment_id: str = Field("MECH-PMP-001", min_length=1)
    asset_id: str = Field("CDU-001", min_length=1)
    pump_shutoff_head_kpa: float | None = Field(None, gt=0.0, description="H0 (kPa) at Q=0.")
    pump_curve_coeff_a: float | None = Field(None, gt=0.0, description="A in H_pump(Q) = H0 - A*Q^2.")
    pump_curve_points: list[tuple[float, float]] | None = Field(
        None, description="Optional tabular pump curve [(Q_lpm, H_kpa), ...] strictly increasing Q, non-increasing H."
    )
    static_head_kpa: float = Field(0.0, ge=0.0, description="Static elevation head Hs (kPa).")
    component_loss_kpa: float = Field(0.0, ge=0.0, description="Fixed valve/HX/strainer loss (kPa).")
    system_resistance_coeff_k: float = Field(
        ..., gt=0.0, description="K in H_sys(Q) = Hs + C_loss + K*Q^2."
    )
    required_flow_lpm: float = Field(..., gt=0.0, description="Required flow Q_req (L/min).")
    bep_min_lpm: float = Field(..., gt=0.0, description="OEM BEP lower flow bound (L/min).")
    bep_max_lpm: float = Field(..., gt=0.0, description="OEM BEP upper flow bound (L/min).")
    aor_min_lpm: float | None = Field(None, gt=0.0, description="Allowable Operating Region min flow (L/min).")
    aor_max_lpm: float | None = Field(None, gt=0.0, description="Allowable Operating Region max flow (L/min).")
    npsh_available_m: float = Field(..., gt=0.0, description="Available NPSH (m).")
    npsh_required_m: float = Field(..., gt=0.0, description="Required NPSH (m).")
    fluid_temp_c: float = Field(27.5, ge=0.0, le=90.0)
    fluid_density_kg_per_l: float | None = Field(None, gt=0.5, le=1.5)
    fluid_viscosity_cp: float | None = Field(None, gt=0.1, le=50.0)
    glycol_pct: float = Field(0.0, ge=0.0, le=50.0, description="Glycol concentration (% vol).")
    glycol_adjusted_curve_provided: bool = False
    speed_ratio: float = Field(1.0, gt=0.2, le=1.25, description="VFD affinity ratio N/N_rated.")
    pump_count: int = Field(1, ge=1, le=6)
    arrangement: str = Field("SINGLE", pattern="^(SINGLE|PARALLEL|SERIES)$")
    residual_tolerance_kpa: float = Field(0.05, gt=0.0, le=5.0, description="Max allowable head residual (kPa).")
    synthetic_demo_curve: bool = True
    manufacturer_criteria_verified: bool = False
    measured_inputs: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    evidence_sha256s: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_curve_and_bounds(self) -> PumpOperatingPointInput:
        if self.bep_max_lpm < self.bep_min_lpm:
            raise ValueError("bep_max_lpm must be >= bep_min_lpm.")
        if self.aor_min_lpm is not None and self.aor_max_lpm is not None and self.aor_max_lpm < self.aor_min_lpm:
            raise ValueError("aor_max_lpm must be >= aor_min_lpm.")
        if self.pump_curve_points is not None:
            pts = self.pump_curve_points
            if len(pts) < 2:
                raise ValueError("pump_curve_points must contain at least 2 (Q, H) points.")
            for i, (q, h) in enumerate(pts):
                if q < 0 or h < 0:
                    raise ValueError("pump_curve_points flow and head values must be non-negative.")
                if i > 0:
                    prev_q, prev_h = pts[i - 1]
                    if q <= prev_q:
                        raise ValueError("pump_curve_points flow values must be strictly increasing.")
                    if h > prev_h:
                        raise ValueError("pump_curve_points head values must be non-increasing (valid pump curve).")
        elif self.pump_shutoff_head_kpa is None or self.pump_curve_coeff_a is None:
            raise ValueError("Provide either pump_curve_points or both pump_shutoff_head_kpa and pump_curve_coeff_a.")
        return self


def _interp_tabular(points: list[tuple[float, float]], q: float) -> float:
    for i in range(len(points) - 1):
        q0, h0 = points[i]
        q1, h1 = points[i + 1]
        if q0 <= q <= q1:
            t = (q - q0) / (q1 - q0)
            return h0 + t * (h1 - h0)
    raise ValueError(f"Flow {q:.2f} L/min is outside tabular curve bounds [{points[0][0]}, {points[-1][0]}].")


def _pump_head_at_q(inp: PumpOperatingPointInput, q_total: float) -> float:
    r = inp.speed_ratio
    q_single = q_total / inp.pump_count if inp.arrangement == "PARALLEL" else q_total
    q_base = q_single / r
    if inp.pump_curve_points is not None:
        h_base = _interp_tabular(inp.pump_curve_points, q_base)
    else:
        assert inp.pump_shutoff_head_kpa is not None and inp.pump_curve_coeff_a is not None
        h_base = inp.pump_shutoff_head_kpa - inp.pump_curve_coeff_a * (q_base * q_base)
    h_single = h_base * (r * r)
    return h_single * inp.pump_count if inp.arrangement == "SERIES" else h_single


def _system_head_at_q(inp: PumpOperatingPointInput, q_total: float) -> float:
    return inp.static_head_kpa + inp.component_loss_kpa + inp.system_resistance_coeff_k * (q_total * q_total)


def calculate_pump_operating_point(
    inp: PumpOperatingPointInput,
    evaluation_time: datetime | None = None,
) -> UnifiedEngineeringAssessment:
    """Solve pump-curve vs. system-curve intersection analytically (quadratic) or by bisection (tabular)."""
    from app.domain.engineering_contract import compute_input_snapshot_hash

    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    fixed_head = inp.static_head_kpa + inp.component_loss_kpa
    r = inp.speed_ratio
    n_p = inp.pump_count if inp.arrangement == "PARALLEL" else 1
    n_s = inp.pump_count if inp.arrangement == "SERIES" else 1

    intersection_count = 0
    method = "ANALYTICAL_QUADRATIC"
    iterations = 1
    residual_kpa = 0.0
    extrapolation_blocked = False
    q_op = 0.0
    h_op = 0.0

    if inp.pump_curve_points is None:
        assert inp.pump_shutoff_head_kpa is not None and inp.pump_curve_coeff_a is not None
        h0_eff = n_s * (r * r) * inp.pump_shutoff_head_kpa
        a_eff = n_s * (inp.pump_curve_coeff_a / (n_p * n_p))
        head_delta = h0_eff - fixed_head
        if head_delta > 0.0:
            q_op = math.sqrt(head_delta / (a_eff + inp.system_resistance_coeff_k))
            h_op = _system_head_at_q(inp, q_op)
            residual_kpa = abs(_pump_head_at_q(inp, q_op) - h_op)
            intersection_count = 1
        else:
            h_op = h0_eff
    else:
        method = "PIECEWISE_LINEAR_BISECTION"
        q_min_bound = inp.pump_curve_points[0][0] * r * n_p
        q_max_bound = inp.pump_curve_points[-1][0] * r * n_p
        f_lo = _pump_head_at_q(inp, q_min_bound) - _system_head_at_q(inp, q_min_bound)
        f_hi = _pump_head_at_q(inp, q_max_bound) - _system_head_at_q(inp, q_max_bound)
        if f_lo >= 0.0 and f_hi <= 0.0:
            lo, hi = q_min_bound, q_max_bound
            for it in range(1, 65):
                iterations = it
                mid = 0.5 * (lo + hi)
                f_mid = _pump_head_at_q(inp, mid) - _system_head_at_q(inp, mid)
                residual_kpa = abs(f_mid)
                if residual_kpa <= 1e-4:
                    q_op = mid
                    break
                if f_mid > 0.0:
                    lo = mid
                else:
                    hi = mid
                q_op = mid
            h_op = _system_head_at_q(inp, q_op)
            intersection_count = 1
        elif f_hi > 0.0:
            extrapolation_blocked = True

    intersection_valid = (
        intersection_count == 1
        and not extrapolation_blocked
        and residual_kpa <= inp.residual_tolerance_kpa
    )
    converged = intersection_valid
    npsh_margin_m = inp.npsh_available_m - inp.npsh_required_m
    flow_ok = intersection_valid and q_op >= inp.required_flow_lpm
    bep_ok = intersection_valid and (inp.bep_min_lpm <= q_op <= inp.bep_max_lpm)
    aor_min = inp.aor_min_lpm if inp.aor_min_lpm is not None else inp.bep_min_lpm * 0.85
    aor_max = inp.aor_max_lpm if inp.aor_max_lpm is not None else inp.bep_max_lpm * 1.15
    aor_ok = intersection_valid and (aor_min <= q_op <= aor_max)
    npsh_ok = npsh_margin_m >= 0.5
    glycol_ok = inp.glycol_pct == 0.0 or inp.glycol_adjusted_curve_provided

    checks: list[CalculationCheckRecord] = [
        CalculationCheckRecord(
            check_name="PUMP_SYSTEM_CURVE_INTERSECTION",
            equation="H_pump(Q; N, config) = H_static + C_loss + K * Q^2",
            calculated_value=round(q_op, 2),
            limit_value=round(inp.required_flow_lpm, 2),
            unit="L/min",
            passed=flow_ok,
            classification="SYNTHETIC_DC001_SPEC" if inp.synthetic_demo_curve else "OEM_CURVE",
            assumptions=[
                f"Method: {method} ({iterations} iter, residual {residual_kpa:.4f} kPa).",
                f"Config: {inp.pump_count}x {inp.arrangement} @ speed_ratio={inp.speed_ratio:.2f}.",
                "Extrapolation beyond tabular curve bounds is strictly blocked.",
            ],
            notes=(
                "Unsupported extrapolation beyond tabular curve range."
                if extrapolation_blocked
                else (
                    "No valid intersection between pump curve and system resistance curve."
                    if not intersection_valid
                    else f"Operating point: {q_op:.2f} L/min @ {h_op:.2f} kPa (req >= {inp.required_flow_lpm:.1f} L/min)."
                )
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
            assumptions=[f"BEP [{inp.bep_min_lpm:.1f}, {inp.bep_max_lpm:.1f}]; AOR [{aor_min:.1f}, {aor_max:.1f}] ({'OK' if aor_ok else 'OUT'})."],
            notes="Inside OEM BEP envelope." if bep_ok else f"{q_op:.1f} L/min outside BEP window.",
        ),
        CalculationCheckRecord(
            check_name="NPSH_CAVITATION_MARGIN",
            equation="NPSHa - NPSHr >= 0.5 m",
            calculated_value=round(npsh_margin_m, 2),
            limit_value=0.5,
            unit="m",
            passed=npsh_ok,
            classification="INDUSTRY_FRAMEWORK_GUIDANCE",
            assumptions=["Minimum 0.5 m cavitation safety margin applied."],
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
                f"Fluid T={inp.fluid_temp_c:.1f} degC; density={inp.fluid_density_kg_per_l or 'assumed pure water'}; viscosity={inp.fluid_viscosity_cp or 'assumed water'} cP."
            ],
            notes=(
                "Pure-water curve applicable (0% glycol)."
                if inp.glycol_pct == 0.0
                else (
                    f"Glycol-adjusted OEM curve supplied for {inp.glycol_pct:.1f}% glycol."
                    if inp.glycol_adjusted_curve_provided
                    else f"WARNING: {inp.glycol_pct:.1f}% glycol without viscosity/density-adjusted OEM pump curve."
                )
            ),
        ),
    ]

    missing: list[str] = []
    if not glycol_ok:
        missing.append(f"OEM viscosity/density-adjusted pump curve required for {inp.glycol_pct:.1f}% glycol.")
    if inp.synthetic_demo_curve and not inp.manufacturer_criteria_verified:
        missing.append("Synthetic demo curve active — certified OEM curve & criteria required prior to approval.")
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
        fmt_ok = bool(_SHA256_HEX_RE.match(digest))
        evd_refs.append(
            EvidenceDigestRef(
                evidence_id=eid,
                sha256=digest,
                verified=False,
                integrity_status="UNVERIFIED" if fmt_ok else "INVALID_FORMAT",
                spec_revision="CURVE-OEM" if not inp.synthetic_demo_curve else "SYNTHETIC-DEMO",
            )
        )

    math_ok = all(c.passed for c in checks)
    req_ok = math_ok and (not inp.synthetic_demo_curve or inp.manufacturer_criteria_verified)
    inp_dump = inp.model_dump(mode="json")

    return UnifiedEngineeringAssessment(
        assessment_id=f"UEA-PUMP-{inp.equipment_id}",
        domain="MECHANICAL",
        asset_id=inp.equipment_id,
        status="EVALUATED" if (math_ok and converged) else "FAILED",
        requirement_revision="REV-3.0",
        input_snapshot_hash=compute_input_snapshot_hash(inp_dump),
        evaluation_timestamp=eval_time,
        evaluated_at=eval_time,
        inputs=inp_dump,
        applicable_requirements=[
            ApplicableRequirementRef(
                requirement_id="CDU-R-001",
                title="CDU Secondary Loop Hydraulic Operating Point & Supply Envelope",
                required_spec_revision="REV-3.0",
                acceptance_criteria={
                    "required_flow_lpm": inp.required_flow_lpm,
                    "bep_window_lpm": [inp.bep_min_lpm, inp.bep_max_lpm],
                    "aor_window_lpm": [round(aor_min, 1), round(aor_max, 1)],
                    "min_npsh_margin_m": 0.5,
                    "synthetic_demo_curve": inp.synthetic_demo_curve,
                },
            )
        ],
        calculations=CalculationMetadata(
            equations=[c.equation for c in checks],
            assumptions=[
                f"Solver: {method} | iterations={iterations} | residual={residual_kpa:.4f} kPa | intersections={intersection_count}.",
                "SYNTHETIC DEMO CURVE — NOT FOR CONSTRUCTION." if inp.synthetic_demo_curve else "OEM-supplied pump curve.",
            ],
        ),
        results={
            "operating_flow_lpm": QuantityValue(value=round(q_op, 2), unit="L/min"),
            "operating_head_kpa": QuantityValue(value=round(h_op, 2), unit="kPa"),
            "flow_margin_lpm": QuantityValue(value=round(q_op - inp.required_flow_lpm, 2), unit="L/min"),
            "npsh_margin_m": QuantityValue(value=round(npsh_margin_m, 2), unit="m"),
            "within_bep": QuantityValue(value=bep_ok, unit="bool"),
            "within_aor": QuantityValue(value=aor_ok, unit="bool"),
            "glycol_pct": QuantityValue(value=round(inp.glycol_pct, 1), unit="% vol"),
            "solver_method": QuantityValue(value=method, unit="method"),
            "iterations": QuantityValue(value=iterations, unit="count"),
            "residual_kpa": QuantityValue(value=round(residual_kpa, 5), unit="kPa"),
            "residual_tolerance_kpa": QuantityValue(value=inp.residual_tolerance_kpa, unit="kPa"),
            "converged": QuantityValue(value=converged, unit="bool"),
            "curve_classification": QuantityValue(value="SYNTHETIC_DEMO" if inp.synthetic_demo_curve else "OEM_CURVE", unit="label"),
            "synthetic_demo_curve": QuantityValue(value=inp.synthetic_demo_curve, unit="bool"),
        },
        validation_checks=checks,
        missing_information=missing,
        findings=findings,
        supporting_evidence=evd_refs,
        human_approval=HumanApprovalStatus(
            calculation_mathematically_acceptable=math_ok,
            requirement_compliant=req_ok,
            evidence_verified=False,
            engineering_reviewed=False,
            human_approved=False,
            engineering_approved=False,
            required_approver_role="COMMISSIONING_LEAD",
            rationale=(
                "Mathematical intersection passed; human approval & OEM curve verification REQUIRED."
                if math_ok
                else "One or more hydraulic/BEP/NPSH/glycol/curve-bound checks failed."
            ),
        ),
    )
