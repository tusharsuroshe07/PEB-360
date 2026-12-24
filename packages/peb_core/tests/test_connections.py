"""Unit tests for bolted moment end-plates, welds, base plates & anchor bolts."""

from __future__ import annotations

from peb_core.engine import analyze_model
from peb_core.model.presets import get_preset_by_id
from peb_core.model.schema import BaseCondition, ConnectionDesignConfig
from peb_core.outputs.dxf_generator import export_frame_dxf
from peb_core.outputs.pdf_report import export_pdf_report


def test_connections_generated_for_warehouse_preset():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=False)
    assert res.connections is not None
    conn = res.connections
    joint_ids = {j.joint_id for j in conn.joints}
    assert joint_ids == {"J_KNEE", "J_SPLICE", "J_RIDGE", "J_BASE"}
    assert conn.total_connection_steel_per_frame_kg > 100.0
    assert conn.total_bolts_per_frame >= 20
    assert conn.total_anchors_per_frame == 8  # 2 pinned bases × 4 anchors

    knee = next(j for j in conn.joints if j.joint_id == "J_KNEE")
    assert knee.flange_weld_mm >= 6.0
    assert knee.plate_thickness_mm >= 12.0
    assert knee.requires_stiffener is True


def test_fixed_base_uses_six_anchors_per_column():
    model = get_preset_by_id("warehouse_18x36")
    model.geometry.base_condition = BaseCondition.FIXED
    res = analyze_model(model, compute_buckling=False)
    assert res.connections is not None
    base = next(j for j in res.connections.joints if j.joint_id == "J_BASE")
    assert base.bolt_count == 6
    assert base.embedment_mm >= 400.0
    assert base.requires_stiffener is True


def test_bolt_grade_and_code_basis_switch():
    m_88 = get_preset_by_id("logistics_36x60")
    m_88.connection_config = ConnectionDesignConfig(bolt_grade="8.8", anchor_grade="5.6", concrete_fck_mpa=25.0)
    r_88 = analyze_model(m_88, compute_buckling=False)

    m_109 = get_preset_by_id("logistics_36x60")
    m_109.meta.primary_code = "AISC"
    m_109.meta.load_code = "ASCE7"
    m_109.connection_config = ConnectionDesignConfig(bolt_grade="10.9", anchor_grade="8.8", concrete_fck_mpa=30.0)
    r_109 = analyze_model(m_109, compute_buckling=False)

    assert r_88.connections is not None and r_109.connections is not None
    assert "IS 800:2007" in r_88.connections.code_basis
    assert "AISC" in r_109.connections.code_basis
    assert r_109.connections.concrete_fck_mpa == 30.0


def test_dxf_and_pdf_include_connection_schedule():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=False)

    dxf_bytes = export_frame_dxf(model, res)
    assert b"CONNECTION & BASE PLATE SCHEDULE" in dxf_bytes
    assert b"J_KNEE" in dxf_bytes
    assert b"J_BASE" in dxf_bytes

    pdf_bytes = export_pdf_report(model, res)
    assert pdf_bytes[:4] == b"%PDF"
