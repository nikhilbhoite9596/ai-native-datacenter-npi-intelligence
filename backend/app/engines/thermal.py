"""Phase 3 Deterministic Thermal & Direct-to-Chip Liquid Cooling Calculation Engine."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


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
