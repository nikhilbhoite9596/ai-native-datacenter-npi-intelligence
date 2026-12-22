"""v1.5.0 Unified 9-Part Engineering Assessment Contract.

Standardizes deterministic engineering outputs across Electrical, Mechanical, and
Thermal domains while preserving a hard separation between mathematical validity
(`calculation_mathematically_acceptable`) and human sign-off (`engineering_approved=False`).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import ActionStatus, GateStatus, Severity, VerificationStatus
from app.engines.electrical import (
    CalculationCheckRecord,
    ValidatedElectricalCalcInput,
    calculate_validated_electrical,
)
from app.engines.thermal import ValidatedThermalCalcInput, calculate_validated_thermal
from app.schemas.contracts import ProjectCreate

ENGINE_VERSION_V1_5 = "1.5.0-unified"
PROVENANCE_V1_5 = "deterministic-backend-v1.5"


class ApplicableRequirementRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    title: str
    required_spec_revision: str
    acceptance_criteria: dict[str, Any] = Field(default_factory=dict)


class CalculationMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    engine_version: str = ENGINE_VERSION_V1_5
    calculation_provenance: str = PROVENANCE_V1_5
    equations: list[str]
    assumptions: list[str] = Field(default_factory=list)


class QuantityValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float | str | bool | None
    unit: str


class AssessmentFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_code: str
    severity: Severity
    summary: str
    gate_status: GateStatus


class EvidenceDigestRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    sha256: str
    verified: bool
    spec_revision: str


class HumanApprovalStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculation_mathematically_acceptable: bool
    engineering_approved: bool = False
    required_approver_role: str
    advisory_only: bool = True
    rationale: str


class UnifiedEngineeringAssessment(BaseModel):
    """Canonical 9-part engineering assessment shared across Electrical, Mechanical, Thermal."""

    model_config = ConfigDict(extra="forbid")

    assessment_id: str
    domain: str = Field(..., pattern="^(ELECTRICAL|MECHANICAL|THERMAL)$")
    asset_id: str
    evaluated_at: datetime
    # 9 explicit standardized fields:
    inputs: dict[str, Any]
    applicable_requirements: list[ApplicableRequirementRef]
    calculations: CalculationMetadata
    results: dict[str, QuantityValue]
    validation_checks: list[CalculationCheckRecord]
    missing_information: list[str]
    findings: list[AssessmentFinding]
    supporting_evidence: list[EvidenceDigestRef]
    human_approval: HumanApprovalStatus


class ProjectEngineeringAssessmentsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    engine_version: str = ENGINE_VERSION_V1_5
    evaluated_at: datetime
    assessment_count: int
    mathematically_acceptable_count: int
    engineering_approved_count: int = 0
    assessments: list[UnifiedEngineeringAssessment]
    advisory_only: bool = True


def _evd_refs_for_asset(project: ProjectCreate, asset_id: str) -> list[EvidenceDigestRef]:
    return [
        EvidenceDigestRef(
            evidence_id=e.evidence_id,
            sha256=e.sha256,
            verified=e.is_complete and len(e.sha256) == 64,
            spec_revision=e.spec_revision,
        )
        for e in project.evidence
        if e.asset_id == asset_id
    ]


def _req_refs_for_asset(project: ProjectCreate, asset_id: str) -> list[ApplicableRequirementRef]:
    return [
        ApplicableRequirementRef(
            requirement_id=r.requirement_id,
            title=r.title,
            required_spec_revision=r.required_spec_revision,
            acceptance_criteria={k: v.model_dump() for k, v in r.acceptance_limits.items()},
        )
        for r in project.requirements
        if r.asset_id == asset_id
    ]


def build_project_engineering_assessments(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
) -> ProjectEngineeringAssessmentsResponse:
    """Build unified 9-part engineering assessments for DC-001 Electrical, Thermal, Mechanical."""
    from app.engines.mechanical import evaluate_mechanical_systems

    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    assessments: list[UnifiedEngineeringAssessment] = []

    # 1) Electrical: SWG-001
    swg_meas_headroom = 11.2
    for e in project.evidence:
        if e.asset_id == "SWG-001":
            for m in e.measurements:
                if m.parameter == "n_plus_1_headroom_pct":
                    swg_meas_headroom = m.value
    # Derive equivalent load matching measured headroom on a 5x500kW (N+1 = 2000kW) bus
    swg_req_kw = round(2000.0 * (1.0 - swg_meas_headroom / 100.0), 1)
    swg_inp = ValidatedElectricalCalcInput(
        asset_id="SWG-001",
        total_modules=5,
        module_capacity_kw=500.0,
        required_capacity_kw=swg_req_kw,
        pcc_location="MV-BUS-A",
        voltage_class="1kV-69kV",
        isc_il_ratio=30.0,
        voltage_thd_pct=2.0,
        current_tdd_pct=3.5,
        available_fault_current_ka=70.0,
        switchgear_aic_rating_ka=100.0,
        busbar_rated_amps=2000.0,
        ambient_temp_c=40.0,
    )
    swg_res = calculate_validated_electrical(swg_inp)
    swg_missing = [
        "Verified short-time withstand study (IEEE/IEC).",
        "Verified peak withstand study.",
        "Verified protective device coordination study.",
        "Verified NFPA 70E arc-flash study.",
    ]
    swg_findings = [
        AssessmentFinding(
            finding_code=c.check_name,
            severity=Severity.CRITICAL,
            summary=f"{c.check_name}: {c.calculated_value} {c.unit} vs limit {c.limit_value} {c.unit} ({c.notes})",
            gate_status=GateStatus.CRITICAL_BLOCK,
        )
        for c in swg_res.checks
        if not c.passed
    ]
    assessments.append(
        UnifiedEngineeringAssessment(
            assessment_id="UEA-SWG-001",
            domain="ELECTRICAL",
            asset_id="SWG-001",
            evaluated_at=eval_time,
            inputs=swg_inp.model_dump(mode="json"),
            applicable_requirements=_req_refs_for_asset(project, "SWG-001"),
            calculations=CalculationMetadata(
                equations=[c.equation for c in swg_res.checks],
                assumptions=[
                    "N+1 switchgear bus modeled with 5x500 kW equivalent feeder allocation.",
                    "4 fault/coordination/arc-flash studies default to unverified (fail-closed).",
                ],
            ),
            results={
                "remaining_margin_pct": QuantityValue(value=swg_res.remaining_margin_pct, unit="%"),
                "loading_pct": QuantityValue(value=swg_res.loading_pct, unit="%"),
                "apparent_power_kva": QuantityValue(value=swg_res.apparent_power_kva, unit="kVA"),
                "line_current_amps": QuantityValue(value=swg_res.line_current_amps, unit="A"),
                "derated_busbar_amps": QuantityValue(value=swg_res.derated_busbar_amps, unit="A"),
                "fault_reserve_margin_pct": QuantityValue(value=swg_res.fault_reserve_margin_pct, unit="%"),
            },
            validation_checks=swg_res.checks,
            missing_information=swg_missing,
            findings=swg_findings,
            supporting_evidence=_evd_refs_for_asset(project, "SWG-001"),
            human_approval=HumanApprovalStatus(
                calculation_mathematically_acceptable=swg_res.status == "VERIFIED",
                engineering_approved=False,
                required_approver_role="ELECTRICAL_PE",
                rationale=(
                    "Advisory assessment only; requires licensed Electrical PE review "
                    "and completed short-circuit/coordination/arc-flash studies."
                ),
            ),
        )
    )

    # 2) Electrical: UPS-001
    ups_evd_ids = {e.requirement_id: e for e in project.evidence if e.asset_id == "UPS-001"}
    ups_open_def = [
        d.deficiency_id
        for d in project.deficiencies
        if d.asset_id == "UPS-001" and d.status != ActionStatus.CLOSED
    ]
    ups_inp = ValidatedElectricalCalcInput(
        asset_id="UPS-001",
        total_modules=6,
        module_capacity_kw=500.0,
        required_capacity_kw=2000.0,
        pcc_location="UPS-TRAIN-A-BUS",
        voltage_class="<=1kV",
        isc_il_ratio=25.0,
        voltage_thd_pct=1.8,
        current_tdd_pct=3.2,
        available_fault_current_ka=45.0,
        switchgear_aic_rating_ka=65.0,
        busbar_rated_amps=3200.0,
        ambient_temp_c=38.0,
        short_time_withstand_verified=True,
        peak_withstand_verified=True,
        coordination_study_verified=True,
        arc_flash_study_verified=False,
    )
    ups_res = calculate_validated_electrical(ups_inp)
    ups_missing: list[str] = ["Verified arc-flash study for UPS-001 output bus."]
    if "UPS-R-003" not in ups_evd_ids:
        ups_missing.append("Missing IR thermography & busbar torque dossier (UPS-R-003).")
    if "UPS-R-002" in ups_evd_ids and not ups_evd_ids["UPS-R-002"].is_complete:
        ups_missing.append("Incomplete L4 transfer/failover test report (EVD-UPS-002).")
    ups_findings = [
        AssessmentFinding(
            finding_code=c.check_name,
            severity=Severity.CRITICAL,
            summary=f"{c.check_name}: {c.notes}",
            gate_status=GateStatus.CRITICAL_BLOCK,
        )
        for c in ups_res.checks
        if not c.passed
    ]
    for did in ups_open_def:
        ups_findings.append(
            AssessmentFinding(
                finding_code="OPEN_CRITICAL_DEFICIENCY",
                severity=Severity.CRITICAL,
                summary=f"Open deficiency {did} prevents L4/L5 handover.",
                gate_status=GateStatus.CRITICAL_BLOCK,
            )
        )
    ups_checks = list(ups_res.checks)
    if ups_open_def or "UPS-R-003" not in ups_evd_ids:
        ups_checks.append(
            CalculationCheckRecord(
                check_name="EVIDENCE_AND_DEFICIENCY_COMPLETENESS",
                equation="missing_dossiers == 0 AND open_critical_deficiencies == 0",
                calculated_value=f"{len(ups_open_def)} def, {int('UPS-R-003' not in ups_evd_ids)} missing",
                limit_value="0 def, 0 missing",
                unit="count",
                passed=False,
                classification="SYNTHETIC_DC001_SPEC",
                assumptions=["Mandatory L3/L4 dossiers and BMS alarm closure required prior to handover."],
                notes="Blocked by open DEF-001 and missing UPS-R-003 dossier.",
            )
        )
    ups_math_ok = all(c.passed for c in ups_checks)
    assessments.append(
        UnifiedEngineeringAssessment(
            assessment_id="UEA-UPS-001",
            domain="ELECTRICAL",
            asset_id="UPS-001",
            evaluated_at=eval_time,
            inputs=ups_inp.model_dump(mode="json"),
            applicable_requirements=_req_refs_for_asset(project, "UPS-001"),
            calculations=CalculationMetadata(
                equations=[c.equation for c in ups_checks],
                assumptions=["6x500 kW modular UPS train modeled at 2,000 kW critical load."],
            ),
            results={
                "remaining_margin_pct": QuantityValue(value=ups_res.remaining_margin_pct, unit="%"),
                "ups_heat_loss_kw": QuantityValue(value=ups_res.ups_heat_loss_kw, unit="kW"),
                "line_current_amps": QuantityValue(value=ups_res.line_current_amps, unit="A"),
                "voltage_thd_pct": QuantityValue(value=1.8, unit="%"),
                "open_deficiency_count": QuantityValue(value=len(ups_open_def), unit="count"),
            },
            validation_checks=ups_checks,
            missing_information=ups_missing,
            findings=ups_findings,
            supporting_evidence=_evd_refs_for_asset(project, "UPS-001"),
            human_approval=HumanApprovalStatus(
                calculation_mathematically_acceptable=ups_math_ok,
                engineering_approved=False,
                required_approver_role="COMMISSIONING_LEAD",
                rationale="Advisory only; human sign-off blocked until DEF-001, EVD-UPS-002, and UPS-R-003 close.",
            ),
        )
    )

    # 3) Thermal: CDU-001
    cdu_supply_temp = 34.8
    for e in project.evidence:
        if e.asset_id == "CDU-001":
            for m in e.measurements:
                if m.parameter == "supply_temp_c":
                    cdu_supply_temp = m.value
    cdu_inp = ValidatedThermalCalcInput(
        asset_id="CDU-001",
        supply_temp_c=cdu_supply_temp,
        delta_t_c=10.0,
        connected_load_kw=1100.0,
        design_peak_load_kw=1000.0,
        actual_operating_load_kw=820.0,
        nominal_cdu_capacity_kw=1500.0,
        available_redundant_capacity_kw=1250.0,
        configured_flow_lpm=1550.0,
        loop_dp_kpa=110.0,
        filter_dp_kpa=20.0,
        fouling_allowance_kpa=15.0,
        pump_head_at_required_flow_kpa=200.0,
        test_procedure_id="PROC-HYDRO-001",
        temp_stabilized=False,
        instrument_accuracy_kpa=0.25,
        leak_test_initial_pressure_kpa=400.0,
        leak_test_final_pressure_kpa=399.0,
        hold_duration_min=120.0,
    )
    cdu_res = calculate_validated_thermal(cdu_inp)
    cdu_checks = [
        CalculationCheckRecord(
            check_name=c.check_name,
            equation=c.equation,
            calculated_value=c.calculated_value,
            limit_value=c.limit_value,
            unit=c.unit,
            passed=c.passed,
            classification=c.classification,
            assumptions=c.assumptions,
            notes=c.notes,
        )
        for c in cdu_res.checks
    ]
    cdu_findings = [
        AssessmentFinding(
            finding_code=c.check_name,
            severity=Severity.CRITICAL,
            summary=f"{c.check_name}: {c.calculated_value} {c.unit} vs limit {c.limit_value} {c.unit} ({c.notes})",
            gate_status=GateStatus.CRITICAL_BLOCK,
        )
        for c in cdu_checks
        if not c.passed
    ]
    assessments.append(
        UnifiedEngineeringAssessment(
            assessment_id="UEA-CDU-001",
            domain="THERMAL",
            asset_id="CDU-001",
            evaluated_at=eval_time,
            inputs=cdu_inp.model_dump(mode="json"),
            applicable_requirements=_req_refs_for_asset(project, "CDU-001"),
            calculations=CalculationMetadata(
                equations=[c.equation for c in cdu_checks],
                assumptions=[
                    "Pure-water polynomial Cp(T)/rho(T) used (5-60 degC).",
                    "Glycol/PG mixtures require fluid-specific vendor tables.",
                ],
            ),
            results={
                "supply_temp_c": QuantityValue(value=cdu_inp.supply_temp_c, unit="degC"),
                "return_temp_c": QuantityValue(value=cdu_res.return_temp_c, unit="degC"),
                "required_flow_lpm": QuantityValue(value=cdu_res.required_flow_lpm, unit="L/min"),
                "redundant_margin_pct": QuantityValue(value=cdu_res.redundant_margin_pct, unit="%"),
                "total_system_dp_kpa": QuantityValue(value=cdu_res.total_system_dp_kpa, unit="kPa"),
                "pump_head_margin_pct": QuantityValue(value=cdu_res.pump_head_margin_pct, unit="%"),
            },
            validation_checks=cdu_checks,
            missing_information=[
                "Signed thermal stabilization confirmation for PROC-HYDRO-001.",
                "OEM glycol-adjusted pump curve if propylene glycol is used.",
            ],
            findings=cdu_findings,
            supporting_evidence=_evd_refs_for_asset(project, "CDU-001"),
            human_approval=HumanApprovalStatus(
                calculation_mathematically_acceptable=cdu_res.status == "VERIFIED",
                engineering_approved=False,
                required_approver_role="COMMISSIONING_LEAD",
                rationale="Advisory only; supply temperature excursion and unverified thermal stabilization block approval.",
            ),
        )
    )

    # 4) Mechanical: MECH-* equipment registry
    mech = evaluate_mechanical_systems(project, eval_time)
    evd_map = {e.evidence_id: e for e in project.evidence}
    for m in mech.equipment:
        raw_rec = next(
            (r for r in project.mechanical_equipment if r.get("equipment_id") == m.equipment_id),
            {},
        )
        m_checks = [
            CalculationCheckRecord(
                check_name="INSTALLATION_INSPECTION",
                equation="status == VERIFIED",
                calculated_value=m.installation_inspection_status.value,
                limit_value="VERIFIED",
                unit="state",
                passed=m.installation_inspection_status == VerificationStatus.VERIFIED,
                classification="SYNTHETIC_DC001_SPEC",
                assumptions=["Field mechanical inspection checklist completed."],
                notes=m.description,
            ),
            CalculationCheckRecord(
                check_name="PRESSURE_TEST",
                equation="pressure_test_passed == True",
                calculated_value=m.pressure_test_status.value,
                limit_value="VERIFIED",
                unit="state",
                passed=m.pressure_test_status in (VerificationStatus.VERIFIED, VerificationStatus.NOT_APPLICABLE),
                classification="SYNTHETIC_DC001_SPEC",
                assumptions=["Hydrostatic/pneumatic hold procedure executed."],
                notes=f"Test pressure: {raw_rec.get('pressure_test_kpa', 'N/A')} kPa",
            ),
            CalculationCheckRecord(
                check_name="FLUSHING_CLEANLINESS",
                equation="status in (VERIFIED, NOT_APPLICABLE)",
                calculated_value=m.flushing_cleaning_status.value,
                limit_value="VERIFIED",
                unit="state",
                passed=m.flushing_cleaning_status in (VerificationStatus.VERIFIED, VerificationStatus.NOT_APPLICABLE),
                classification="SYNTHETIC_DC001_SPEC",
                assumptions=["Particulate & cleanliness acceptance prior to CDU fill."],
                notes="Flushing required before energizing direct-to-chip loops.",
            ),
            CalculationCheckRecord(
                check_name="SHA256_EVIDENCE_PARITY",
                equation="len(ids) == len(hashes) AND all(match registry)",
                calculated_value=m.evidence_verified_count,
                limit_value=len(raw_rec.get("evidence_ids", [])),
                unit="count",
                passed=m.evidence_verified_count == len(raw_rec.get("evidence_ids", [])) and m.evidence_verified_count > 0,
                classification="SYNTHETIC_DC001_SPEC",
                assumptions=["Every evidence ID requires matching 64-hex SHA-256 digest."],
                notes="Strict M-01 parity enforced.",
            ),
        ]
        if m.vibration_rms_mm_s is not None:
            m_checks.append(
                CalculationCheckRecord(
                    check_name="VIBRATION_RMS_LIMIT",
                    equation="vibration_rms_mm_s <= vibration_limit_mm_s",
                    calculated_value=m.vibration_rms_mm_s,
                    limit_value=m.vibration_limit_mm_s,
                    unit="mm/s RMS",
                    passed=m.vibration_status == VerificationStatus.VERIFIED,
                    classification="SYNTHETIC_DC001_SPEC",
                    assumptions=["Synthetic ISO-style rotating equipment project limit."],
                    notes="Pump bearing baseline vibration check.",
                )
            )
        m_missing = [r for r in m.blocking_reasons if "PENDING" in r or "missing" in r.lower()]
        m_findings = [
            AssessmentFinding(
                finding_code="MECHANICAL_READINESS_BLOCK",
                severity=Severity.CRITICAL,
                summary=reason,
                gate_status=GateStatus.CRITICAL_BLOCK,
            )
            for reason in m.blocking_reasons
        ]
        m_evd = [
            EvidenceDigestRef(
                evidence_id=eid,
                sha256=evd_map[eid].sha256 if eid in evd_map else "",
                verified=eid in evd_map,
                spec_revision=evd_map[eid].spec_revision if eid in evd_map else "UNKNOWN",
            )
            for eid in raw_rec.get("evidence_ids", [])
        ]
        m_math_ok = all(c.passed for c in m_checks)
        assessments.append(
            UnifiedEngineeringAssessment(
                assessment_id=f"UEA-{m.equipment_id}",
                domain="MECHANICAL",
                asset_id=m.equipment_id,
                evaluated_at=eval_time,
                inputs=dict(raw_rec),
                applicable_requirements=_req_refs_for_asset(project, m.asset_id),
                calculations=CalculationMetadata(
                    equations=[c.equation for c in m_checks],
                    assumptions=["Mechanical readiness tied directly to parent asset CDU-001."],
                ),
                results={
                    "gate_status": QuantityValue(value=m.gate_status.value, unit="state"),
                    "vibration_rms_mm_s": QuantityValue(value=m.vibration_rms_mm_s, unit="mm/s RMS"),
                    "evidence_verified_count": QuantityValue(value=m.evidence_verified_count, unit="count"),
                },
                validation_checks=m_checks,
                missing_information=m_missing,
                findings=m_findings,
                supporting_evidence=m_evd,
                human_approval=HumanApprovalStatus(
                    calculation_mathematically_acceptable=m_math_ok,
                    engineering_approved=False,
                    required_approver_role="COMMISSIONING_LEAD",
                    rationale="Advisory only; mechanical release requires authorized Commissioning Lead sign-off.",
                ),
            )
        )

    return ProjectEngineeringAssessmentsResponse(
        project_id=project.project_id,
        evaluated_at=eval_time,
        assessment_count=len(assessments),
        mathematically_acceptable_count=sum(
            1 for a in assessments if a.human_approval.calculation_mathematically_acceptable
        ),
        engineering_approved_count=0,
        assessments=assessments,
        advisory_only=True,
    )
