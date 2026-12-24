"""Master registry of all 11 supported structural design standards.

Each entry defines real design metadata, edition references, resistance/safety
factors, and an explicit verification note so engineers always know what is
implemented and which official edition clauses must be independently checked.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

CodeRole = Literal["primary_steel", "loading", "cold_formed", "open_web_joist"]


class CodeMetadata(BaseModel):
    id: str
    short_name: str
    full_name: str
    edition: str
    region: str
    roles: list[CodeRole]
    philosophy: Literal["LSM", "LRFD", "ASD/WSM", "EC-ULS", "LOAD_SPEC", "JOIST_SPEC"]
    material_factor_note: str
    default_sway_denom: float = 150.0
    default_roof_defl_denom: float = 180.0
    implementation_tier: Literal["full_mvp", "engineering_baseline"] = "engineering_baseline"
    notes: str = ""


CODE_REGISTRY: dict[str, CodeMetadata] = {
    "IS800": CodeMetadata(
        id="IS800",
        short_name="IS 800",
        full_name="Indian Standard — General Construction in Steel",
        edition="IS 800:2007 (LSM)",
        region="India",
        roles=["primary_steel", "loading"],
        philosophy="LSM",
        material_factor_note="γ_m0 = 1.10, γ_m1 = 1.25 (with IS 875 Pt 1–3:2015 & IS 1893:2016)",
        default_sway_denom=150.0,
        default_roof_defl_denom=180.0,
        implementation_tier="full_mvp",
        notes="Table 2 classification, Cl. 6/7/8.2/8.4/9.3 checks with tapered-web notes.",
    ),
    "IS801": CodeMetadata(
        id="IS801",
        short_name="IS 801",
        full_name="Indian Standard — Cold-Formed Light Gauge Steel Members",
        edition="IS 801:1975 (WSM)",
        region="India",
        roles=["cold_formed"],
        philosophy="ASD/WSM",
        material_factor_note="Basic design stress f = 0.60 Fy; shear 0.40 Fy; effective width",
        default_roof_defl_denom=180.0,
        implementation_tier="engineering_baseline",
        notes="Cold-formed Z/C purlins & girts module (effective-width local buckling).",
    ),
    "AISC": CodeMetadata(
        id="AISC",
        short_name="AISC",
        full_name="American Institute of Steel Construction — Specification for Structural Steel Buildings",
        edition="AISC 360-22 (LRFD)",
        region="United States / International",
        roles=["primary_steel"],
        philosophy="LRFD",
        material_factor_note="φ_t = 0.90, φ_c = 0.90, φ_b = 0.90, φ_v = 0.90 (1.00 rolled)",
        default_sway_denom=150.0,
        default_roof_defl_denom=180.0,
        implementation_tier="engineering_baseline",
        notes="Chapters E (0.658^(Fy/Fe)), F (LTB w/ Cb), G (Cv1 shear), H (H1-1a/1b interaction).",
    ),
    "ASCE7": CodeMetadata(
        id="ASCE7",
        short_name="ASCE 7",
        full_name="Minimum Design Loads and Associated Criteria for Buildings",
        edition="ASCE 7-22 (LRFD)",
        region="United States / International",
        roles=["loading"],
        philosophy="LOAD_SPEC",
        material_factor_note="LRFD combos: 1.2D+1.6Lr, 1.2D+1.0W+0.5Lr, 0.9D+1.0W, 1.2D+1.0E",
        default_sway_denom=150.0,
        default_roof_defl_denom=180.0,
        implementation_tier="engineering_baseline",
        notes="Velocity pressure qz = 0.613 Kz Kzt Kd Ke V² (SI), MWFRS Cp/GCpi, Eq. Static seismic.",
    ),
    "IBC": CodeMetadata(
        id="IBC",
        short_name="IBC",
        full_name="International Building Code",
        edition="IBC 2024 (refs ASCE 7-22 / AISC 360 / AISI S100)",
        region="United States / International",
        roles=["loading"],
        philosophy="LOAD_SPEC",
        material_factor_note="IBC Sec. 1605 load combinations & Table 1604.3 deflection limits",
        default_sway_denom=150.0,
        default_roof_defl_denom=180.0,
        implementation_tier="engineering_baseline",
        notes="Wraps ASCE 7-22 loading with IBC Table 1604.3 serviceability defaults.",
    ),
    "AISI": CodeMetadata(
        id="AISI",
        short_name="AISI",
        full_name="North American Specification for the Design of Cold-Formed Steel Structural Members",
        edition="AISI S100-16 / 2020 (LRFD)",
        region="North America / International",
        roles=["cold_formed"],
        philosophy="LRFD",
        material_factor_note="φ_b = 0.90, φ_v = 0.95, φ_c = 0.85; effective-width local buckling",
        default_roof_defl_denom=180.0,
        implementation_tier="engineering_baseline",
        notes="Cold-formed Z/C purlins, girts & LGSF studs (Winter effective-width check).",
    ),
    "EC3": CodeMetadata(
        id="EC3",
        short_name="EC3",
        full_name="Eurocode 3 — Design of Steel Structures (with EN 1991 / EN 1998)",
        edition="EN 1993-1-1:2005 / EN 1990",
        region="Europe / International",
        roles=["primary_steel", "loading"],
        philosophy="EC-ULS",
        material_factor_note="γ_M0 = 1.00, γ_M1 = 1.00; ε = √(235/fy); curves a–d; EN 1990 ULS combos",
        default_sway_denom=150.0,
        default_roof_defl_denom=200.0,
        implementation_tier="engineering_baseline",
        notes="Table 5.2 Class 1–4, Cl. 6.2.6 shear, Cl. 6.3.1/6.3.2 buckling, 1.35G+1.5Q/W combos.",
    ),
    "3ECP": CodeMetadata(
        id="3ECP",
        short_name="3ECP",
        full_name="Egyptian Code of Practice for Steel Construction & Bridges",
        edition="ECP 205-2001 (ASD) / ECP 201 Loads",
        region="Egypt",
        roles=["primary_steel", "loading"],
        philosophy="ASD/WSM",
        material_factor_note="Allowable stress: Fb = 0.58–0.64 Fy, Fv = 0.35 Fy, Eq. column curve",
        default_sway_denom=150.0,
        default_roof_defl_denom=200.0,
        implementation_tier="engineering_baseline",
        notes="Unfactored service load combinations (Case I: DL+LL; Case II: DL+LL+WL/EL @ 1.2x stress).",
    ),
    "SJI": CodeMetadata(
        id="SJI",
        short_name="SJI",
        full_name="Steel Joist Institute — Open Web Steel Joists & Joist Girders",
        edition="SJI 45th Ed. (K-Series / LH-Series, LRFD)",
        region="United States / International",
        roles=["open_web_joist"],
        philosophy="JOIST_SPEC",
        material_factor_note="Parallel-chord Warren joist envelope; L/360 LL & L/240 TL deflection",
        default_roof_defl_denom=240.0,
        implementation_tier="engineering_baseline",
        notes="Preliminary K/LH open-web joist sizing, chord/web force envelope, and designation picker.",
    ),
    "NSCP": CodeMetadata(
        id="NSCP",
        short_name="NSCP",
        full_name="National Structural Code of the Philippines",
        edition="NSCP 2015 Vol. 1 (Ch. 5 Steel / Sec. 207–208)",
        region="Philippines",
        roles=["primary_steel", "loading"],
        philosophy="LRFD",
        material_factor_note="φ = 0.90 LRFD (AISC 360 aligned); NSCP Sec. 203/207/208 loads",
        default_sway_denom=150.0,
        default_roof_defl_denom=180.0,
        implementation_tier="engineering_baseline",
        notes="High-typhoon wind conversion & Zone 4 seismic defaults (verify site-specific map).",
    ),
    "BNBC": CodeMetadata(
        id="BNBC",
        short_name="BNBC",
        full_name="Bangladesh National Building Code",
        edition="BNBC 2020 (Part 6 — Ch. 2 Loads / Ch. 10 Steel)",
        region="Bangladesh",
        roles=["primary_steel", "loading"],
        philosophy="LRFD",
        material_factor_note="φ = 0.90 LRFD (AISC 360 aligned); BNBC Part 6 wind/seismic combos",
        default_sway_denom=150.0,
        default_roof_defl_denom=180.0,
        implementation_tier="engineering_baseline",
        notes="BNBC 2020 wind pressure & Seismic Zone 1–4 base-shear formulation (verify local zone).",
    ),
}


def get_code_metadata(code_id: str) -> CodeMetadata:
    key = code_id.upper()
    if key not in CODE_REGISTRY:
        raise KeyError(f"Unsupported code '{code_id}'. Available: {list(CODE_REGISTRY.keys())}")
    return CODE_REGISTRY[key]


def list_codes_by_role(role: CodeRole | None = None) -> list[CodeMetadata]:
    if role is None:
        return list(CODE_REGISTRY.values())
    return [c for c in CODE_REGISTRY.values() if role in c.roles]
