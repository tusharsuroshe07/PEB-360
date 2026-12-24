"""Tests for IFC4 BIM export, Anchor-Bolt Setting Plan DXF, and enhanced EC3 checks."""

from __future__ import annotations

import io

import ezdxf

from peb_core.engine import analyze_model
from peb_core.model.presets import get_presets
from peb_core.outputs.anchor_bolt_dxf import export_anchor_bolt_plan_dxf
from peb_core.outputs.ifc_exporter import export_ifc4


def test_ifc4_bim_export_valid_step():
    model = get_presets()["warehouse_24x45"]
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    ifc_text = export_ifc4(model, res).decode("utf-8")

    for required in (
        "ISO-10303-21;",
        "FILE_SCHEMA(('IFC4'));",
        "IFCPROJECT(",
        "IFCSITE(",
        "IFCBUILDING(",
        "IFCBUILDINGSTOREY(",
        "IFCCOLUMN(",
        "IFCBEAM(",
        "IFCFOOTING(",
        "IFCMEMBER(",
        "IFCISHAPEPROFILEDEF(",
        "IFCRELCONTAINEDINSPATIALSTRUCTURE(",
        "END-ISO-10303-21;",
    ):
        assert required in ifc_text, f"Missing IFC4 entity: {required}"


def test_anchor_bolt_setting_plan_dxf_parseable():
    model = get_presets()["warehouse_24x45"]
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    raw = export_anchor_bolt_plan_dxf(model, res).decode("utf-8")
    doc = ezdxf.read(io.StringIO(raw))
    msp = doc.modelspace()

    anchors = [e for e in msp if e.dxftype() == "CIRCLE" and e.dxf.layer == "ANCHORS"]
    footings = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "FOOTING"]
    assert len(footings) == len(res.frame_z_positions_mm) * 2
    assert len(anchors) >= len(footings) * 4


def test_ec3_enhanced_effective_width_and_kyy():
    model = get_presets()["warehouse_24x45"].model_copy(deep=True)
    model.meta.primary_code = "EC3"  # type: ignore[assignment]
    model.meta.load_code = "EC3"  # type: ignore[assignment]
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    assert res.status in ("PASS", "FAIL")
    first_station = res.station_results[0]
    inter = next(c for c in first_station.checks if "Interaction" in c.check_name)
    assert "Annex B" in inter.clause
    assert "k_yy=" in inter.notes
    bend = next(c for c in first_station.checks if "Bending" in c.check_name)
    assert "ρ_web=" in bend.notes
    assert "C1=" in bend.notes
