"""Phase 3 Deterministic Electrical Capacity, N+1 Redundancy & Load Calculation Engine."""

from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict, Field


class ElectricalCalcInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(..., min_length=1)
    total_modules: int = Field(..., ge=2, description="Total redundant power modules (N+1).")
    module_capacity_kw: float = Field(..., gt=0)
    peak_it_load_kw: float = Field(..., gt=0)
    line_voltage_v: float = Field(480.0, gt=0)
    power_factor: float = Field(0.95, gt=0.5, le=1.0)
    ups_efficiency_pct: float = Field(96.0, gt=50.0, le=100.0)
    min_required_headroom_pct: float = Field(15.0, ge=0.0, le=50.0)


class ElectricalCalcResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str
    installed_capacity_kw: float
    n_plus_1_capacity_kw: float
    n_plus_1_headroom_kw: float
    n_plus_1_headroom_pct: float
    line_current_amps: float
    ups_heat_loss_kw: float
    passes_headroom_criterion: bool
    status: str  # VERIFIED | FAILED
    advisory_only: bool = True


def calculate_electrical_capacity(inp: ElectricalCalcInput) -> ElectricalCalcResult:
    installed_kw = inp.total_modules * inp.module_capacity_kw
    n_plus_1_kw = (inp.total_modules - 1) * inp.module_capacity_kw
    headroom_kw = n_plus_1_kw - inp.peak_it_load_kw
    headroom_pct = (headroom_kw / n_plus_1_kw) * 100.0
    line_current = (inp.peak_it_load_kw * 1000.0) / (
        math.sqrt(3.0) * inp.line_voltage_v * inp.power_factor
    )
    eta = inp.ups_efficiency_pct / 100.0
    loss_kw = inp.peak_it_load_kw * ((1.0 / eta) - 1.0)
    passes = headroom_pct >= inp.min_required_headroom_pct

    return ElectricalCalcResult(
        asset_id=inp.asset_id,
        installed_capacity_kw=round(installed_kw, 2),
        n_plus_1_capacity_kw=round(n_plus_1_kw, 2),
        n_plus_1_headroom_kw=round(headroom_kw, 2),
        n_plus_1_headroom_pct=round(headroom_pct, 2),
        line_current_amps=round(line_current, 2),
        ups_heat_loss_kw=round(loss_kw, 2),
        passes_headroom_criterion=passes,
        status="VERIFIED" if passes else "FAILED",
        advisory_only=True,
    )


class AdvancedElectricalCalcInput(ElectricalCalcInput):
    """Extended v1.1 electrical input with IEEE 519, AIC fault margin, and busbar derating."""

    voltage_thd_pct: float = Field(..., ge=0.0, le=100.0)
    current_tdd_pct: float = Field(..., ge=0.0, le=100.0)
    max_voltage_thd_pct: float = Field(3.0, gt=0.0, le=20.0)
    max_current_tdd_pct: float = Field(5.0, gt=0.0, le=20.0)
    available_fault_current_ka: float = Field(..., gt=0.0)
    switchgear_aic_rating_ka: float = Field(..., gt=0.0)
    min_fault_margin_pct: float = Field(15.0, ge=0.0, le=50.0)
    ambient_temp_c: float = Field(40.0, ge=-20.0, le=75.0)
    busbar_rated_temp_c: float = Field(40.0, gt=0.0, le=75.0)
    busbar_rated_amps: float = Field(..., gt=0.0)
    derating_pct_per_deg_c: float = Field(1.0, ge=0.0, le=5.0)


class AdvancedElectricalCalcResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base: ElectricalCalcResult
    voltage_thd_pct: float
    current_tdd_pct: float
    passes_voltage_thd: bool
    passes_current_tdd: bool
    passes_ieee_519_harmonics: bool
    available_fault_current_ka: float
    switchgear_aic_rating_ka: float
    fault_interrupting_margin_ka: float
    fault_interrupting_margin_pct: float
    passes_short_circuit_margin: bool
    ambient_temp_c: float
    busbar_derating_factor: float
    derated_busbar_amps: float
    passes_busbar_ampacity: bool
    checks_failed: list[str]
    status: str  # VERIFIED | FAILED
    engine_version: str = "1.4.0-validated"
    calculation_provenance: str = "deterministic-backend-v1.4"
    advisory_only: bool = True


def calculate_advanced_electrical(inp: AdvancedElectricalCalcInput) -> AdvancedElectricalCalcResult:
    """Evaluate N+1 capacity, IEEE 519 harmonics, AIC interrupting margin, and busbar derating."""
    base_inp = ElectricalCalcInput(
        asset_id=inp.asset_id,
        total_modules=inp.total_modules,
        module_capacity_kw=inp.module_capacity_kw,
        peak_it_load_kw=inp.peak_it_load_kw,
        line_voltage_v=inp.line_voltage_v,
        power_factor=inp.power_factor,
        ups_efficiency_pct=inp.ups_efficiency_pct,
        min_required_headroom_pct=inp.min_required_headroom_pct,
    )
    base = calculate_electrical_capacity(base_inp)

    passes_v_thd = inp.voltage_thd_pct <= inp.max_voltage_thd_pct
    passes_i_tdd = inp.current_tdd_pct <= inp.max_current_tdd_pct
    passes_harmonics = passes_v_thd and passes_i_tdd

    fault_margin_ka = inp.switchgear_aic_rating_ka - inp.available_fault_current_ka
    fault_margin_pct = (fault_margin_ka / inp.switchgear_aic_rating_ka) * 100.0
    passes_sc = fault_margin_pct >= inp.min_fault_margin_pct

    temp_excess = max(0.0, inp.ambient_temp_c - inp.busbar_rated_temp_c)
    derating_factor = max(0.0, 1.0 - (temp_excess * (inp.derating_pct_per_deg_c / 100.0)))
    derated_amps = inp.busbar_rated_amps * derating_factor
    passes_ampacity = base.line_current_amps <= derated_amps

    checks_failed: list[str] = []
    if not base.passes_headroom_criterion:
        checks_failed.append("N_PLUS_1_HEADROOM")
    if not passes_v_thd:
        checks_failed.append("IEEE_519_VOLTAGE_THD")
    if not passes_i_tdd:
        checks_failed.append("IEEE_519_CURRENT_TDD")
    if not passes_sc:
        checks_failed.append("SHORT_CIRCUIT_AIC_MARGIN")
    if not passes_ampacity:
        checks_failed.append("BUSBAR_DERATED_AMPACITY")

    return AdvancedElectricalCalcResult(
        base=base,
        voltage_thd_pct=round(inp.voltage_thd_pct, 2),
        current_tdd_pct=round(inp.current_tdd_pct, 2),
        passes_voltage_thd=passes_v_thd,
        passes_current_tdd=passes_i_tdd,
        passes_ieee_519_harmonics=passes_harmonics,
        available_fault_current_ka=round(inp.available_fault_current_ka, 2),
        switchgear_aic_rating_ka=round(inp.switchgear_aic_rating_ka, 2),
        fault_interrupting_margin_ka=round(fault_margin_ka, 2),
        fault_interrupting_margin_pct=round(fault_margin_pct, 2),
        passes_short_circuit_margin=passes_sc,
        ambient_temp_c=round(inp.ambient_temp_c, 2),
        busbar_derating_factor=round(derating_factor, 4),
        derated_busbar_amps=round(derated_amps, 2),
        passes_busbar_ampacity=passes_ampacity,
        checks_failed=checks_failed,
        status="VERIFIED" if not checks_failed else "FAILED",
        advisory_only=True,
    )


# ============================================================================
# v1.2 HARDENED & TRACEABLE ELECTRICAL VALIDATION ENGINE
# ============================================================================

_IEEE_519_VOLTAGE_THD_LIMITS: dict[str, float] = {
    "<=1kV": 8.0,
    "1kV-69kV": 5.0,
    "69kV-161kV": 2.5,
}


def _ieee_519_current_tdd_limit(voltage_class: str, isc_il_ratio: float) -> float:
    """Derive synthetic DC-001 TDD limit structured on IEEE 519 voltage-class / Isc:IL bands."""
    if voltage_class == "69kV-161kV":
        if isc_il_ratio < 20:
            return 2.5
        if isc_il_ratio < 50:
            return 4.0
        if isc_il_ratio < 100:
            return 6.0
        if isc_il_ratio < 1000:
            return 7.5
        return 10.0
    # <=1kV and 1kV-69kV general distribution table bands
    if isc_il_ratio < 20:
        return 5.0
    if isc_il_ratio < 50:
        return 8.0
    if isc_il_ratio < 100:
        return 12.0
    if isc_il_ratio < 1000:
        return 15.0
    return 20.0


_ENCLOSURE_DERATING_FACTORS: dict[str, float] = {
    "OPEN": 1.0,
    "NEMA_1": 1.0,
    "NEMA_3R": 0.96,
    "NEMA_12": 0.92,
    "NEMA_4X": 0.90,
}


class CalculationCheckRecord(BaseModel):
    """Traceable per-check engineering calculation record."""

    model_config = ConfigDict(extra="forbid")

    check_name: str
    equation: str
    calculated_value: float | str
    limit_value: float | str
    unit: str
    passed: bool
    classification: str  # SYNTHETIC_DC001_SPEC | INDUSTRY_FRAMEWORK_GUIDANCE
    assumptions: list[str]
    notes: str


class ValidatedElectricalCalcInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(..., min_length=1)
    # Redundancy & capacity
    total_modules: int = Field(..., ge=2)
    module_capacity_kw: float = Field(..., gt=0.0)
    required_capacity_kw: float = Field(..., gt=0.0)
    line_voltage_v: float = Field(480.0, gt=0.0)
    power_factor: float = Field(0.95, gt=0.5, le=1.0)
    ups_efficiency_pct: float = Field(96.0, gt=50.0, le=100.0)
    min_remaining_margin_pct: float = Field(15.0, ge=0.0, le=50.0)
    maintenance_operating_condition: bool = False
    single_point_of_failure_risk: bool = False
    # Harmonics (class + Isc/IL band)
    pcc_location: str = Field(..., min_length=1)
    voltage_class: str = Field(..., pattern="^(<=1kV|1kV-69kV|69kV-161kV)$")
    isc_il_ratio: float = Field(..., gt=0.0)
    voltage_thd_pct: float = Field(..., ge=0.0, le=100.0)
    current_tdd_pct: float = Field(..., ge=0.0, le=100.0)
    # Fault current & study completeness (fail-closed: default False)
    available_fault_current_ka: float = Field(..., gt=0.0)
    switchgear_aic_rating_ka: float = Field(..., gt=0.0)
    project_reserve_margin_pct: float = Field(10.0, ge=0.0, le=50.0)
    short_time_withstand_verified: bool = False
    peak_withstand_verified: bool = False
    coordination_study_verified: bool = False
    arc_flash_study_verified: bool = False
    # Busbar derating
    ambient_temp_c: float = Field(40.0, ge=-20.0, le=75.0)
    busbar_rated_temp_c: float = Field(40.0, gt=0.0, le=75.0)
    busbar_rated_amps: float = Field(..., gt=0.0)
    derating_pct_per_deg_c: float = Field(1.0, ge=0.0, le=5.0)
    altitude_m: float = Field(150.0, ge=0.0, le=5000.0)
    enclosure_type: str = Field("NEMA_1", pattern="^(OPEN|NEMA_1|NEMA_3R|NEMA_12|NEMA_4X)$")
    manufacturer_curve_factor: float = Field(1.0, gt=0.0, le=1.2)


class ValidatedElectricalCalcResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str
    installed_capacity_kw: float
    required_capacity_kw: float
    post_failure_capacity_kw: float
    remaining_margin_pct: float
    loading_pct: float
    apparent_power_kva: float
    line_current_amps: float
    ups_heat_loss_kw: float
    maintenance_operating_condition: bool
    single_point_of_failure_risk: bool
    pcc_location: str
    voltage_class: str
    isc_il_ratio: float
    derived_voltage_thd_limit_pct: float
    derived_current_tdd_limit_pct: float
    fault_suitability_pass: bool
    fault_reserve_margin_pct: float
    all_fault_studies_verified: bool
    busbar_derating_factor: float
    derated_busbar_amps: float
    checks: list[CalculationCheckRecord]
    checks_failed: list[str]
    status: str  # VERIFIED | FAILED
    engine_version: str = "1.4.0-validated"
    calculation_provenance: str = "deterministic-backend-v1.4"
    advisory_only: bool = True


def calculate_validated_electrical(
    inp: ValidatedElectricalCalcInput,
) -> ValidatedElectricalCalcResult:
    """v1.2 hardened electrical validation with traceable per-check records and assumptions."""
    installed_kw = inp.total_modules * inp.module_capacity_kw
    # Maintenance mode removes an extra module beyond N+1 contingency.
    active_modules = (
        inp.total_modules - 2
        if (inp.maintenance_operating_condition and inp.total_modules > 2)
        else inp.total_modules - 1
    )
    post_failure_kw = active_modules * inp.module_capacity_kw
    remaining_margin_pct = ((post_failure_kw - inp.required_capacity_kw) / post_failure_kw) * 100.0
    loading_pct = (inp.required_capacity_kw / post_failure_kw) * 100.0
    apparent_power_kva = inp.required_capacity_kw / inp.power_factor
    line_current_a = (inp.required_capacity_kw * 1000.0) / (
        math.sqrt(3.0) * inp.line_voltage_v * inp.power_factor
    )
    eta = inp.ups_efficiency_pct / 100.0
    loss_kw = inp.required_capacity_kw * ((1.0 / eta) - 1.0)

    n1_ok = (
        remaining_margin_pct >= inp.min_remaining_margin_pct
        and loading_pct <= 100.0
        and not inp.single_point_of_failure_risk
    )

    v_thd_limit = _IEEE_519_VOLTAGE_THD_LIMITS[inp.voltage_class]
    i_tdd_limit = _ieee_519_current_tdd_limit(inp.voltage_class, inp.isc_il_ratio)
    v_thd_ok = inp.voltage_thd_pct <= v_thd_limit
    i_tdd_ok = inp.current_tdd_pct <= i_tdd_limit

    fault_suitable = inp.switchgear_aic_rating_ka >= inp.available_fault_current_ka
    fault_reserve_pct = (
        (inp.switchgear_aic_rating_ka - inp.available_fault_current_ka)
        / inp.switchgear_aic_rating_ka
    ) * 100.0
    studies_ok = (
        inp.short_time_withstand_verified
        and inp.peak_withstand_verified
        and inp.coordination_study_verified
        and inp.arc_flash_study_verified
    )
    fault_ok = fault_suitable and studies_ok

    temp_excess = max(0.0, inp.ambient_temp_c - inp.busbar_rated_temp_c)
    f_temp = max(0.0, 1.0 - (temp_excess * (inp.derating_pct_per_deg_c / 100.0)))
    alt_excess_100m = max(0.0, inp.altitude_m - 1000.0) / 100.0
    f_alt = max(0.0, 1.0 - alt_excess_100m * 0.01)
    f_encl = _ENCLOSURE_DERATING_FACTORS[inp.enclosure_type]
    f_total = max(0.0, f_temp * f_alt * f_encl * inp.manufacturer_curve_factor)
    derated_amps = inp.busbar_rated_amps * f_total
    busbar_ok = line_current_a <= derated_amps

    checks = [
        CalculationCheckRecord(
            check_name="N_PLUS_1_CAPACITY_AND_PATH",
            equation="margin% = (post_failure_kw - required_kw) / post_failure_kw * 100",
            calculated_value=round(remaining_margin_pct, 2),
            limit_value=round(inp.min_remaining_margin_pct, 2),
            unit="%",
            passed=n1_ok,
            classification="SYNTHETIC_DC001_SPEC",
            assumptions=[
                "Uniform power module capacities.",
                "Maintenance condition removes one additional module when total_modules > 2.",
                "Equipment N+1 does not guarantee path-level resilience if single_point_of_failure_risk=True.",
            ],
            notes=(
                "SPOF risk flagged on distribution path."
                if inp.single_point_of_failure_risk
                else f"Post-failure loading {loading_pct:.1f}% ({apparent_power_kva:.1f} kVA)."
            ),
        ),
        CalculationCheckRecord(
            check_name="HARMONICS_VOLTAGE_THD",
            equation="V_THD <= limit(voltage_class)",
            calculated_value=round(inp.voltage_thd_pct, 2),
            limit_value=v_thd_limit,
            unit="%",
            passed=v_thd_ok,
            classification="INDUSTRY_FRAMEWORK_GUIDANCE",
            assumptions=[
                f"PCC location: {inp.pcc_location}.",
                f"Voltage class band: {inp.voltage_class}.",
            ],
            notes="Verify site-specific utility interconnection harmonic agreement.",
        ),
        CalculationCheckRecord(
            check_name="HARMONICS_CURRENT_TDD",
            equation="I_TDD <= limit(voltage_class, Isc/IL)",
            calculated_value=round(inp.current_tdd_pct, 2),
            limit_value=i_tdd_limit,
            unit="%",
            passed=i_tdd_ok,
            classification="INDUSTRY_FRAMEWORK_GUIDANCE",
            assumptions=[
                f"Isc/IL ratio = {inp.isc_il_ratio:.1f} at PCC '{inp.pcc_location}'.",
                f"Voltage class band: {inp.voltage_class}.",
            ],
            notes="Band derived from IEEE 519 table structure; synthetic project verification.",
        ),
        CalculationCheckRecord(
            check_name="SHORT_CIRCUIT_SUITABILITY_AND_STUDIES",
            equation="AIC_kA >= I_fault_kA AND all required engineering studies verified",
            calculated_value=round(inp.switchgear_aic_rating_ka - inp.available_fault_current_ka, 2),
            limit_value=0.0,
            unit="kA",
            passed=fault_ok,
            classification="INDUSTRY_FRAMEWORK_GUIDANCE",
            assumptions=[
                "Fixed 15% fault margin is NOT treated as a universal regulatory standard.",
                f"Reported project reserve ({fault_reserve_pct:.2f}%) is informational vs. {inp.project_reserve_margin_pct:.1f}% target.",
            ],
            notes=(
                "All 4 fault/coordination/arc-flash studies verified."
                if studies_ok
                else "One or more required studies (short-time/peak withstand, coordination, arc flash) unverified."
            ),
        ),
        CalculationCheckRecord(
            check_name="BUSBAR_COMBINED_DERATING",
            equation="I_derated = I_rated * f_temp * f_alt * f_encl * f_mfg",
            calculated_value=round(line_current_a, 2),
            limit_value=round(derated_amps, 2),
            unit="A",
            passed=busbar_ok,
            classification="SYNTHETIC_DC001_SPEC",
            assumptions=[
                f"f_temp={f_temp:.3f} (above {inp.busbar_rated_temp_c}°C), f_alt={f_alt:.3f} ({inp.altitude_m} m).",
                f"f_encl={f_encl:.2f} ({inp.enclosure_type}), f_mfg={inp.manufacturer_curve_factor:.2f}.",
            ],
            notes="Confirm final ampacity with switchgear OEM certified temperature-rise curves.",
        ),
    ]

    checks_failed = [c.check_name for c in checks if not c.passed]

    return ValidatedElectricalCalcResult(
        asset_id=inp.asset_id,
        installed_capacity_kw=round(installed_kw, 2),
        required_capacity_kw=round(inp.required_capacity_kw, 2),
        post_failure_capacity_kw=round(post_failure_kw, 2),
        remaining_margin_pct=round(remaining_margin_pct, 2),
        loading_pct=round(loading_pct, 2),
        apparent_power_kva=round(apparent_power_kva, 2),
        line_current_amps=round(line_current_a, 2),
        ups_heat_loss_kw=round(loss_kw, 2),
        maintenance_operating_condition=inp.maintenance_operating_condition,
        single_point_of_failure_risk=inp.single_point_of_failure_risk,
        pcc_location=inp.pcc_location,
        voltage_class=inp.voltage_class,
        isc_il_ratio=round(inp.isc_il_ratio, 2),
        derived_voltage_thd_limit_pct=v_thd_limit,
        derived_current_tdd_limit_pct=i_tdd_limit,
        fault_suitability_pass=fault_suitable,
        fault_reserve_margin_pct=round(fault_reserve_pct, 2),
        all_fault_studies_verified=studies_ok,
        busbar_derating_factor=round(f_total, 4),
        derated_busbar_amps=round(derated_amps, 2),
        checks=checks,
        checks_failed=checks_failed,
        status="VERIFIED" if not checks_failed else "FAILED",
        advisory_only=True,
    )
