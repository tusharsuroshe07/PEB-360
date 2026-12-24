"""Tests covering all 11 supported design standards and secondary/joist modules."""

from __future__ import annotations

from peb_core.codes.registry import CODE_REGISTRY
from peb_core.engine import analyze_model
from peb_core.model.presets import get_preset_by_id
from peb_core.modules.cold_formed import ColdFormedInput, design_cold_formed_member
from peb_core.modules.open_web_joist import JoistInput, design_sji_joist


REQUIRED_11_CODES = {
    "IBC",
    "AISC",
    "AISI",
    "EC3",
    "3ECP",
    "IS800",
    "IS801",
    "SJI",
    "ASCE7",
    "NSCP",
    "BNBC",
}


def test_all_11_codes_registered():
    assert REQUIRED_11_CODES.issubset(set(CODE_REGISTRY.keys()))
    assert len(CODE_REGISTRY) == 11


def test_all_primary_and_load_codes_analyze_cleanly():
    pairs = [
        ("IS800", "IS800", "IS 800:2007"),
        ("AISC", "ASCE7", "AISC 360-22"),
        ("AISC", "IBC", "AISC 360-22"),
        ("EC3", "EC3", "EN 1993-1-1"),
        ("3ECP", "3ECP", "3ECP"),
        ("NSCP", "NSCP", "NSCP 2015"),
        ("BNBC", "BNBC", "BNBC 2020"),
    ]
    ratios: dict[str, float] = {}
    for primary, load_c, expected_clause_token in pairs:
        m = get_preset_by_id("warehouse_18x36")
        m.meta.primary_code = primary  # type: ignore[assignment]
        m.meta.load_code = load_c  # type: ignore[assignment]
        res = analyze_model(m, compute_buckling=False)

        assert res.max_strength_ratio > 0.05
        assert primary in res.code_pack or expected_clause_token.split()[0] in res.code_pack
        clauses = " ".join(c.clause for sr in res.station_results for c in sr.checks)
        assert expected_clause_token in clauses
        ratios[f"{primary}_{load_c}"] = res.max_strength_ratio

    # Different code philosophies (LSM vs LRFD vs EC3 vs ASD) produce distinct D/C values
    assert len(set(round(v, 3) for v in ratios.values())) >= 3


def test_cold_formed_aisi_and_is801():
    res_aisi = design_cold_formed_member(ColdFormedInput(code="AISI", profile="Z", depth_mm=200, thickness_mm=2.0))
    assert res_aisi.code == "AISI"
    assert res_aisi.designation == "Z200x75x20x2.0"
    assert res_aisi.z_eff_mm3 <= res_aisi.z_gross_mm3
    assert any("AISI" in c.clause for c in res_aisi.checks)

    res_is801 = design_cold_formed_member(ColdFormedInput(code="IS801", profile="C", depth_mm=200, thickness_mm=2.0))
    assert res_is801.code == "IS801"
    assert res_is801.designation == "C200x75x20x2.0"
    assert any("IS 801" in c.clause for c in res_is801.checks)
    assert res_is801.moment_capacity_knm != res_aisi.moment_capacity_knm


def test_sji_open_web_joist_k_and_lh_series():
    k_res = design_sji_joist(JoistInput(span_mm=12_000, spacing_mm=1800, dead_load_kpa=0.75, live_load_kpa=1.5))
    assert k_res.series == "K-Series"
    assert "K" in k_res.suggested_designation
    assert k_res.chord_force_kn > 50.0

    lh_res = design_sji_joist(JoistInput(span_mm=24_000, spacing_mm=2000, dead_load_kpa=0.75, live_load_kpa=1.5))
    assert lh_res.series == "LH-Series"
    assert "LH" in lh_res.suggested_designation
    assert lh_res.depth_mm >= 1000.0
