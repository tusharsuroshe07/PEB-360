"""Tests for 3D lateral bracing, end-wall wind columns, foundations, full BOM, and 4-view DXF."""

from __future__ import annotations

import io
import time

from openpyxl import load_workbook

from peb_core.engine import analyze_model
from peb_core.model.presets import get_preset_by_id
from peb_core.optimizer.plate_optimizer import optimize_model
from peb_core.outputs.bom import export_bom_xlsx
from peb_core.outputs.dxf_generator import export_frame_dxf
from peb_core.outputs.pdf_report import export_pdf_report


def test_lateral_bracing_and_wind_columns():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=False)
    assert res.lateral is not None
    lat = res.lateral
    assert lat.longitudinal_wind_force_kn > 50.0
    assert lat.roof_brace_rod_dia_mm >= 12
    assert lat.wall_brace_rod_dia_mm >= 12
    assert lat.wind_column_count_per_end == 3
    assert lat.total_lateral_steel_kg > 500.0
    kinds = {m.kind for m in lat.members_3d}
    assert {"roof_x_brace", "wall_x_brace", "wind_column"}.issubset(kinds)


def test_foundation_isolated_footing_and_pedestal():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=False)
    assert res.foundation is not None
    fdn = res.foundation
    assert fdn.num_main_footings == res.bom.num_frames * 2
    assert fdn.footing_length_mm >= 1800.0
    assert fdn.total_concrete_m3 > 10.0
    assert fdn.total_rebar_kg > 500.0
    assert fdn.bearing_pressure_kpa <= fdn.allowable_sbc_kpa


def test_full_building_bom_and_multisheet_xlsx():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=False)
    assert res.full_bom is not None
    fb = res.full_bom
    assert fb.total_steel_kg > res.bom.total_primary_weight_kg
    assert fb.roof_sheeting_area_m2 > 1000.0
    assert fb.wall_sheeting_area_m2 > 500.0
    assert fb.est_total_cost > 0

    xlsx = export_bom_xlsx(res.bom, project_name=model.meta.name, full_bom=fb)
    wb = load_workbook(io.BytesIO(xlsx))
    assert wb.sheetnames == ["Plate BOM", "Full Building BOM"]


def test_4_view_dxf_and_pdf():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=False)
    dxf = export_frame_dxf(model, res)
    for token in (b"VIEW 1: MAIN FRAME ELEVATION", b"VIEW 2: ROOF FRAMING", b"VIEW 3: SIDE-WALL", b"VIEW 4: ANCHOR BOLT"):
        assert token in dxf
    pdf = export_pdf_report(model, res)
    assert pdf[:4] == b"%PDF"


def test_optimizer_fast_mode_completes_quickly():
    model = get_preset_by_id("warehouse_18x36")
    t0 = time.perf_counter()
    opt = optimize_model(model, max_iterations=18)
    dt = time.perf_counter() - t0
    assert opt.analysis.max_strength_ratio <= 1.0
    assert opt.analysis.full_bom is not None
    assert dt < 20.0
