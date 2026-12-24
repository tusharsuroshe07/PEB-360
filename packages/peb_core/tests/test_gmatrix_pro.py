"""Tests for 3D 7-DOF warping solver, accessories, OWSJ shop DXF, LGSF building, shop DXF, and batch text API."""

from __future__ import annotations

from peb_core.engine import analyze_model
from peb_core.io.text_batch import run_batch_text
from peb_core.model.presets import get_preset_by_id
from peb_core.modules.lgsf_building import LGSFBuildingInput, design_lgsf_building
from peb_core.modules.open_web_joist import JoistInput, design_sji_joist
from peb_core.outputs.joist_dxf import compute_joist_panels, export_joist_shop_dxf
from peb_core.outputs.shop_dxf import export_shop_details_dxf


def test_3d_7dof_warping_and_tension_only_bracing():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=False)
    assert res.solver_3d is not None
    s = res.solver_3d
    assert s["total_dofs_7dof"] == s["num_nodes_3d"] * 7
    assert s["max_p_delta_b1_factor"] >= 1.0
    assert s["max_warping_stress_mpa"] >= 0.0
    assert s["active_brace_members"] >= 1


def test_warehouse_accessories_all_enabled():
    model = get_preset_by_id("warehouse_24x45")
    model.accessories_config.enable_canopy = True
    model.accessories_config.enable_mezzanine = True
    model.accessories_config.enable_crane = True
    model.accessories_config.enable_monitor_vent = True
    res = analyze_model(model, compute_buckling=False)
    assert res.accessories is not None
    acc = res.accessories
    assert acc["total_accessory_steel_kg"] > 5000.0
    kinds = {b["kind"] for b in acc["boxes_3d"]}
    assert {"opening", "canopy", "mezzanine", "crane_girder", "monitor_vent"}.issubset(kinds)


def test_deep_connections_and_shop_dxf():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=False)
    assert res.connections is not None
    knee = next(j for j in res.connections.joints if j.joint_id == "J_KNEE")
    names = {c.check_name for c in knee.checks}
    assert "Bolt Prying Action" in names
    assert "Knee Panel-Zone Shear" in names

    dxf = export_shop_details_dxf(model, res)
    assert b"BOLT_HOLES" in dxf
    assert b"FABRICATION SHOP CONNECTION DETAILS" in dxf


def test_owsj_panels_and_manufacturing_dxf():
    inp = JoistInput(span_mm=12_000, spacing_mm=1800, dead_load_kpa=0.75, live_load_kpa=1.5)
    res = design_sji_joist(inp)
    panels = compute_joist_panels(inp, res)
    assert len(panels) >= 6
    assert panels[0]["web_kn"] > 0

    dxf = export_joist_shop_dxf(inp, res)
    assert b"CHORDS" in dxf
    assert b"WEBS" in dxf
    assert b"SJI OPEN-WEB STEEL JOIST SHOP DRAWING" in dxf


def test_lgsf_cold_formed_building():
    r_aisi = design_lgsf_building(LGSFBuildingInput(code="AISI", width_mm=9000, length_mm=18000))
    assert r_aisi.stud_count > 50
    assert r_aisi.truss_count >= 10
    assert r_aisi.total_lgsf_steel_kg > 1000.0

    r_is = design_lgsf_building(LGSFBuildingInput(code="IS801", width_mm=9000, length_mm=18000))
    assert r_is.code == "IS801"


def test_batch_text_api_runner():
    txt = """
    # Sample batch
    WH_A, 18, 36, 7, 5.71, 6, 39, IS800
    WH_B, 24, 45, 8.5, 5.71, 7.5, 47, AISC
    """
    rows = run_batch_text(txt)
    assert len(rows) == 2
    assert rows[0].name == "WH_A" and rows[0].code == "IS800"
    assert rows[1].name == "WH_B" and rows[1].code == "AISC"
