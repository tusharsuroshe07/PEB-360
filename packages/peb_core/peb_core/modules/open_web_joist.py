"""SJI Open-Web Steel Joist (K-Series & LH-Series) preliminary sizing & check module."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field

from ..model.schema import CodeCheckItem


class JoistInput(BaseModel):
    span_mm: float = Field(default=12_000.0, ge=3_000.0, le=36_000.0)
    spacing_mm: float = Field(default=1_800.0, ge=600.0, le=3_600.0)
    depth_mm: float | None = Field(default=None, ge=250.0, le=1800.0)
    dead_load_kpa: float = Field(default=0.75, ge=0.0, le=5.0)
    live_load_kpa: float = Field(default=1.50, ge=0.0, le=8.0)
    fy_mpa: float = Field(default=345.0, ge=240.0, le=450.0)
    ll_deflection_denom: float = Field(default=360.0, ge=180.0, le=600.0)
    tl_deflection_denom: float = Field(default=240.0, ge=150.0, le=480.0)


class JoistResult(BaseModel):
    code: str = "SJI"
    series: Literal["K-Series", "LH-Series"]
    suggested_designation: str
    status: Literal["PASS", "FAIL"]
    depth_mm: float
    depth_to_span_ratio: float
    factored_load_kn_per_m: float
    service_ll_kn_per_m: float
    service_tl_kn_per_m: float
    moment_demand_knm: float
    chord_force_kn: float
    end_shear_kn: float
    est_self_weight_kg_per_m: float
    ll_deflection_mm: float
    allow_ll_deflection_mm: float
    max_ratio: float
    checks: list[CodeCheckItem]


def design_sji_joist(inp: JoistInput) -> JoistResult:
    """Preliminary SJI LRFD open-web Warren joist sizing & designation selector."""
    L = inp.span_mm
    l_m = L / 1000.0
    trib_m = inp.spacing_mm / 1000.0

    # K-Series up to ~18 m (depth 8"–30"), LH-Series beyond (depth 18"–48")
    series: Literal["K-Series", "LH-Series"] = "K-Series" if l_m <= 18.0 else "LH-Series"

    # Standard depth selection ~ L/20 (rounded to 50 mm; SJI K/LH inches approx)
    depth_mm = inp.depth_mm if inp.depth_mm is not None else max(300.0, math.ceil((L / 20.0) / 50.0) * 50.0)
    d_in = int(round(depth_mm / 25.4))

    # Approximate self-weight of joist (kg/m) scaled with span & load
    est_sw_kg_m = max(9.0, 0.55 * (l_m ** 1.08) + 2.2 * inp.live_load_kpa * trib_m)
    sw_kn_m = est_sw_kg_m * 9.81 / 1000.0

    w_d = inp.dead_load_kpa * trib_m + sw_kn_m
    w_l = inp.live_load_kpa * trib_m
    w_u = 1.2 * w_d + 1.6 * w_l  # LRFD (ASCE 7 / SJI 45th Ed.)

    m_u = w_u * (l_m ** 2) / 8.0
    v_u = 0.5 * w_u * l_m
    d_eff_m = max(0.20, (depth_mm - 50.0) / 1000.0)
    chord_force_kn = m_u / d_eff_m

    # Approximate equivalent moment of inertia of SJI joist (SJI standard empirical formula)
    # I_j ≈ 26.767 * W_LL_plf * L_ft^3 * 1e-6 (in^4) — derived directly from L/360 deflection limit!
    # Using double-angle chord sizing check: estimate required chord area for phi_t = 0.90
    req_chord_area_mm2 = (chord_force_kn * 1000.0) / (0.90 * inp.fy_mpa)
    i_eff_mm4 = 2.0 * req_chord_area_mm2 * ((0.5 * (depth_mm - 50.0)) ** 2) * 1.15  # 1.15 accounts for web stiffness

    e_mpa = 200_000.0
    ll_defl_mm = (5.0 / 384.0) * w_l * (L ** 4) / max(e_mpa * i_eff_mm4, 1e-6)
    tl_defl_mm = (5.0 / 384.0) * (w_d + w_l) * (L ** 4) / max(e_mpa * i_eff_mm4, 1e-6)
    allow_ll = L / inp.ll_deflection_denom
    allow_tl = L / inp.tl_deflection_denom

    # Pick representative SJI chord designation index based on demand
    k_idx = max(3, min(12, int(math.ceil(w_u / 2.2))))
    designation = f"{d_in}K{k_idx}" if series == "K-Series" else f"{d_in}LH{k_idx:02d}"

    # Depth-to-span check (SJI max L/d <= 24 for roof / L/20 typical floor)
    l_over_d = L / depth_mm
    ld_ratio = l_over_d / 24.0
    ll_rat = ll_defl_mm / allow_ll
    tl_rat = tl_defl_mm / allow_tl
    max_rat = max(ld_ratio, ll_rat, tl_rat)

    checks = [
        CodeCheckItem(
            check_name="Span / Depth Ratio",
            clause="SJI 45th Ed. Sec. 4",
            demand=round(l_over_d, 1),
            capacity=24.0,
            unit="L/d",
            ratio=round(ld_ratio, 4),
            status="PASS" if ld_ratio <= 1.0 else "FAIL",
            notes=f"{series} preliminary depth = {depth_mm:.0f} mm ({d_in} in)",
        ),
        CodeCheckItem(
            check_name="Live Load Deflection",
            clause=f"SJI / IBC L/{inp.ll_deflection_denom:.0f}",
            demand=round(ll_defl_mm, 2),
            capacity=round(allow_ll, 2),
            unit="mm",
            ratio=round(ll_rat, 4),
            status="PASS" if ll_rat <= 1.0 else "FAIL",
            notes=f"Est. chord area {req_chord_area_mm2:.0f} mm² (φ=0.90, Fy={inp.fy_mpa:.0f} MPa)",
        ),
        CodeCheckItem(
            check_name="Total Load Deflection",
            clause=f"SJI / IBC L/{inp.tl_deflection_denom:.0f}",
            demand=round(tl_defl_mm, 2),
            capacity=round(allow_tl, 2),
            unit="mm",
            ratio=round(tl_rat, 4),
            status="PASS" if tl_rat <= 1.0 else "FAIL",
            notes="Verify final web diagonal welding & bridging against SJI manufacturer load tables",
        ),
    ]

    return JoistResult(
        series=series,
        suggested_designation=designation,
        status="PASS" if max_rat <= 1.0 else "FAIL",
        depth_mm=round(depth_mm, 1),
        depth_to_span_ratio=round(l_over_d, 1),
        factored_load_kn_per_m=round(w_u, 2),
        service_ll_kn_per_m=round(w_l, 2),
        service_tl_kn_per_m=round(w_d + w_l, 2),
        moment_demand_knm=round(m_u, 2),
        chord_force_kn=round(chord_force_kn, 2),
        end_shear_kn=round(v_u, 2),
        est_self_weight_kg_per_m=round(est_sw_kg_m, 1),
        ll_deflection_mm=round(ll_defl_mm, 2),
        allow_ll_deflection_mm=round(allow_ll, 2),
        max_ratio=round(max_rat, 4),
        checks=checks,
    )
