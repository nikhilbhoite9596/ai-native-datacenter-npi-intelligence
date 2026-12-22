"""v1.5.1 Unified 9-Part Engineering Assessment Contract (Data-Driven & Verified).

Zero hardcoded project-specific calculation defaults: every assessment derives its inputs
strictly from registered project/asset/evidence records, tracks field-level InputProvenance,
computes deterministic input_snapshot_hash, checks evidence digests against disk when available
(otherwise UNVERIFIED), and enforces strict separation between mathematical validity,
requirement compliance, evidence verification, engineering review, and human approval.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.domain.enums import ActionStatus, GateStatus, Severity, VerificationStatus
from app.domain.evidence_integrity import (
    CanonicalEvidenceStatus,
    evaluate_evidence_by_id,
)
from app.engines.electrical import (
    CalculationCheckRecord,
    ValidatedElectricalCalcInput,
    calculate_validated_electrical,
)
from app.engines.thermal import ValidatedThermalCalcInput, calculate_validated_thermal
from app.schemas.contracts import EvidenceArtifact, ProjectCreate

ENGINE_VERSION_V1_5 = "1.5.2-verified"
PROVENANCE_V1_5 = "deterministic-backend-v1.5.2"
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")

InputOrigin = Literal["MEASURED", "SPECIFIED", "DERIVED", "ASSUMED"]
EvidenceIntegrityState = CanonicalEvidenceStatus


class ThresholdProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    threshold_id: str
    value: float
    unit: str
    source: str
    revision: str
    applicable_asset: str
    approval_status: str
    effective_date: str


class InputProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_entity: str
    source_record: str
    source_revision: str
    source_timestamp: str
    unit: str
    origin: InputOrigin
    validation_status: str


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
    integrity_status: EvidenceIntegrityState = "UNVERIFIED"
    spec_revision: str


class HumanApprovalStatus(BaseModel):
    """Explicit separation between math validity, compliance, evidence, review, and sign-off."""

    model_config = ConfigDict(extra="forbid")

    calculation_mathematically_acceptable: bool
    requirement_compliant: bool = False
    evidence_verified: bool = False
    engineering_reviewed: bool = False
    human_approved: bool = False
    engineering_approved: bool = False  # backward-compatible alias, always False until sign-off
    required_approver_role: str
    advisory_only: bool = True
    rationale: str


class UnifiedEngineeringAssessment(BaseModel):
    """Canonical 9-part engineering assessment shared across Electrical, Mechanical, Thermal."""

    model_config = ConfigDict(extra="forbid")

    assessment_id: str
    domain: str = Field(..., pattern="^(ELECTRICAL|MECHANICAL|THERMAL)$")
    asset_id: str
    status: str = "EVALUATED"  # EVALUATED | MISSING_INPUTS | UNRESOLVED_CRITERIA | BLOCKED
    requirement_revision: str = "UNSPECIFIED"
    input_snapshot_hash: str = ""
    evaluation_timestamp: datetime | None = None
    evaluated_at: datetime
    # 9 explicit standardized fields:
    inputs: dict[str, Any]
    input_provenance: dict[str, InputProvenance] = Field(default_factory=dict)
    threshold_provenance: list[ThresholdProvenance] = Field(default_factory=list)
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
    missing_input_count: int = 0
    engineering_approved_count: int = 0
    assessments: list[UnifiedEngineeringAssessment]
    advisory_only: bool = True


def compute_input_snapshot_hash(inputs: dict[str, Any]) -> str:
    canonical = json.dumps(inputs, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def verify_evidence_digest(
    evidence: EvidenceArtifact,
    artifact_dir: Path | None = None,
    *,
    expected_revision: str | None = None,
) -> EvidenceDigestRef:
    """Delegate strictly to the shared canonical evidence_integrity service."""
    from app.domain.evidence_integrity import evaluate_evidence_artifact

    res = evaluate_evidence_artifact(
        evidence,
        evidence.evidence_id,
        expected_revision=expected_revision,
        artifact_dir=artifact_dir,
    )
    return EvidenceDigestRef(
        evidence_id=res.evidence_id,
        sha256=res.registered_sha256,
        verified=res.verified,
        integrity_status=res.status,
        spec_revision=res.spec_revision or "UNKNOWN",
    )


def _evd_refs_for_asset(
    project: ProjectCreate,
    asset_id: str,
    artifact_dir: Path | None = None,
) -> list[EvidenceDigestRef]:
    refs: list[EvidenceDigestRef] = []
    for e in project.evidence:
        if e.asset_id == asset_id:
            r = evaluate_evidence_by_id(project, e.evidence_id, artifact_dir=artifact_dir)
            refs.append(
                EvidenceDigestRef(
                    evidence_id=r.evidence_id,
                    sha256=r.registered_sha256,
                    verified=r.verified,
                    integrity_status=r.status,
                    spec_revision=r.spec_revision or "UNKNOWN",
                )
            )
    return refs


def _thresholds_for_asset(project: ProjectCreate, asset_id: str) -> list[ThresholdProvenance]:
    out: list[ThresholdProvenance] = []
    for raw in project.threshold_provenance:
        if raw.get("applicable_asset") == asset_id:
            out.append(ThresholdProvenance.model_validate(raw))
    return out


def _unresolved_criteria_assessment(
    assessment_id: str,
    domain: str,
    asset_id: str,
    eval_time: datetime,
    req_refs: list[ApplicableRequirementRef],
    evd_refs: list[EvidenceDigestRef],
    missing_criteria: list[str],
    approver_role: str,
) -> UnifiedEngineeringAssessment:
    return UnifiedEngineeringAssessment(
        assessment_id=assessment_id,
        domain=domain,
        asset_id=asset_id,
        status="UNRESOLVED_CRITERIA",
        requirement_revision=req_refs[0].required_spec_revision if req_refs else "UNSPECIFIED",
        input_snapshot_hash=compute_input_snapshot_hash({}),
        evaluation_timestamp=eval_time,
        evaluated_at=eval_time,
        inputs={},
        threshold_provenance=[],
        applicable_requirements=req_refs,
        calculations=CalculationMetadata(
            equations=[],
            assumptions=["Fail-closed: universal hardcoded thresholds prohibited; traceable threshold_provenance required."],
        ),
        results={},
        validation_checks=[],
        missing_information=missing_criteria,
        findings=[
            AssessmentFinding(
                finding_code="UNRESOLVED_CRITERIA",
                severity=Severity.CRITICAL,
                summary="; ".join(missing_criteria),
                gate_status=GateStatus.CRITICAL_BLOCK,
            )
        ],
        supporting_evidence=evd_refs,
        human_approval=HumanApprovalStatus(
            calculation_mathematically_acceptable=False,
            requirement_compliant=False,
            evidence_verified=bool(evd_refs) and all(r.verified for r in evd_refs),
            engineering_reviewed=False,
            human_approved=False,
            engineering_approved=False,
            required_approver_role=approver_role,
            rationale="Fail-closed: acceptance threshold provenance missing for this asset.",
        ),
    )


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


def _parse_provenance(raw_block: dict[str, Any]) -> dict[str, InputProvenance]:
    prov_raw = raw_block.get("provenance", {})
    out: dict[str, InputProvenance] = {}
    if isinstance(prov_raw, dict):
        for k, v in prov_raw.items():
            if isinstance(v, dict):
                out[k] = InputProvenance.model_validate(v)
    return out


def _missing_input_assessment(
    assessment_id: str,
    domain: str,
    asset_id: str,
    eval_time: datetime,
    req_refs: list[ApplicableRequirementRef],
    evd_refs: list[EvidenceDigestRef],
    missing_msgs: list[str],
    approver_role: str,
) -> UnifiedEngineeringAssessment:
    inputs_snap: dict[str, Any] = {}
    return UnifiedEngineeringAssessment(
        assessment_id=assessment_id,
        domain=domain,
        asset_id=asset_id,
        status="MISSING_INPUTS",
        requirement_revision=req_refs[0].required_spec_revision if req_refs else "UNSPECIFIED",
        input_snapshot_hash=compute_input_snapshot_hash(inputs_snap),
        evaluation_timestamp=eval_time,
        evaluated_at=eval_time,
        inputs=inputs_snap,
        input_provenance={},
        applicable_requirements=req_refs,
        calculations=CalculationMetadata(
            equations=[],
            assumptions=["Fail-closed: no silent demo defaults substituted when project inputs are missing."],
        ),
        results={},
        validation_checks=[],
        missing_information=missing_msgs,
        findings=[
            AssessmentFinding(
                finding_code="MISSING_ENGINEERING_INPUTS",
                severity=Severity.CRITICAL,
                summary="; ".join(missing_msgs),
                gate_status=GateStatus.CRITICAL_BLOCK,
            )
        ],
        supporting_evidence=evd_refs,
        human_approval=HumanApprovalStatus(
            calculation_mathematically_acceptable=False,
            requirement_compliant=False,
            evidence_verified=bool(evd_refs) and all(r.verified for r in evd_refs),
            engineering_reviewed=False,
            human_approved=False,
            engineering_approved=False,
            required_approver_role=approver_role,
            rationale="Fail-closed: calculation cannot run without explicit project-registered inputs.",
        ),
    )


def _latest_measurement(project: ProjectCreate, asset_id: str, param: str) -> tuple[float | None, str | None, str | None]:
    for e in reversed(project.evidence):
        if e.asset_id == asset_id:
            for m in reversed(e.measurements):
                if m.parameter == param:
                    return m.value, e.evidence_id, e.spec_revision
    return None, None, None


def build_project_engineering_assessments(
    project: ProjectCreate,
    evaluation_time: datetime | None = None,
    artifact_dir: Path | None = None,
) -> ProjectEngineeringAssessmentsResponse:
    """Build strictly data-driven 9-part assessments for every registered Electrical/Thermal/Mechanical asset."""
    from app.engines.mechanical import evaluate_mechanical_systems

    eval_time = (
        evaluation_time.astimezone(UTC)
        if evaluation_time is not None
        else datetime.now(UTC)
    )
    assessments: list[UnifiedEngineeringAssessment] = []
    eng_inputs = project.engineering_inputs or {}

    for asset in project.assets:
        if asset.domain.value not in ("ELECTRICAL", "THERMAL"):
            continue
        req_refs = _req_refs_for_asset(project, asset.asset_id)
        evd_refs = _evd_refs_for_asset(project, asset.asset_id, artifact_dir)
        thr_refs = _thresholds_for_asset(project, asset.asset_id)
        raw = eng_inputs.get(asset.asset_id)
        approver_role = "ELECTRICAL_PE" if asset.domain.value == "ELECTRICAL" else "COMMISSIONING_LEAD"

        if not thr_refs:
            assessments.append(
                _unresolved_criteria_assessment(
                    assessment_id=f"UEA-{asset.asset_id}",
                    domain=asset.domain.value,
                    asset_id=asset.asset_id,
                    eval_time=eval_time,
                    req_refs=req_refs,
                    evd_refs=evd_refs,
                    missing_criteria=[
                        f"No traceable threshold_provenance records registered for {asset.asset_id}."
                    ],
                    approver_role=approver_role,
                )
            )
            continue

        if not isinstance(raw, dict):
            assessments.append(
                _missing_input_assessment(
                    assessment_id=f"UEA-{asset.asset_id}",
                    domain=asset.domain.value,
                    asset_id=asset.asset_id,
                    eval_time=eval_time,
                    req_refs=req_refs,
                    evd_refs=evd_refs,
                    missing_msgs=[
                        f"No project-registered engineering_inputs record found for {asset.asset_id}."
                    ],
                    approver_role=approver_role,
                )
            )
            continue

        prov = _parse_provenance(raw)
        clean_inputs = {k: v for k, v in raw.items() if k != "provenance"}
        clean_inputs["asset_id"] = asset.asset_id

        # Dynamic propagation: override from actual registered evidence measurements when present.
        if asset.domain.value == "ELECTRICAL":
            hr_val, hr_evd, hr_rev = _latest_measurement(project, asset.asset_id, "n_plus_1_headroom_pct")
            if (
                hr_val is not None
                and "total_modules" in clean_inputs
                and "module_capacity_kw" in clean_inputs
                and int(clean_inputs["total_modules"]) >= 2
            ):
                n1_cap = (int(clean_inputs["total_modules"]) - 1) * float(clean_inputs["module_capacity_kw"])
                clean_inputs["required_capacity_kw"] = round(n1_cap * (1.0 - hr_val / 100.0), 2)
                prov["required_capacity_kw"] = InputProvenance(
                    source_entity=asset.asset_id,
                    source_record=hr_evd or "evidence",
                    source_revision=hr_rev or "UNSPECIFIED",
                    source_timestamp=eval_time.isoformat(),
                    unit="kW",
                    origin="DERIVED",
                    validation_status="VERIFIED" if hr_val >= 15.0 else "FAILED",
                )

            try:
                inp = ValidatedElectricalCalcInput.model_validate(clean_inputs)
            except ValidationError as exc:
                missing_fields = [
                    f"Missing/invalid input '{'.'.join(str(x) for x in err['loc'])}': {err['msg']}"
                    for err in exc.errors()
                ]
                assessments.append(
                    _missing_input_assessment(
                        f"UEA-{asset.asset_id}", "ELECTRICAL", asset.asset_id, eval_time, req_refs, evd_refs, missing_fields, approver_role
                    )
                )
                continue

            res = calculate_validated_electrical(inp)
            checks = list(res.checks)
            missing: list[str] = []
            if not inp.short_time_withstand_verified:
                missing.append("Verified short-time withstand study.")
            if not inp.peak_withstand_verified:
                missing.append("Verified peak withstand study.")
            if not inp.coordination_study_verified:
                missing.append("Verified protective device coordination study.")
            if not inp.arc_flash_study_verified:
                missing.append("Verified NFPA 70E arc-flash study.")

            open_defs = [
                d.deficiency_id
                for d in project.deficiencies
                if d.asset_id == asset.asset_id and d.status != ActionStatus.CLOSED
            ]
            evd_by_req = {e.requirement_id: e for e in project.evidence if e.asset_id == asset.asset_id}
            missing_reqs = [
                r.requirement_id for r in project.requirements if r.asset_id == asset.asset_id and r.mandatory and r.requirement_id not in evd_by_req
            ]
            for mrid in missing_reqs:
                missing.append(f"Missing mandatory evidence dossier for {mrid}.")
            for e in evd_by_req.values():
                if not e.is_complete:
                    missing.append(f"Incomplete evidence artifact {e.evidence_id}.")

            if open_defs or missing_reqs:
                checks.append(
                    CalculationCheckRecord(
                        check_name="EVIDENCE_AND_DEFICIENCY_COMPLETENESS",
                        equation="missing_dossiers == 0 AND open_deficiencies == 0",
                        calculated_value=f"{len(open_defs)} def, {len(missing_reqs)} missing",
                        limit_value="0 def, 0 missing",
                        unit="count",
                        passed=False,
                        classification="SYNTHETIC_DC001_SPEC",
                        assumptions=["Mandatory dossiers and open deficiencies must close prior to approval."],
                        notes=f"Open defs: {open_defs}; missing reqs: {missing_reqs}.",
                    )
                )

            findings = [
                AssessmentFinding(
                    finding_code=c.check_name,
                    severity=Severity.CRITICAL,
                    summary=f"{c.check_name}: {c.calculated_value} {c.unit} vs limit {c.limit_value} {c.unit} ({c.notes})",
                    gate_status=GateStatus.CRITICAL_BLOCK,
                )
                for c in checks
                if not c.passed
            ]
            for did in open_defs:
                findings.append(
                    AssessmentFinding(
                        finding_code="OPEN_CRITICAL_DEFICIENCY",
                        severity=Severity.CRITICAL,
                        summary=f"Open deficiency {did} blocks handover for {asset.asset_id}.",
                        gate_status=GateStatus.CRITICAL_BLOCK,
                    )
                )
            math_ok = all(c.passed for c in res.checks)
            req_ok = math_ok and not open_defs and not missing_reqs and not any(not e.is_complete for e in evd_by_req.values())
            evd_ok = bool(evd_refs) and all(r.verified for r in evd_refs)
            inp_dump = inp.model_dump(mode="json")
            assessments.append(
                UnifiedEngineeringAssessment(
                    assessment_id=f"UEA-{asset.asset_id}",
                    domain="ELECTRICAL",
                    asset_id=asset.asset_id,
                    status="EVALUATED" if req_ok else "BLOCKED",
                    requirement_revision=req_refs[0].required_spec_revision if req_refs else "UNSPECIFIED",
                    input_snapshot_hash=compute_input_snapshot_hash(inp_dump),
                    evaluation_timestamp=eval_time,
                    evaluated_at=eval_time,
                    inputs=inp_dump,
                    input_provenance=prov,
                    threshold_provenance=thr_refs,
                    applicable_requirements=req_refs,
                    calculations=CalculationMetadata(
                        equations=[c.equation for c in checks],
                        assumptions=["Derived strictly from project.engineering_inputs and registered evidence."],
                    ),
                    results={
                        "remaining_margin_pct": QuantityValue(value=res.remaining_margin_pct, unit="%"),
                        "loading_pct": QuantityValue(value=res.loading_pct, unit="%"),
                        "apparent_power_kva": QuantityValue(value=res.apparent_power_kva, unit="kVA"),
                        "line_current_amps": QuantityValue(value=res.line_current_amps, unit="A"),
                        "derated_busbar_amps": QuantityValue(value=res.derated_busbar_amps, unit="A"),
                        "fault_reserve_margin_pct": QuantityValue(value=res.fault_reserve_margin_pct, unit="%"),
                        "open_deficiency_count": QuantityValue(value=len(open_defs), unit="count"),
                    },
                    validation_checks=checks,
                    missing_information=missing,
                    findings=findings,
                    supporting_evidence=evd_refs,
                    human_approval=HumanApprovalStatus(
                        calculation_mathematically_acceptable=math_ok,
                        requirement_compliant=req_ok,
                        evidence_verified=evd_ok,
                        engineering_reviewed=False,
                        human_approved=False,
                        engineering_approved=False,
                        required_approver_role=approver_role,
                        rationale=(
                            "Advisory only; requires authorized human sign-off."
                            if req_ok
                            else "Blocked by failed check, missing studies/evidence, or open deficiency."
                        ),
                    ),
                )
            )
        else:
            # THERMAL
            st_val, st_evd, st_rev = _latest_measurement(project, asset.asset_id, "supply_temp_c")
            if st_val is not None:
                clean_inputs["supply_temp_c"] = st_val
                prov["supply_temp_c"] = InputProvenance(
                    source_entity=asset.asset_id,
                    source_record=st_evd or "evidence",
                    source_revision=st_rev or "UNSPECIFIED",
                    source_timestamp=eval_time.isoformat(),
                    unit="degC",
                    origin="MEASURED",
                    validation_status="VERIFIED" if st_val <= 32.0 else "FAILED",
                )
            try:
                inp_t = ValidatedThermalCalcInput.model_validate(clean_inputs)
            except ValidationError as exc:
                missing_fields = [
                    f"Missing/invalid input '{'.'.join(str(x) for x in err['loc'])}': {err['msg']}"
                    for err in exc.errors()
                ]
                assessments.append(
                    _missing_input_assessment(
                        f"UEA-{asset.asset_id}", "THERMAL", asset.asset_id, eval_time, req_refs, evd_refs, missing_fields, approver_role
                    )
                )
                continue

            res_t = calculate_validated_thermal(inp_t)
            t_checks = [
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
                for c in res_t.checks
            ]
            t_missing: list[str] = []
            if not inp_t.temp_stabilized:
                t_missing.append(f"Signed thermal stabilization confirmation for {inp_t.test_procedure_id}.")
            t_findings = [
                AssessmentFinding(
                    finding_code=c.check_name,
                    severity=Severity.CRITICAL,
                    summary=f"{c.check_name}: {c.calculated_value} {c.unit} vs limit {c.limit_value} {c.unit} ({c.notes})",
                    gate_status=GateStatus.CRITICAL_BLOCK,
                )
                for c in t_checks
                if not c.passed
            ]
            math_ok = res_t.status == "VERIFIED"
            evd_ok = bool(evd_refs) and all(r.verified for r in evd_refs)
            inp_dump_t = inp_t.model_dump(mode="json")
            assessments.append(
                UnifiedEngineeringAssessment(
                    assessment_id=f"UEA-{asset.asset_id}",
                    domain="THERMAL",
                    asset_id=asset.asset_id,
                    status="EVALUATED" if math_ok else "BLOCKED",
                    requirement_revision=req_refs[0].required_spec_revision if req_refs else "UNSPECIFIED",
                    input_snapshot_hash=compute_input_snapshot_hash(inp_dump_t),
                    evaluation_timestamp=eval_time,
                    evaluated_at=eval_time,
                    inputs=inp_dump_t,
                    input_provenance=prov,
                    threshold_provenance=thr_refs,
                    applicable_requirements=req_refs,
                    calculations=CalculationMetadata(
                        equations=[c.equation for c in t_checks],
                        assumptions=[
                            "Pure-water polynomial Cp(T)/rho(T) used (5-60 degC).",
                            "Glycol/PG mixtures require fluid-specific vendor tables.",
                        ],
                    ),
                    results={
                        "supply_temp_c": QuantityValue(value=inp_t.supply_temp_c, unit="degC"),
                        "return_temp_c": QuantityValue(value=res_t.return_temp_c, unit="degC"),
                        "required_flow_lpm": QuantityValue(value=res_t.required_flow_lpm, unit="L/min"),
                        "redundant_margin_pct": QuantityValue(value=res_t.redundant_margin_pct, unit="%"),
                        "total_system_dp_kpa": QuantityValue(value=res_t.total_system_dp_kpa, unit="kPa"),
                        "pump_head_margin_pct": QuantityValue(value=res_t.pump_head_margin_pct, unit="%"),
                    },
                    validation_checks=t_checks,
                    missing_information=t_missing,
                    findings=t_findings,
                    supporting_evidence=evd_refs,
                    human_approval=HumanApprovalStatus(
                        calculation_mathematically_acceptable=math_ok,
                        requirement_compliant=math_ok,
                        evidence_verified=evd_ok,
                        engineering_reviewed=False,
                        human_approved=False,
                        engineering_approved=False,
                        required_approver_role=approver_role,
                        rationale=(
                            "Advisory only; requires authorized human sign-off."
                            if math_ok
                            else "Blocked by thermal/hydraulic/leak-test check failure."
                        ),
                    ),
                )
            )

    # Mechanical equipment registry
    if project.mechanical_equipment:
        mech = evaluate_mechanical_systems(project, eval_time)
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
                    assumptions=["Particulate & cleanliness acceptance prior to loop fill."],
                    notes="Flushing required before energizing liquid-cooling loop.",
                ),
                CalculationCheckRecord(
                    check_name="SHA256_EVIDENCE_PARITY",
                    equation="len(ids) == len(hashes) AND all(match registry)",
                    calculated_value=m.evidence_verified_count,
                    limit_value=len(raw_rec.get("evidence_ids", [])),
                    unit="count",
                    passed=m.evidence_verified_count == len(raw_rec.get("evidence_ids", [])) and m.evidence_verified_count > 0,
                    classification="SYNTHETIC_DC001_SPEC",
                    assumptions=["Every evidence ID requires matching 64-hex SHA-256 digest in registry."],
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
            m_evd: list[EvidenceDigestRef] = []
            for eid in raw_rec.get("evidence_ids", []):
                er = evaluate_evidence_by_id(project, eid, artifact_dir=artifact_dir)
                m_evd.append(
                    EvidenceDigestRef(
                        evidence_id=er.evidence_id,
                        sha256=er.registered_sha256,
                        verified=er.verified,
                        integrity_status=er.status,
                        spec_revision=er.spec_revision or "MISSING",
                    )
                )
            m_math_ok = all(c.passed for c in m_checks)
            req_refs = _req_refs_for_asset(project, m.asset_id)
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
            assessments.append(
                UnifiedEngineeringAssessment(
                    assessment_id=f"UEA-{m.equipment_id}",
                    domain="MECHANICAL",
                    asset_id=m.equipment_id,
                    status="EVALUATED" if m_math_ok else "BLOCKED",
                    requirement_revision=req_refs[0].required_spec_revision if req_refs else "UNSPECIFIED",
                    input_snapshot_hash=compute_input_snapshot_hash(dict(raw_rec)),
                    evaluation_timestamp=eval_time,
                    evaluated_at=eval_time,
                    inputs=dict(raw_rec),
                    applicable_requirements=req_refs,
                    calculations=CalculationMetadata(
                        equations=[c.equation for c in m_checks],
                        assumptions=["Mechanical readiness tied directly to parent asset."],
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
                        requirement_compliant=m_math_ok,
                        evidence_verified=bool(m_evd) and all(r.verified for r in m_evd),
                        engineering_reviewed=False,
                        human_approved=False,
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
        missing_input_count=sum(1 for a in assessments if a.status == "MISSING_INPUTS"),
        engineering_approved_count=0,
        assessments=assessments,
        advisory_only=True,
    )
