"""Tests for upgraded AISC 360-22 (DG25 / F2-F5 / FLB) and Coupled 3D Member Checks."""

from __future__ import annotations

from peb_core.design.coupled_3d_check import run_coupled_3d_check
from peb_core.engine import analyze_model
from peb_core.model.presets import get_presets


def test_aisc_360_22_dg25_and_flb_checks():
    model = get_presets()["warehouse_24x45"].model_copy(deep=True)
    model.meta.primary_code = "AISC"  # type: ignore[assignment]
    model.meta.load_code = "ASCE7"  # type: ignore[assignment]
    res = analyze_model(model, compute_buckling=False, fast_mode=True)

    st = res.station_results[0]
    flex = next(c for c in st.checks if "Flexure" in c.check_name)
    assert "DG25" in flex.clause
    assert "γt=" in flex.notes
    assert "Rpc=" in flex.notes
    assert "Rpg=" in flex.notes
    assert "FLB=" in flex.notes

    inter = next(c for c in st.checks if "Interaction" in c.check_name)
    assert ("H1-1a" in inter.clause) or ("H1-1b" in inter.clause)


def test_coupled_3d_check_unequal_bays_and_lateral():
    model = get_presets()["warehouse_24x45"].model_copy(deep=True)
    model.geometry.bay_spacings_mm = [6000.0, 7500.0, 9000.0, 7500.0, 6000.0]
    res = analyze_model(model, compute_buckling=False, fast_mode=False)
    rep = run_coupled_3d_check(model, res)

    assert len(rep.frames) == 6
    assert rep.frames[0].frame_type == "End Frame"
    assert rep.frames[-1].frame_type == "End Frame"
    assert rep.frames[2].tributary_width_m > rep.frames[0].tributary_width_m
    assert len(rep.lateral_members) == 4
    assert rep.total_groups_checked == 10
    assert rep.passed_count + rep.failed_count == rep.total_groups_checked
    assert rep.overall_status in ("PASS", "FAIL")
