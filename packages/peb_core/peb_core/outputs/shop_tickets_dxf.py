"""Individual Shop Fabrication Piece Tickets DXF (ezdxf R2010).

Creates one framed fabrication ticket per primary plate mark (tapered webs &
rectangular flanges) with exact scaled geometry, cut dimensions, grade, qty,
unit/total weights, and paint surface area for PEB shop floors.
"""

from __future__ import annotations

import io

import ezdxf

from ..model.schema import AnalysisResult, ProjectModel


def export_shop_tickets_dxf(model: ProjectModel, result: AnalysisResult) -> bytes:
    """Export boxed fabrication piece tickets for every primary BOM plate mark."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    doc.layers.add("TICKET_BORDER", color=8)
    doc.layers.add("PLATE_PROFILE", color=3)
    doc.layers.add("DIMENSIONS", color=7)
    doc.layers.add("TEXT", color=7)

    items = result.bom.items
    cols = 3
    box_w = 5200.0
    box_h = 2600.0
    gap_x = 450.0
    gap_y = 450.0

    for idx, it in enumerate(items):
        col = idx % cols
        row = idx // cols
        ox = col * (box_w + gap_x)
        oy = -row * (box_h + gap_y)

        # Ticket outer border
        msp.add_lwpolyline(
            [(ox, oy), (ox + box_w, oy), (ox + box_w, oy + box_h), (ox, oy + box_h)],
            close=True,
            dxfattribs={"layer": "TICKET_BORDER"},
        )
        # Header divider
        msp.add_line((ox, oy + box_h - 560.0), (ox + box_w, oy + box_h - 560.0), dxfattribs={"layer": "TICKET_BORDER"})

        # Ticket Header Text
        msp.add_text(f"MARK: {it.mark}   |   {it.member_role.upper()} ({it.plate_type.upper()})", dxfattribs={"layer": "TEXT", "height": 115}).set_placement((ox + 160.0, oy + box_h - 230.0))
        msp.add_text(
            f"GRADE: {it.grade}  |  THK: {it.thickness_mm:g} mm  |  QTY: {it.total_qty} ({it.qty_per_frame}/frame)  |  WT: {it.unit_weight_kg:.1f} kg/ea ({it.total_weight_kg:.1f} kg tot)",
            dxfattribs={"layer": "TEXT", "height": 85},
        ).set_placement((ox + 160.0, oy + box_h - 430.0))

        # Scaled plate profile fitting cleanly inside drawing area
        avail_w = box_w - 900.0
        avail_h = box_h - 1150.0
        w_max = max(it.width_start_mm, it.width_end_mm, 1.0)
        sc = min(avail_w / max(it.length_mm, 1.0), avail_h / w_max)
        draw_l = it.length_mm * sc
        draw_w0 = it.width_start_mm * sc
        draw_w1 = it.width_end_mm * sc

        px0 = ox + 450.0 + (avail_w - draw_l) * 0.5
        py0 = oy + 420.0 + (avail_h - max(draw_w0, draw_w1)) * 0.5

        msp.add_lwpolyline(
            [
                (px0, py0),
                (px0 + draw_l, py0),
                (px0 + draw_l, py0 + draw_w1),
                (px0, py0 + draw_w0),
            ],
            close=True,
            dxfattribs={"layer": "PLATE_PROFILE"},
        )

        # Callouts directly beside plate geometry
        msp.add_text(f"L = {it.length_mm:.0f} mm", dxfattribs={"layer": "DIMENSIONS", "height": 95}).set_placement((px0 + draw_l * 0.5 - 320.0, py0 - 150.0))
        msp.add_text(f"W1={it.width_start_mm:.0f}", dxfattribs={"layer": "DIMENSIONS", "height": 85}).set_placement((px0 - 380.0, py0 + draw_w0 * 0.5))
        msp.add_text(f"W2={it.width_end_mm:.0f}", dxfattribs={"layer": "DIMENSIONS", "height": 85}).set_placement((px0 + draw_l + 60.0, py0 + draw_w1 * 0.5))

        # Footer note
        msp.add_text(
            f"PAINT AREA: {it.surface_area_m2:.2f} m² | CUT: PLASMA/CNC (+6mm kerf) | PEB 360 SHOP TICKET",
            dxfattribs={"layer": "TEXT", "height": 78},
        ).set_placement((ox + 160.0, oy + 110.0))

    # Sheet title
    msp.add_text(
        f"INDIVIDUAL SHOP FABRICATION PIECE TICKETS — {model.meta.name} ({len(items)} marks)",
        dxfattribs={"layer": "TEXT", "height": 220},
    ).set_placement((0.0, box_h + 260.0))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
