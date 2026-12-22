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
