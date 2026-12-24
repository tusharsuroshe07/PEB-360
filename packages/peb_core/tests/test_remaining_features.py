"""Tests for saw_tooth, curved_arch, ridge hinge release, custom nodal loads, 3ECP upgrades & .std load parsing."""

from __future__ import annotations

from peb_core.engine import analyze_model
from peb_core.io.staad_importer import import_staad_std
from peb_core.model.presets import get_presets
from peb_core.model.schema import CustomNodalLoad
from peb_core.outputs.staad_exporter import export_staad_std


def test_saw_tooth_and_curved_arch_topologies():
    base = get_presets()["warehouse_24x45"]

    st = base.model_copy(deep=True)
    st.geometry.building_topology = "saw_tooth"
    st.geometry.span_mm = 30_000.0
    res_st = analyze_model(st, compute_buckling=False, fast_mode=True)
    assert res_st.status in ("PASS", "FAIL")
    assert len([n for n in res_st.nodes if n.support != "none"]) == 4  # 2 outer + 2 interior

    ca = base.model_copy(deep=True)
    ca.geometry.building_topology = "curved_arch"
    ca.geometry.span_mm = 24_000.0
    res_ca = analyze_model(ca, compute_buckling=False, fast_mode=True)
    assert res_ca.status in ("PASS", "FAIL")
    assert any(n.role == "arch_seg" for n in res_ca.nodes)


def test_three_hinged_ridge_release_and_custom_nodal_load():
    m1 = get_presets()["warehouse_24x45"].model_copy(deep=True)
    r1 = analyze_model(m1, compute_buckling=False, fast_mode=True)

    m2 = get_presets()["warehouse_24x45"].model_copy(deep=True)
    m2.geometry.release_ridge_hinge = True
    m2.loads.custom_nodal_loads = [CustomNodalLoad(node_id="N_RIDGE", fx_kn=0.0, fy_kn=-40.0, mz_knm=0.0)]
    r2 = analyze_model(m2, compute_buckling=False, fast_mode=True)
    assert r2.max_strength_ratio != r1.max_strength_ratio


def test_3ecp_upgraded_cb_and_cm_notes():
    m = get_presets()["warehouse_24x45"].model_copy(deep=True)
    m.meta.primary_code = "3ECP"  # type: ignore[assignment]
    m.meta.load_code = "3ECP"  # type: ignore[assignment]
    res = analyze_model(m, compute_buckling=False, fast_mode=True)
    st = res.station_results[0]
    bend = next(c for c in st.checks if "Bending" in c.check_name)
    assert "Cb=" in bend.notes
    inter = next(c for c in st.checks if "Interaction" in c.check_name)
    assert "Cm=" in inter.notes


def test_staad_importer_counts_loads():
    orig = get_presets()["warehouse_24x45"]
    std_text = export_staad_std(orig).decode("utf-8")
    imp = import_staad_std(std_text)
    assert imp.summary.loads_parsed_count > 0
