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


def test_ec3_national_annex_factors_change_results():
    m_eu = get_preset_by_id("warehouse_18x36")
    m_eu.meta.primary_code = "EC3"
    m_eu.meta.load_code = "EC3"
    m_eu.meta.ec3_national_annex = "EU"
    r_eu = analyze_model(m_eu, compute_buckling=False, fast_mode=False)

    m_de = get_preset_by_id("warehouse_18x36")
    m_de.meta.primary_code = "EC3"
    m_de.meta.load_code = "EC3"
    m_de.meta.ec3_national_annex = "DE"  # γM1 = 1.10 > 1.00
    r_de = analyze_model(m_de, compute_buckling=False, fast_mode=False)

    m_uk = get_preset_by_id("warehouse_18x36")
    m_uk.meta.primary_code = "EC3"
    m_uk.meta.load_code = "EC3"
    m_uk.meta.ec3_national_annex = "UK"  # γM2 = 1.10 < 1.25
    r_uk = analyze_model(m_uk, compute_buckling=False, fast_mode=False)

    assert "EC3-DE" in r_de.code_pack
    assert "EC3-UK" in r_uk.code_pack
    assert r_de.max_strength_ratio > r_eu.max_strength_ratio
    assert r_uk.connections is not None and r_eu.connections is not None
    assert "UK NA" in r_uk.connections.code_basis
    assert "γM2=1.10" in r_uk.connections.code_basis


def test_nscp_and_bnbc_regional_climate_and_factors():
    from peb_core.loads.multi_code_loads import get_combinations_for_code

    bnbc_combos = get_combinations_for_code("BNBC", include_seismic=True)
    nscp_combos = get_combinations_for_code("NSCP", include_seismic=True)
    assert any(c.factors.get("WL_0_CPI_POS") == 1.6 for c in bnbc_combos)
    assert any(c.factors.get("WL_0_CPI_POS") == 1.0 for c in nscp_combos)

    # NSCP Manila (Z=0.40) vs Puerto Princesa (Z=0.20)
    m_mnl = get_preset_by_id("warehouse_18x36")
    m_mnl.meta.primary_code = "NSCP"
    m_mnl.meta.load_code = "NSCP"
    m_mnl.meta.regional_city = "Manila"
    r_mnl = analyze_model(m_mnl, compute_buckling=False, fast_mode=True)

    m_pal = get_preset_by_id("warehouse_18x36")
    m_pal.meta.primary_code = "NSCP"
    m_pal.meta.load_code = "NSCP"
    m_pal.meta.regional_city = "Puerto Princesa"
    r_pal = analyze_model(m_pal, compute_buckling=False, fast_mode=True)

    assert r_mnl.seismic_summary.zone_factor_z == 0.40
    assert r_pal.seismic_summary.zone_factor_z == 0.20
    assert r_mnl.seismic_summary.base_shear_kn > r_pal.seismic_summary.base_shear_kn * 1.9

    # BNBC Sylhet (Z=0.36) vs Khulna (Z=0.12)
    m_syl = get_preset_by_id("warehouse_18x36")
    m_syl.meta.primary_code = "BNBC"
    m_syl.meta.load_code = "BNBC"
    m_syl.meta.regional_city = "Sylhet"
    r_syl = analyze_model(m_syl, compute_buckling=False, fast_mode=True)

    m_khu = get_preset_by_id("warehouse_18x36")
    m_khu.meta.primary_code = "BNBC"
    m_khu.meta.load_code = "BNBC"
    m_khu.meta.regional_city = "Khulna"
    r_khu = analyze_model(m_khu, compute_buckling=False, fast_mode=True)

    assert r_syl.seismic_summary.zone_factor_z == 0.36
    assert r_khu.seismic_summary.zone_factor_z == 0.12
    assert r_syl.seismic_summary.base_shear_kn > r_khu.seismic_summary.base_shear_kn * 2.8
