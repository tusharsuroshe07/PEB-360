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
    doc.layers.add("SCHEDULE_BORDER", color=4)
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

    # Bolt, Weld Symbol & Connection Hardware Schedule below piece tickets
    last_row = (max(0, len(items) - 1)) // cols
    sy = -(last_row + 1) * (box_h + gap_y) - 350.0
    tbl_w = cols * box_w + (cols - 1) * gap_x
    row_h = 400.0
    msp.add_text("BOLT, ANCHOR & WELD CALLOUT SCHEDULE", dxfattribs={"layer": "TEXT", "height": 185}).set_placement((0.0, sy + 180.0))

    headers = ("JOINT ID", "DESCRIPTION", "PLATE (W x H x T mm)", "BOLTS / ANCHORS", "FILLET WELD (F/W)", "REMARKS")
    cxs = [0.0, 2100.0, 6600.0, 9600.0, 12400.0, 14600.0]
    rows_tbl: list[tuple[str, ...]] = [headers]
    if result.connections is not None:
        for j in result.connections.joints:
            rem_parts = []
            if j.requires_stiffener:
                rem_parts.append("STIFF")
            if j.requires_shear_key:
                rem_parts.append("SHEAR KEY")
            if j.embedment_mm > 0:
                rem_parts.append(f"EMBED {j.embedment_mm:.0f}")
            rows_tbl.append(
                (
                    j.joint_id,
                    j.label[:30],
                    f"{j.plate_width_mm:.0f}x{j.plate_height_mm:.0f}x{j.plate_thickness_mm:.0f}",
                    f"{j.bolt_count}xM{j.bolt_diameter_mm} Gr.{j.bolt_grade}",
                    f"FL {j.flange_weld_mm:.0f} / WB {j.web_weld_mm:.0f} mm",
                    ", ".join(rem_parts) or "STD",
                )
            )
    else:
        rows_tbl.append(("N/A", "Run full analysis for schedule", "-", "-", "-", "-"))

    for r_i, row in enumerate(rows_tbl):
        ry = sy - r_i * row_h
        msp.add_lwpolyline([(0.0, ry), (tbl_w, ry), (tbl_w, ry - row_h), (0.0, ry - row_h)], close=True, dxfattribs={"layer": "SCHEDULE_BORDER"})
        for cx, val in zip(cxs, row):
            msp.add_text(val, dxfattribs={"layer": "TEXT", "height": 115}).set_placement((cx + 100.0, ry - 260.0))

    ry_rev = sy - len(rows_tbl) * row_h - 260.0
    msp.add_text(
        f"REV 0 | PRELIMINARY SHOP ISSUE | CODE: {model.meta.primary_code}/{model.meta.load_code} | PEB 360 — VERIFY & STAMP BEFORE FABRICATION",
        dxfattribs={"layer": "TEXT", "height": 125},
    ).set_placement((0.0, ry_rev))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
