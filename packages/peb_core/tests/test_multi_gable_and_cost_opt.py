"""Tests for Multi-Gable (twin ridge + valley gutter) topology and Whole-Building Cost Optimizer."""

from __future__ import annotations

from peb_core.engine import analyze_model
from peb_core.model.presets import get_presets
from peb_core.optimizer.cost_optimizer import optimize_total_cost


def test_multi_gable_twin_ridge_valley_topology():
    model = get_presets()["warehouse_24x45"].model_copy(deep=True)
    model.geometry.building_topology = "multi_gable"
    model.geometry.span_mm = 36_000.0
    model.geometry.roof_slope_deg = 5.71

    res = analyze_model(model, compute_buckling=False, fast_mode=False)
    roles = {n.role for n in res.nodes}
    assert "ridge" in roles
    assert "ridge_2" in roles
    assert "interior_base" in roles
    assert any(n.id == "N_VALLEY" for n in res.nodes)
    assert res.status in ("PASS", "FAIL")
    # 3 support nodes: left base, center valley column base, right base
    supports = [n for n in res.nodes if n.support != "none"]
    assert len(supports) == 3


def test_whole_building_cost_optimizer():
    model = get_presets()["warehouse_18x36"].model_copy(deep=True)
    rep = optimize_total_cost(model, max_iterations=18)

    assert rep.baseline_total_cost > 0
    assert rep.optimized_total_cost > 0
    assert len(rep.breakdown) == 6
    assert rep.baseline_scrap_pct >= 0
    assert rep.optimized_scrap_pct >= 0
    assert rep.analysis.status in ("PASS", "FAIL")
