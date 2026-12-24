"""Cold-formed light-gauge steel purlin/girt checker for AISI S100 (LRFD) & IS 801:1975 (WSM)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field

from ..model.schema import CodeCheckItem


class ColdFormedInput(BaseModel):
    code: Literal["AISI", "IS801"] = "AISI"
    profile: Literal["Z", "C"] = "Z"
    span_mm: float = Field(default=7500.0, ge=1500.0, le=15000.0)
    spacing_mm: float = Field(default=1500.0, ge=500.0, le=3000.0)
    continuous_spans: Literal[1, 2] = 2
    depth_mm: float = Field(default=200.0, ge=75.0, le=400.0)
    flange_width_mm: float = Field(default=75.0, ge=35.0, le=150.0)
    lip_depth_mm: float = Field(default=20.0, ge=8.0, le=40.0)
    thickness_mm: float = Field(default=2.0, ge=0.8, le=6.0)
    fy_mpa: float = Field(default=345.0, ge=200.0, le=550.0)
    e_mpa: float = Field(default=203_000.0, gt=0)
    dead_load_kpa: float = Field(default=0.15, ge=0.0, le=3.0)
    live_load_kpa: float = Field(default=0.75, ge=0.0, le=5.0)
    wind_uplift_kpa: float = Field(default=1.00, ge=0.0, le=5.0)
    deflection_denominator: float = Field(default=180.0, ge=100.0, le=600.0)


class ColdFormedResult(BaseModel):
    code: str
    designation: str
    status: Literal["PASS", "FAIL"]
    gross_area_mm2: float
    ix_mm4: float
    z_gross_mm3: float
    z_eff_mm3: float
    weight_kg_per_m: float
    max_ratio: float
    moment_demand_knm: float
    moment_capacity_knm: float
    shear_demand_kn: float
    shear_capacity_kn: float
    deflection_mm: float
    allowable_deflection_mm: float
    checks: list[CodeCheckItem]


def _winter_beff(width: float, t: float, f_stress: float, e_mpa: float, k: float = 4.0) -> float:
    """Winter effective width equation shared by AISI S100 & IS 801:1975 concepts."""
    w_t = width / t
    f_cr = k * (math.pi ** 2) * e_mpa / (12.0 * (1.0 - 0.3 ** 2) * (w_t ** 2))
    lam = math.sqrt(f_stress / max(f_cr, 1e-6))
    if lam <= 0.673:
        return width
    rho = min(1.0, (1.0 - 0.22 / lam) / lam)
    return width * rho


def design_cold_formed_member(inp: ColdFormedInput) -> ColdFormedResult:
    d = inp.depth_mm
    b = inp.flange_width_mm
    c = inp.lip_depth_mm
    t = inp.thickness_mm
    fy = inp.fy_mpa
    e = inp.e_mpa

    # Midline gross geometry (identical strong-axis properties for symmetric Z & C)
    h_w = d - t
    b_f = b - t
    c_l = c - 0.5 * t
    area = t * (h_w + 2.0 * b_f + 2.0 * c_l)
    y_fl = 0.5 * h_w
    ix = (
        (t * (h_w ** 3)) / 12.0
        + 2.0 * ((b_f * (t ** 3)) / 12.0 + b_f * t * (y_fl ** 2))
        + 2.0 * ((t * (c_l ** 3)) / 12.0 + c_l * t * ((y_fl - 0.5 * c_l) ** 2))
    )
    z_gross = ix / (0.5 * d)
    wt_kg_m = area * 1e-6 * 7850.0

    # Local buckling effective compression flange (Winter's formula, k=4.0 stiffened)
    f_ref = fy if inp.code == "AISI" else 0.60 * fy
    b_eff = _winter_beff(b - 2.0 * t, t, f_ref, e, k=4.0)
    b_loss = max(0.0, (b - 2.0 * t) - b_eff)
    # Approximate effective modulus reduction due to flange local buckling
    i_eff = max(0.45 * ix, ix - b_loss * t * (y_fl ** 2) * 0.85)
    z_eff = i_eff / (0.5 * d)

    # Loads per mm length (tributary spacing)
    trib = inp.spacing_mm
    w_d = inp.dead_load_kpa * 1e-3 * trib
    w_l = inp.live_load_kpa * 1e-3 * trib
    w_w = inp.wind_uplift_kpa * 1e-3 * trib

    if inp.code == "AISI":
        # LRFD factored combos (ASCE 7 / AISI S100)
        w_gov = max(1.2 * w_d + 1.6 * w_l, abs(0.9 * w_d - 1.0 * w_w))
        phi_b = 0.90
        phi_v = 0.95
        m_cap = phi_b * z_eff * fy
        # Web shear capacity (unstiffened flat web, kv=5.34)
        h_tw = (d - 2.0 * t) / t
        v_cr = (math.pi ** 2) * e * 5.34 / (12.0 * (1.0 - 0.3 ** 2) * (h_tw ** 2))
        tau_n = min(0.60 * fy, math.sqrt(0.60 * fy * v_cr)) if h_tw > math.sqrt(e * 5.34 / fy) else 0.60 * fy
        v_cap = phi_v * (d - 2.0 * t) * t * tau_n
        b_clause = "AISI S100-16 Sec. F3.1 (LRFD)"
        v_clause = "AISI S100-16 Sec. G2.1 (LRFD)"
        note_str = "φb=0.90, φv=0.95, Winter effective width (verify R-factor for uplift bracing)"
    else:
        # IS 801:1975 Working Stress Method (unfactored service loads)
        w_gov = max(w_d + w_l, abs(w_d - w_w))
        fb = 0.60 * fy
        fv = 0.40 * fy
        m_cap = z_eff * fb
        h_tw = (d - 2.0 * t) / t
        f_vcr = min(fv, 83_000.0 * (e / 203_000.0) / max(h_tw ** 2, 1.0) * 100.0)
        v_cap = (d - 2.0 * t) * t * f_vcr
        b_clause = "IS 801:1975 Cl. 6.1 (WSM)"
        v_clause = "IS 801:1975 Cl. 6.4 (WSM)"
        note_str = "fb=0.60 Fy, fv=0.40 Fy, Winter effective width (working stress)"

    L = inp.span_mm
    if inp.continuous_spans == 1:
        m_dem = w_gov * (L ** 2) / 8.0
        v_dem = 0.5 * w_gov * L
        defl_coeff = 5.0 / 384.0
    else:
        m_dem = w_gov * (L ** 2) / 8.0  # hogging at interior support (conservative un-lapped)
        v_dem = 0.625 * w_gov * L
        defl_coeff = 1.0 / 185.0

    # Serviceability deflection under unfactored live load (using gross Ix per cold-formed practice)
    defl = defl_coeff * w_l * (L ** 4) / max(e * ix, 1e-6)
    allow_defl = L / inp.deflection_denominator

    m_rat = m_dem / max(m_cap, 1e-6)
    v_rat = v_dem / max(v_cap, 1e-6)
    d_rat = defl / max(allow_defl, 1e-6)
    max_rat = max(m_rat, v_rat, d_rat)

    checks = [
        CodeCheckItem(
            check_name="Bending (Effective Section)",
            clause=b_clause,
            demand=round(m_dem / 1e6, 2),
            capacity=round(m_cap / 1e6, 2),
            unit="kN·m",
            ratio=round(m_rat, 4),
            status="PASS" if m_rat <= 1.0 else "FAIL",
            notes=f"{note_str}; beff/b={b_eff/(b-2*t):.2f}",
        ),
        CodeCheckItem(
            check_name="Web Shear",
            clause=v_clause,
            demand=round(v_dem / 1000.0, 2),
            capacity=round(v_cap / 1000.0, 2),
            unit="kN",
            ratio=round(v_rat, 4),
            status="PASS" if v_rat <= 1.0 else "FAIL",
            notes=f"h/t={(d-2*t)/t:.1f}",
        ),
        CodeCheckItem(
            check_name="Live Load Deflection",
            clause=f"{inp.code} SLS L/{inp.deflection_denominator:.0f}",
            demand=round(defl, 2),
            capacity=round(allow_defl, 2),
            unit="mm",
            ratio=round(d_rat, 4),
            status="PASS" if d_rat <= 1.0 else "FAIL",
            notes=f"{inp.continuous_spans}-span beam, gross Ix={ix/1e4:.1f} cm⁴",
        ),
    ]

    return ColdFormedResult(
        code=inp.code,
        designation=f"{inp.profile}{d:.0f}x{b:.0f}x{c:.0f}x{t:.1f}",
        status="PASS" if max_rat <= 1.0 else "FAIL",
        gross_area_mm2=round(area, 1),
        ix_mm4=round(ix, 0),
        z_gross_mm3=round(z_gross, 0),
        z_eff_mm3=round(z_eff, 0),
        weight_kg_per_m=round(wt_kg_m, 2),
        max_ratio=round(max_rat, 4),
        moment_demand_knm=round(m_dem / 1e6, 2),
        moment_capacity_knm=round(m_cap / 1e6, 2),
        shear_demand_kn=round(v_dem / 1000.0, 2),
        shear_capacity_kn=round(v_cap / 1000.0, 2),
        deflection_mm=round(defl, 2),
        allowable_deflection_mm=round(allow_defl, 2),
        checks=checks,
    )
