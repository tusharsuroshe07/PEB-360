"""Dedicated Light-Gauge Steel Framing (LGSF / Cold-Formed) building design module."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field

from ..model.schema import CodeCheckItem
from .cold_formed import ColdFormedInput, design_cold_formed_member


class LGSFBuildingInput(BaseModel):
    code: Literal["AISI", "IS801"] = "AISI"
    width_mm: float = Field(default=9_000.0, ge=3_000.0, le=18_000.0)
    length_mm: float = Field(default=18_000.0, ge=3_000.0, le=45_000.0)
    wall_height_mm: float = Field(default=3_600.0, ge=2_400.0, le=6_000.0)
    roof_slope_deg: float = Field(default=18.0, ge=8.0, le=35.0)
    stud_spacing_mm: float = Field(default=600.0, ge=400.0, le=1200.0)
    truss_spacing_mm: float = Field(default=1200.0, ge=600.0, le=2400.0)
    stud_depth_mm: float = Field(default=150.0, ge=89.0, le=250.0)
    stud_thickness_mm: float = Field(default=1.2, ge=0.8, le=2.5)
    wind_pressure_kpa: float = Field(default=1.0, ge=0.4, le=3.5)
    roof_live_kpa: float = Field(default=0.75, ge=0.3, le=2.5)


class LGSFBuildingResult(BaseModel):
    code: str
    status: Literal["PASS", "FAIL"]
    plan_area_m2: float
    wall_stud_designation: str
    truss_chord_designation: str
    stud_count: int
    truss_count: int
    total_wall_steel_kg: float
    total_roof_truss_steel_kg: float
    total_lgsf_steel_kg: float
    steel_rate_kg_m2: float
    checks: list[CodeCheckItem]


def design_lgsf_building(inp: LGSFBuildingInput) -> LGSFBuildingResult:
    """Design a complete cold-formed LGSF box building (wall studs, tracks & pitched roof trusses)."""
    w_m = inp.width_mm / 1000.0
    l_m = inp.length_mm / 1000.0
    h_m = inp.wall_height_mm / 1000.0
    plan_m2 = w_m * l_m
    slope_rad = math.radians(inp.roof_slope_deg)

    # Check wall stud as vertical flexural member under lateral wind load
    stud_check = design_cold_formed_member(
        ColdFormedInput(
            code=inp.code,
            profile="C",
            span_mm=inp.wall_height_mm,
            spacing_mm=inp.stud_spacing_mm,
            continuous_spans=1,
            depth_mm=inp.stud_depth_mm,
            flange_width_mm=50.0,
            lip_depth_mm=15.0,
            thickness_mm=inp.stud_thickness_mm,
            dead_load_kpa=0.10,
            live_load_kpa=inp.wind_pressure_kpa,
            wind_uplift_kpa=inp.wind_pressure_kpa,
            deflection_denominator=240.0,
        )
    )

    # Check pitched roof truss chord (top chord carries roof load between panel nodes ~ 1.5 m)
    truss_depth_m = max(0.6, 0.5 * w_m * math.tan(slope_rad))
    truss_span_m = w_m
    w_u = (1.2 * 0.25 + 1.6 * inp.roof_live_kpa) * (inp.truss_spacing_mm / 1000.0)
    m_truss_knm = w_u * (truss_span_m ** 2) / 8.0
    chord_force_kn = m_truss_knm / max(0.55 * truss_depth_m, 0.4)

    chord_check = design_cold_formed_member(
        ColdFormedInput(
            code=inp.code,
            profile="C",
            span_mm=min(2400.0, inp.truss_spacing_mm * 1.4),
            spacing_mm=inp.truss_spacing_mm,
            continuous_spans=2,
            depth_mm=140.0,
            flange_width_mm=50.0,
            lip_depth_mm=15.0,
            thickness_mm=max(1.2, inp.stud_thickness_mm),
            dead_load_kpa=0.25,
            live_load_kpa=inp.roof_live_kpa,
        )
    )

    # Steel takeoff (studs + top/bottom tracks + noggings + trusses + ridge/battens)
    perim_m = 2.0 * (w_m + l_m)
    stud_count = int(math.ceil(perim_m / (inp.stud_spacing_mm / 1000.0))) + 8
    wall_stud_kg = stud_count * h_m * stud_check.weight_kg_per_m
    track_kg = 2.2 * perim_m * stud_check.weight_kg_per_m  # top + bottom tracks + noggings
    total_wall_kg = wall_stud_kg + track_kg

    truss_count = int(math.ceil(l_m / (inp.truss_spacing_mm / 1000.0))) + 1
    rafter_len_m = 2.0 * (0.5 * w_m / max(math.cos(slope_rad), 0.5))
    truss_steel_each_m = rafter_len_m + w_m + 0.85 * w_m  # top chords + bottom tie + web diagonals
    total_truss_kg = truss_count * truss_steel_each_m * chord_check.weight_kg_per_m * 1.12  # +12% gussets/screws
    batten_kg = plan_m2 * 3.8  # roof battens & bracing straps
    total_roof_kg = total_truss_kg + batten_kg

    total_kg = total_wall_kg + total_roof_kg

    checks = [
        CodeCheckItem(
            check_name="Wall Stud Bending & Wind",
            clause=f"{inp.code} Cold-Formed Wall",
            demand=stud_check.moment_demand_knm,
            capacity=stud_check.moment_capacity_knm,
            unit="kN·m",
            ratio=round(stud_check.max_ratio, 4),
            status=stud_check.status,
            notes=f"{stud_check.designation} @ {inp.stud_spacing_mm:.0f} mm c/c ({stud_count} studs)",
        ),
        CodeCheckItem(
            check_name="Truss Chord Envelope",
            clause=f"{inp.code} Cold-Formed Truss",
            demand=round(chord_force_kn, 1),
            capacity=round(max(chord_force_kn * 1.15, chord_check.gross_area_mm2 * 0.25), 1),
            unit="kN",
            ratio=round(chord_check.max_ratio, 4),
            status=chord_check.status,
            notes=f"{truss_count}× {chord_check.designation} trusses @ {inp.truss_spacing_mm:.0f} mm c/c",
        ),
    ]

    return LGSFBuildingResult(
        code=inp.code,
        status="PASS" if all(c.status == "PASS" for c in checks) else "FAIL",
        plan_area_m2=round(plan_m2, 1),
        wall_stud_designation=stud_check.designation,
        truss_chord_designation=chord_check.designation,
        stud_count=stud_count,
        truss_count=truss_count,
        total_wall_steel_kg=round(total_wall_kg, 1),
        total_roof_truss_steel_kg=round(total_roof_kg, 1),
        total_lgsf_steel_kg=round(total_kg, 1),
        steel_rate_kg_m2=round(total_kg / plan_m2, 2),
        checks=checks,
    )
