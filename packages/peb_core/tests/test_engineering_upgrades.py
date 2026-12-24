"""Tests for FEA accessory loads, exact Cb factor, footing shear checks, full BOM roll-up & Indian cities."""

from __future__ import annotations

from peb_core.design.is800_2007 import compute_tapered_cb
from peb_core.engine import analyze_model
from peb_core.loads.india_cities import INDIA_CITIES
from peb_core.model.presets import get_preset_by_id


def test_crane_loads_feed_into_fea_solver():
    base = get_preset_by_id("warehouse_24x45")
    r_no_crane = analyze_model(base, compute_buckling=False)

    with_crane = get_preset_by_id("warehouse_24x45")
    with_crane.accessories_config.enable_crane = True
    with_crane.accessories_config.crane_capacity_mt = 20.0
    r_crane = analyze_model(with_crane, compute_buckling=False)

    assert any(c.name == "CRANE" for c in r_crane.load_cases)
    assert r_crane.max_strength_ratio > r_no_crane.max_strength_ratio


def test_accessories_roll_into_full_bom_and_deduct_cladding():
    m0 = get_preset_by_id("warehouse_24x45")
    m0.accessories_config.enable_openings = False
    m0.accessories_config.enable_monitor_vent = False
    r0 = analyze_model(m0, compute_buckling=False)

    m1 = get_preset_by_id("warehouse_24x45")
    m1.accessories_config.enable_openings = True
    m1.accessories_config.rolling_shutter_count = 3
    m1.accessories_config.enable_canopy = True
    m1.accessories_config.enable_mezzanine = True
    m1.accessories_config.enable_monitor_vent = True
    r1 = analyze_model(m1, compute_buckling=False)

    assert r0.full_bom is not None and r1.full_bom is not None
    assert r1.full_bom.total_steel_kg > r0.full_bom.total_steel_kg + 10_000.0
    assert r1.full_bom.wall_sheeting_area_m2 < r0.full_bom.wall_sheeting_area_m2


def test_exact_cb_and_dg25_taper_modifier():
    cb_unif, b_prismatic = compute_tapered_cb(100, 100, 100, 100, 100, 500, 500)
    assert abs(cb_unif - 1.0) < 0.01
    assert abs(b_prismatic - 1.0) < 0.001

    cb_grad, b_tapered = compute_tapered_cb(0, 25, 50, 75, 100, 350, 950)
    assert cb_grad > cb_unif
    assert 0.85 <= b_tapered < 1.0


def test_foundation_includes_one_way_and_punching_shear():
    model = get_preset_by_id("logistics_36x60")
    res = analyze_model(model, compute_buckling=False)
    assert res.foundation is not None
    check_names = {c.check_name for c in res.foundation.checks}
    assert "One-Way Shear" in check_names
    assert "Punching Shear" in check_names
    assert all(c.status == "PASS" for c in res.foundation.checks)


def test_india_cities_lookup_valid():
    assert len(INDIA_CITIES) >= 20
    city_names = {c.city for c in INDIA_CITIES}
    assert {"Noida", "Mumbai", "Chennai", "Bengaluru", "Guwahati"}.issubset(city_names)
    for c in INDIA_CITIES:
        assert 30.0 <= c.vb_mps <= 60.0
        assert c.seismic_zone in {"II", "III", "IV", "V"}
