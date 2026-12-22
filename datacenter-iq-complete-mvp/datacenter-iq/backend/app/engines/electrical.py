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
