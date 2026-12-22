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
