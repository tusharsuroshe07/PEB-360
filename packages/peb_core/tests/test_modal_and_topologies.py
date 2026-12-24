"""Tests for dynamic modal eigenvalue solver and mono_slope / lean_to topologies."""

from __future__ import annotations

from peb_core.engine import analyze_model
from peb_core.model.presets import get_presets
from peb_core.solver.modal2d import run_modal_analysis


def test_modal_eigenvalue_and_srss_spectrum():
    model = get_presets()["warehouse_24x45"]
    res = run_modal_analysis(model, max_modes=6)

    assert res.num_modes >= 4
    assert res.fundamental_period_sec > 0.1
    assert res.fundamental_period_sec < 5.0
    # Periods must be strictly descending
    periods = [m.period_sec for m in res.modes]
    assert all(periods[i] >= periods[i + 1] - 1e-6 for i in range(len(periods) - 1))
    assert 0.0 < res.cumulative_mass_x_pct <= 100.0
    assert res.srss_dynamic_base_shear_kn > 0.0
    assert res.scale_factor_applied >= 1.0


def test_mono_slope_topology_analyzes_cleanly():
    model = get_presets()["warehouse_18x36"].model_copy(deep=True)
    model.geometry.building_topology = "mono_slope"
    model.geometry.roof_slope_deg = 5.71
    res = analyze_model(model, compute_buckling=False, fast_mode=True)

    assert res.status in ("PASS", "FAIL")
    assert len(res.nodes) > 0
    assert len(res.sub_elements) > 0
    # Right eave must be higher than left eave for mono_slope
    el = next(n for n in res.nodes if n.role == "eave_left")
    er = next(n for n in res.nodes if n.role == "eave_right")
    assert er.y_mm > el.y_mm + 1000.0

    modal = run_modal_analysis(model, max_modes=4)
    assert modal.fundamental_period_sec > 0.1


def test_lean_to_topology_analyzes_cleanly():
    model = get_presets()["warehouse_18x36"].model_copy(deep=True)
    model.geometry.building_topology = "lean_to"
    model.geometry.roof_slope_deg = 5.71
    res = analyze_model(model, compute_buckling=False, fast_mode=True)

    assert res.status in ("PASS", "FAIL")
    # Left eave must be higher than right eave for lean_to
    el = next(n for n in res.nodes if n.role == "eave_left")
    er = next(n for n in res.nodes if n.role == "eave_right")
    assert el.y_mm > er.y_mm + 1000.0
