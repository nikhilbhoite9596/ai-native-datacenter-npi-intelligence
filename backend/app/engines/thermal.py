"""Phase 3 Deterministic Thermal & Direct-to-Chip Liquid Cooling Calculation Engine."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ASHRAEWaterClass(str, Enum):
    W17 = "W17"
    W27 = "W27"
    W32 = "W32"
    W45 = "W45"


ASHRAE_CLASS_MAX_SUPPLY_TEMP_C: dict[ASHRAEWaterClass, float] = {
    ASHRAEWaterClass.W17: 17.0,
    ASHRAEWaterClass.W27: 27.0,
    ASHRAEWaterClass.W32: 32.0,
    ASHRAEWaterClass.W45: 45.0,
}


class ThermalCalcInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(..., min_length=1)
    rack_heat_load_kw: float = Field(..., gt=0)
    cdu_rated_capacity_kw: float = Field(..., gt=0)
    supply_temp_c: float = Field(..., ge=5.0, le=60.0)
    delta_t_c: float = Field(..., gt=0.5, le=30.0)
    coolant_cp_kj_per_kg_k: float = Field(4.18, gt=1.0, le=5.0)
    coolant_density_kg_per_l: float = Field(0.997, gt=0.5, le=1.5)
    max_supply_temp_c: float = Field(32.0, description="ASHRAE W32 synthetic upper limit.")
    min_capacity_margin_pct: float = Field(15.0, ge=0.0, le=50.0)


class ThermalCalcResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str
    return_temp_c: float
    required_flow_lpm: float
    cooling_margin_kw: float
    cooling_margin_pct: float
    passes_supply_temp: bool
    passes_capacity_margin: bool
    status: str  # VERIFIED | FAILED
    advisory_only: bool = True


def calculate_thermal_envelope(inp: ThermalCalcInput) -> ThermalCalcResult:
    return_temp = inp.supply_temp_c + inp.delta_t_c
    # Q (kW = kJ/s) = m_dot (kg/s) * cp (kJ/kg-K) * delta_T (K)
    mass_flow_kg_s = inp.rack_heat_load_kw / (inp.coolant_cp_kj_per_kg_k * inp.delta_t_c)
    flow_lpm = (mass_flow_kg_s / inp.coolant_density_kg_per_l) * 60.0

    margin_kw = inp.cdu_rated_capacity_kw - inp.rack_heat_load_kw
    margin_pct = (margin_kw / inp.cdu_rated_capacity_kw) * 100.0

    passes_temp = inp.supply_temp_c <= inp.max_supply_temp_c
    passes_margin = margin_pct >= inp.min_capacity_margin_pct

    return ThermalCalcResult(
        asset_id=inp.asset_id,
        return_temp_c=round(return_temp, 2),
        required_flow_lpm=round(flow_lpm, 2),
        cooling_margin_kw=round(margin_kw, 2),
        cooling_margin_pct=round(margin_pct, 2),
        passes_supply_temp=passes_temp,
        passes_capacity_margin=passes_margin,
        status="VERIFIED" if (passes_temp and passes_margin) else "FAILED",
        advisory_only=True,
    )


class AdvancedThermalCalcInput(ThermalCalcInput):
    """Extended v1.1 liquid-cooling input with ASHRAE class, pump head, and leak-test decay."""

    ashrae_class: ASHRAEWaterClass = ASHRAEWaterClass.W32
    secondary_loop_dp_kpa: float = Field(..., ge=0.0)
    pump_rated_head_kpa: float = Field(..., gt=0.0)
    min_pump_head_margin_pct: float = Field(15.0, ge=0.0, le=50.0)
    leak_test_initial_pressure_kpa: float = Field(..., gt=0.0)
    leak_test_final_pressure_kpa: float = Field(..., ge=0.0)
    leak_test_hold_minutes: float = Field(..., gt=0.0)
    max_pressure_decay_kpa: float = Field(2.0, ge=0.0)
    max_pressure_decay_rate_kpa_per_hr: float = Field(1.0, ge=0.0)
    leak_test_medium: str = Field("HYDROSTATIC", pattern="^(HYDROSTATIC|PNEUMATIC)$")


class AdvancedThermalCalcResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base: ThermalCalcResult
    ashrae_class: ASHRAEWaterClass
    class_max_supply_temp_c: float
    passes_ashrae_class_temp: bool
    secondary_loop_dp_kpa: float
    pump_rated_head_kpa: float
    pump_head_margin_kpa: float
    pump_head_margin_pct: float
    passes_pump_head_margin: bool
    leak_test_medium: str
    pressure_decay_kpa: float
    pressure_decay_rate_kpa_per_hr: float
    passes_leak_test: bool
    checks_failed: list[str]
    status: str  # VERIFIED | FAILED
    engine_version: str = "1.4.0-validated"
    calculation_provenance: str = "deterministic-backend-v1.4"
    advisory_only: bool = True


def calculate_advanced_thermal(inp: AdvancedThermalCalcInput) -> AdvancedThermalCalcResult:
    """Evaluate thermal envelope, ASHRAE liquid class, pump head margin, and leak-test decay."""
    class_limit_c = ASHRAE_CLASS_MAX_SUPPLY_TEMP_C[inp.ashrae_class]
    base_inp = ThermalCalcInput(
        asset_id=inp.asset_id,
        rack_heat_load_kw=inp.rack_heat_load_kw,
        cdu_rated_capacity_kw=inp.cdu_rated_capacity_kw,
        supply_temp_c=inp.supply_temp_c,
        delta_t_c=inp.delta_t_c,
        coolant_cp_kj_per_kg_k=inp.coolant_cp_kj_per_kg_k,
        coolant_density_kg_per_l=inp.coolant_density_kg_per_l,
        max_supply_temp_c=class_limit_c,
        min_capacity_margin_pct=inp.min_capacity_margin_pct,
    )
    base = calculate_thermal_envelope(base_inp)

    passes_ashrae = inp.supply_temp_c <= class_limit_c

    pump_margin_kpa = inp.pump_rated_head_kpa - inp.secondary_loop_dp_kpa
    pump_margin_pct = (pump_margin_kpa / inp.pump_rated_head_kpa) * 100.0
    passes_pump = pump_margin_pct >= inp.min_pump_head_margin_pct

    pressure_decay_kpa = inp.leak_test_initial_pressure_kpa - inp.leak_test_final_pressure_kpa
    hold_hours = inp.leak_test_hold_minutes / 60.0
    decay_rate_per_hr = pressure_decay_kpa / hold_hours
    passes_leak = (
        0.0 <= pressure_decay_kpa <= inp.max_pressure_decay_kpa
        and decay_rate_per_hr <= inp.max_pressure_decay_rate_kpa_per_hr
    )

    checks_failed: list[str] = []
    if not passes_ashrae:
        checks_failed.append("ASHRAE_SUPPLY_TEMP")
    if not base.passes_capacity_margin:
        checks_failed.append("CDU_CAPACITY_MARGIN")
    if not passes_pump:
        checks_failed.append("PUMP_HEAD_MARGIN")
    if not passes_leak:
        checks_failed.append("LEAK_TEST_DECAY")

    return AdvancedThermalCalcResult(
        base=base,
        ashrae_class=inp.ashrae_class,
        class_max_supply_temp_c=round(class_limit_c, 2),
        passes_ashrae_class_temp=passes_ashrae,
        secondary_loop_dp_kpa=round(inp.secondary_loop_dp_kpa, 2),
        pump_rated_head_kpa=round(inp.pump_rated_head_kpa, 2),
        pump_head_margin_kpa=round(pump_margin_kpa, 2),
        pump_head_margin_pct=round(pump_margin_pct, 2),
        passes_pump_head_margin=passes_pump,
        leak_test_medium=inp.leak_test_medium,
        pressure_decay_kpa=round(pressure_decay_kpa, 3),
        pressure_decay_rate_kpa_per_hr=round(decay_rate_per_hr, 3),
        passes_leak_test=passes_leak,
        checks_failed=checks_failed,
        status="VERIFIED" if not checks_failed else "FAILED",
        advisory_only=True,
    )


# ============================================================================
# v1.2 HARDENED & TRACEABLE THERMAL / LIQUID-COOLING VALIDATION ENGINE
# ============================================================================


def _water_cp_kj_per_kg_k(mean_temp_c: float) -> float:
    """Pure-water Cp(T) polynomial approximation valid over 5-60 degC (non-glycol)."""
    dt = mean_temp_c - 32.0
    return 4.178 + 0.000028 * (dt * dt)


def _water_density_kg_per_l(mean_temp_c: float) -> float:
    """Pure-water density(T) polynomial approximation valid over 5-60 degC (non-glycol)."""
    return 1.0003 - 0.00005 * mean_temp_c - 0.0000039 * (mean_temp_c * mean_temp_c)


class ThermalCheckRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_name: str
    equation: str
    calculated_value: float | str
    limit_value: float | str
    unit: str
    passed: bool
    classification: str
    assumptions: list[str]
    notes: str


class ValidatedThermalCalcInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(..., min_length=1)
    ashrae_class: ASHRAEWaterClass = ASHRAEWaterClass.W32
    supply_temp_c: float = Field(..., ge=5.0, le=60.0)
    delta_t_c: float = Field(..., gt=0.5, le=30.0)
    # Explicit load & redundancy distinctions
    connected_load_kw: float = Field(..., gt=0.0)
    design_peak_load_kw: float = Field(..., gt=0.0)
    actual_operating_load_kw: float = Field(..., gt=0.0)
    nominal_cdu_capacity_kw: float = Field(..., gt=0.0)
    available_redundant_capacity_kw: float = Field(..., gt=0.0)
    min_capacity_margin_pct: float = Field(15.0, ge=0.0, le=50.0)
    # Flow verification
    configured_flow_lpm: float = Field(..., gt=0.0)
    # Hydraulic operating point
    loop_dp_kpa: float = Field(..., ge=0.0)
    filter_dp_kpa: float = Field(..., ge=0.0)
    fouling_allowance_kpa: float = Field(..., ge=0.0)
    pump_head_at_required_flow_kpa: float = Field(..., gt=0.0)
    min_pump_head_margin_pct: float = Field(15.0, ge=0.0, le=50.0)
    # Procedure-backed leak test (fail-closed: temp_stabilized defaults to False)
    test_procedure_id: str = Field(..., min_length=1)
    test_medium: str = Field("HYDROSTATIC", pattern="^(HYDROSTATIC|PNEUMATIC)$")
    temp_stabilized: bool = False
    instrument_accuracy_kpa: float = Field(..., ge=0.0)
    leak_test_initial_pressure_kpa: float = Field(..., gt=0.0)
    leak_test_final_pressure_kpa: float = Field(..., ge=0.0)
    hold_duration_min: float = Field(..., gt=0.0)
    max_pressure_decay_kpa: float = Field(2.0, ge=0.0)
    max_pressure_decay_rate_kpa_per_hr: float = Field(1.0, ge=0.0)


class ValidatedThermalCalcResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str
    ashrae_class: ASHRAEWaterClass
    class_max_supply_temp_c: float
    mean_coolant_temp_c: float
    return_temp_c: float
    coolant_cp_kj_per_kg_k: float
    coolant_density_kg_per_l: float
    required_flow_lpm: float
    configured_flow_lpm: float
    flow_margin_lpm: float
    nominal_cdu_capacity_kw: float
    available_redundant_capacity_kw: float
    connected_load_kw: float
    design_peak_load_kw: float
    actual_operating_load_kw: float
    redundant_margin_pct: float
    total_system_dp_kpa: float
    pump_head_margin_kpa: float
    pump_head_margin_pct: float
    pressure_decay_kpa: float
    pressure_decay_rate_kpa_per_hr: float
    checks: list[ThermalCheckRecord]
    checks_failed: list[str]
    status: str  # VERIFIED | FAILED
    engine_version: str = "1.4.0-validated"
    calculation_provenance: str = "deterministic-backend-v1.4"
    advisory_only: bool = True


def calculate_validated_thermal(inp: ValidatedThermalCalcInput) -> ValidatedThermalCalcResult:
    """v1.2 hardened liquid-cooling validation with temp-dependent fluid properties & procedure checks."""
    class_limit_c = ASHRAE_CLASS_MAX_SUPPLY_TEMP_C[inp.ashrae_class]
    return_temp_c = inp.supply_temp_c + inp.delta_t_c
    mean_temp_c = inp.supply_temp_c + (inp.delta_t_c / 2.0)
    cp = _water_cp_kj_per_kg_k(mean_temp_c)
    rho = _water_density_kg_per_l(mean_temp_c)

    mass_flow_kg_s = inp.design_peak_load_kw / (cp * inp.delta_t_c)
    required_flow_lpm = (mass_flow_kg_s / rho) * 60.0
    flow_margin_lpm = inp.configured_flow_lpm - required_flow_lpm
    flow_ok = inp.configured_flow_lpm >= required_flow_lpm

    temp_ok = inp.supply_temp_c <= class_limit_c
    redundant_margin_pct = (
        (inp.available_redundant_capacity_kw - inp.design_peak_load_kw)
        / inp.available_redundant_capacity_kw
    ) * 100.0
    cap_ok = (
        inp.available_redundant_capacity_kw >= inp.design_peak_load_kw
        and redundant_margin_pct >= inp.min_capacity_margin_pct
    )

    total_dp_kpa = inp.loop_dp_kpa + inp.filter_dp_kpa + inp.fouling_allowance_kpa
    pump_margin_kpa = inp.pump_head_at_required_flow_kpa - total_dp_kpa
    pump_margin_pct = (pump_margin_kpa / inp.pump_head_at_required_flow_kpa) * 100.0
    pump_ok = pump_margin_pct >= inp.min_pump_head_margin_pct

    decay_kpa = inp.leak_test_initial_pressure_kpa - inp.leak_test_final_pressure_kpa
    hold_hr = inp.hold_duration_min / 60.0
    decay_rate_hr = decay_kpa / hold_hr
    accuracy_ok = inp.instrument_accuracy_kpa <= inp.max_pressure_decay_kpa
    leak_ok = (
        inp.temp_stabilized
        and accuracy_ok
        and 0.0 <= decay_kpa <= inp.max_pressure_decay_kpa
        and decay_rate_hr <= inp.max_pressure_decay_rate_kpa_per_hr
    )

    checks = [
        ThermalCheckRecord(
            check_name="ASHRAE_SUPPLY_ENVELOPE",
            equation="T_supply <= T_class_max",
            calculated_value=round(inp.supply_temp_c, 2),
            limit_value=class_limit_c,
            unit="degC",
            passed=temp_ok,
            classification="SYNTHETIC_DC001_SPEC",
            assumptions=[f"ASHRAE class label {inp.ashrae_class.value} upper limit."],
            notes=f"Return temperature {return_temp_c:.2f} degC (mean {mean_temp_c:.2f} degC).",
        ),
        ThermalCheckRecord(
            check_name="FLOW_ENERGY_BALANCE",
            equation="Q = m_dot * Cp(T_mean) * delta_T; configured_LPM >= required_LPM",
            calculated_value=round(inp.configured_flow_lpm, 2),
            limit_value=round(required_flow_lpm, 2),
            unit="LPM",
            passed=flow_ok,
            classification="SYNTHETIC_DC001_SPEC",
            assumptions=[
                f"Pure-water approximation at T_mean={mean_temp_c:.1f} degC: Cp={cp:.4f} kJ/kg-K, rho={rho:.4f} kg/L.",
                "WARNING: Pure-water model only — glycol/PG mixtures require fluid-specific vendor property tables.",
            ],
            notes=f"Flow margin: {flow_margin_lpm:+.2f} LPM for design peak {inp.design_peak_load_kw:.1f} kW.",
        ),
        ThermalCheckRecord(
            check_name="CDU_REDUNDANT_CAPACITY",
            equation="margin% = (avail_redundant_kW - design_peak_kW) / avail_redundant_kW * 100",
            calculated_value=round(redundant_margin_pct, 2),
            limit_value=round(inp.min_capacity_margin_pct, 2),
            unit="%",
            passed=cap_ok,
            classification="SYNTHETIC_DC001_SPEC",
            assumptions=[
                f"Nominal CDU: {inp.nominal_cdu_capacity_kw:.1f} kW vs. N+1 available: {inp.available_redundant_capacity_kw:.1f} kW.",
                f"Connected: {inp.connected_load_kw:.1f} kW | Design Peak: {inp.design_peak_load_kw:.1f} kW | Actual: {inp.actual_operating_load_kw:.1f} kW.",
            ],
            notes="Evaluated against post-failure N+1 CDU capacity.",
        ),
        ThermalCheckRecord(
            check_name="PRESSURE_HEAD_MARGIN_ASSESSMENT",
            equation="margin% = (pump_head - (loop_dp + filter_dp + fouling_dp)) / pump_head * 100",
            calculated_value=round(pump_margin_pct, 2),
            limit_value=round(inp.min_pump_head_margin_pct, 2),
            unit="%",
            passed=pump_ok,
            classification="SYNTHETIC_DC001_SPEC",
            assumptions=[
                f"Total resistance = {inp.loop_dp_kpa:.1f} + {inp.filter_dp_kpa:.1f} + {inp.fouling_allowance_kpa:.1f} = {total_dp_kpa:.1f} kPa.",
                "Pressure-Head Margin Assessment only — NOT a full pump-curve operating-point intersection or NPSH check.",
            ],
            notes=f"Available pressure-head margin: {pump_margin_kpa:+.2f} kPa (verify OEM pump curve).",
        ),
        ThermalCheckRecord(
            check_name="LEAK_TEST_PROCEDURE",
            equation="temp_stabilized AND gauge_acc<=max_decay AND 0<=delta_P<=max_decay AND rate<=max_rate",
            calculated_value=round(decay_kpa, 3),
            limit_value=round(inp.max_pressure_decay_kpa, 3),
            unit="kPa",
            passed=leak_ok,
            classification="SYNTHETIC_DC001_SPEC",
            assumptions=[
                f"Procedure ID: {inp.test_procedure_id} ({inp.test_medium}).",
                f"Temperature stabilized: {inp.temp_stabilized}; gauge accuracy: {inp.instrument_accuracy_kpa:.3f} kPa.",
            ],
            notes=(
                "Fail-closed: thermal stabilization incomplete."
                if not inp.temp_stabilized
                else (
                    "Fail-closed: gauge accuracy exceeds decay tolerance."
                    if not accuracy_ok
                    else f"Decay rate: {decay_rate_hr:.3f} kPa/hr over {inp.hold_duration_min:.0f} min."
                )
            ),
        ),
    ]

    checks_failed = [c.check_name for c in checks if not c.passed]

    return ValidatedThermalCalcResult(
        asset_id=inp.asset_id,
        ashrae_class=inp.ashrae_class,
        class_max_supply_temp_c=round(class_limit_c, 2),
        mean_coolant_temp_c=round(mean_temp_c, 2),
        return_temp_c=round(return_temp_c, 2),
        coolant_cp_kj_per_kg_k=round(cp, 4),
        coolant_density_kg_per_l=round(rho, 4),
        required_flow_lpm=round(required_flow_lpm, 2),
        configured_flow_lpm=round(inp.configured_flow_lpm, 2),
        flow_margin_lpm=round(flow_margin_lpm, 2),
        nominal_cdu_capacity_kw=round(inp.nominal_cdu_capacity_kw, 2),
        available_redundant_capacity_kw=round(inp.available_redundant_capacity_kw, 2),
        connected_load_kw=round(inp.connected_load_kw, 2),
        design_peak_load_kw=round(inp.design_peak_load_kw, 2),
        actual_operating_load_kw=round(inp.actual_operating_load_kw, 2),
        redundant_margin_pct=round(redundant_margin_pct, 2),
        total_system_dp_kpa=round(total_dp_kpa, 2),
        pump_head_margin_kpa=round(pump_margin_kpa, 2),
        pump_head_margin_pct=round(pump_margin_pct, 2),
        pressure_decay_kpa=round(decay_kpa, 3),
        pressure_decay_rate_kpa_per_hr=round(decay_rate_hr, 3),
        checks=checks,
        checks_failed=checks_failed,
        status="VERIFIED" if not checks_failed else "FAILED",
        advisory_only=True,
    )


def solve_pump_operating_point(*args: object, **kwargs: object) -> object:
    """Delegate to v1.5.0 mechanical pump-curve vs. system-curve operating-point solver."""
    from app.engines.mechanical import PumpOperatingPointInput, calculate_pump_operating_point

    if args and isinstance(args[0], PumpOperatingPointInput):
        return calculate_pump_operating_point(args[0])
    return calculate_pump_operating_point(PumpOperatingPointInput(**kwargs))  # type: ignore[arg-type]
