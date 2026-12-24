"""Tests for Roof Framing Plan DXF and Individual Shop Piece Tickets DXF."""

from __future__ import annotations

import io

import ezdxf

from peb_core.engine import analyze_model
from peb_core.model.presets import get_presets
from peb_core.outputs.framing_plan_dxf import export_framing_plan_dxf
from peb_core.outputs.shop_tickets_dxf import export_shop_tickets_dxf


def test_framing_plan_dxf_parseable():
    model = get_presets()["warehouse_24x45"]
    res = analyze_model(model, compute_buckling=False, fast_mode=False)
    raw = export_framing_plan_dxf(model, res).decode("utf-8")
    doc = ezdxf.read(io.StringIO(raw))
    msp = doc.modelspace()

    rafters = [e for e in msp if e.dxftype() == "LINE" and e.dxf.layer == "RAFTERS"]
    purlins = [e for e in msp if e.dxftype() == "LINE" and e.dxf.layer == "PURLINS"]
    bracing = [e for e in msp if e.dxftype() == "LINE" and e.dxf.layer == "BRACING"]
    assert len(rafters) == len(res.frame_z_positions_mm)
    assert len(purlins) >= 4
    assert len(bracing) >= 4


def test_shop_piece_tickets_dxf_parseable():
    model = get_presets()["warehouse_24x45"]
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    raw = export_shop_tickets_dxf(model, res).decode("utf-8")
    doc = ezdxf.read(io.StringIO(raw))
    msp = doc.modelspace()

    borders = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "TICKET_BORDER"]
    profiles = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "PLATE_PROFILE"]
    assert len(borders) == len(res.bom.items)
    assert len(profiles) == len(res.bom.items)
