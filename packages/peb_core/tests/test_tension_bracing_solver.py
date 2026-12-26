"""Physics & convergence tests for iterative tension-only 3D X-bracing solver."""

from __future__ import annotations

from peb_core.engine import analyze_model
from peb_core.lateral.tension_bracing_solver import solve_tension_only_bracing
from peb_core.model.presets import get_presets


def test_tension_only_bracing_equilibrium_and_zero_compression_rods():
    out = solve_tension_only_bracing(
        span_mm=24_000.0,
        h_left_mm=8_500.0,
        h_right_mm=8_500.0,
        ridge_x_mm=12_000.0,
        ridge_y_mm=10_900.0,
        z_positions_mm=[0.0, 7_500.0, 15_000.0, 22_500.0, 30_000.0, 37_500.0, 45_000.0],
        braced_bays=[0, 5],
        total_long_wind_kn=300.0,
        e_mpa=200_000.0,
        roof_rod_area_mm2=314.16,
        wall_rod_area_mm2=490.87,
        eave_strut_area_mm2=2900.0,
    )

    assert out.pos_z.converged is True
    assert out.neg_z.converged is True
    assert out.pos_z.equilibrium_err_kn < 1e-6
    assert out.neg_z.equilibrium_err_kn < 1e-6

    # Exactly half of tension-only rods carry tension; compressed mates go slack (0.0 force)
    assert out.active_rod_count_pos_z == out.slack_rod_count_pos_z
    assert out.active_rod_count_pos_z > 0

    for m in out.members:
        if not m.tension_only:
            continue
        fp = out.pos_z.member_forces_n[m.id]
        fn = out.neg_z.member_forces_n[m.id]
        # No active tension-only rod may remain in compression
        assert fp >= -1e-2
        assert fn >= -1e-2
        # Active diagonal flips cleanly when wind reverses from +Z to -Z
        st_pos = out.pos_z.member_states[m.id]
        st_neg = out.neg_z.member_states[m.id]
        assert st_pos != st_neg, f"Rod {m.id} should flip active/slack when wind reverses"


def test_tension_only_bracing_wired_into_analyze_model():
    m = get_presets()["warehouse_24x45"]
    res = analyze_model(m, compute_buckling=False, fast_mode=False)
    lat = res.lateral
    assert lat is not None
    assert lat.tension_only_solver is True
    assert lat.converged is True
    assert lat.base_shear_equilibrium_err_kn < 1e-4
    assert lat.active_rod_count == lat.slack_rod_count
    assert lat.active_rod_count >= 8
    assert lat.max_bracing_drift_z_mm > 0.0

    rods = [bm for bm in lat.members_3d if bm.tension_only]
    assert len(rods) == lat.active_rod_count + lat.slack_rod_count
    assert any(r.state == "active" and r.state_neg_z == "slack" for r in rods)
    assert any(r.state == "slack" and r.state_neg_z == "active" for r in rods)
