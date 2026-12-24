"""Anchor-Bolt Setting Plan & Foundation Grid DXF (ezdxf R2010).

Generates a civil/erection setting-out drawing showing:
- Full building column grid (A, B, C... longitudinal bays × 1, 2... transverse lines)
- Isolated footing pad outlines + pedestal outlines + base-plate outlines
- Exact anchor-bolt circle locations (4 pinned / 6 fixed per column)
- Bay spacing dimension chains (supports unequal bays!) and overall span/length
- Footing & anchor-bolt schedule block for site execution
"""

from __future__ import annotations

import io

import ezdxf

from ..model.schema import AnalysisResult, ProjectModel


def _grid_letter(idx: int) -> str:
    # 0 -> A, 1 -> B, ..., 25 -> Z, 26 -> AA
    out = ""
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


def export_anchor_bolt_plan_dxf(model: ProjectModel, result: AnalysisResult) -> bytes:
    """Export an Anchor-Bolt Setting Plan & Foundation Grid DXF drawing."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    doc.layers.add("GRID", color=8, linetype="CENTER")
    doc.layers.add("FOOTING", color=6)
    doc.layers.add("PEDESTAL", color=4)
    doc.layers.add("BASEPLATE", color=2)
    doc.layers.add("ANCHORS", color=3)
    doc.layers.add("DIMENSIONS", color=7)
    doc.layers.add("TEXT", color=7)

    g = model.geometry
    z_list = result.frame_z_positions_mm
    len_mm = z_list[-1] if z_list else g.total_length_mm
    span_mm = g.span_mm

    # Support column X positions across the frame
    sup_nodes = sorted([n for n in result.nodes if n.support != "none"], key=lambda n: n.x_mm)
    col_xs = [n.x_mm for n in sup_nodes]

    fdn = result.foundation
    fl = fdn.footing_length_mm if fdn else 2000.0
    fw = fdn.footing_width_mm if fdn else 2000.0
    ped_l = fdn.pedestal_length_mm if fdn else 600.0
    ped_w = fdn.pedestal_width_mm if fdn else 600.0

    base_j = next((j for j in (result.connections.joints if result.connections else []) if j.joint_type == "base_plate"), None)
    bp_w = base_j.plate_width_mm if base_j else 400.0
    bp_h = base_j.plate_height_mm if base_j else 500.0
    bolt_dia = base_j.bolt_diameter_mm if base_j else 24.0
    bolt_count = base_j.bolt_count if base_j else (6 if g.base_condition.value == "fixed" else 4)
    bolt_grade = base_j.bolt_grade if base_j else "5.6"
    embed_mm = base_j.embedment_mm if base_j else 600.0

    margin = 2600.0

    # Grid lines: plan uses X = building length (Z), Y = building span (X)
    for idx, zm in enumerate(z_list):
        msp.add_line((zm, -margin), (zm, span_mm + margin), dxfattribs={"layer": "GRID"})
        lbl = _grid_letter(idx)
        for by in (-margin - 450.0, span_mm + margin + 450.0):
            msp.add_circle((zm, by), 420.0, dxfattribs={"layer": "GRID"})
            msp.add_text(lbl, dxfattribs={"layer": "TEXT", "height": 340}).set_placement((zm - 120.0, by - 160.0))

    for idx, cx in enumerate(col_xs):
        msp.add_line((-margin, cx), (len_mm + margin, cx), dxfattribs={"layer": "GRID"})
        lbl = str(idx + 1)
        for bx in (-margin - 450.0, len_mm + margin + 450.0):
            msp.add_circle((bx, cx), 420.0, dxfattribs={"layer": "GRID"})
            msp.add_text(lbl, dxfattribs={"layer": "TEXT", "height": 340}).set_placement((bx - 100.0, cx - 160.0))

    # Draw footing pad, pedestal, base plate & anchor bolts at every grid intersection
    rows = max(2, bolt_count // 2)
    for f_idx, zm in enumerate(z_list):
        for c_idx, cx in enumerate(col_xs):
            # Footing pad
            msp.add_lwpolyline(
                [(zm - fl * 0.5, cx - fw * 0.5), (zm + fl * 0.5, cx - fw * 0.5), (zm + fl * 0.5, cx + fw * 0.5), (zm - fl * 0.5, cx + fw * 0.5)],
                close=True,
                dxfattribs={"layer": "FOOTING"},
            )
            # Pedestal
            msp.add_lwpolyline(
                [(zm - ped_l * 0.5, cx - ped_w * 0.5), (zm + ped_l * 0.5, cx - ped_w * 0.5), (zm + ped_l * 0.5, cx + ped_w * 0.5), (zm - ped_l * 0.5, cx + ped_w * 0.5)],
                close=True,
                dxfattribs={"layer": "PEDESTAL"},
            )
            # Base plate
            msp.add_lwpolyline(
                [(zm - bp_w * 0.5, cx - bp_h * 0.5), (zm + bp_w * 0.5, cx - bp_h * 0.5), (zm + bp_w * 0.5, cx + bp_h * 0.5), (zm - bp_w * 0.5, cx + bp_h * 0.5)],
                close=True,
                dxfattribs={"layer": "BASEPLATE"},
            )
            # Anchor bolts (4 pinned / 6 fixed)
            bx_off = min(bp_w * 0.34, 150.0)
            for ri in range(rows):
                by_off = -bp_h * 0.34 + (bp_h * 0.68 * ri) / max(1, rows - 1)
                msp.add_circle((zm - bx_off, cx + by_off), max(bolt_dia * 0.7, 25.0), dxfattribs={"layer": "ANCHORS"})
                msp.add_circle((zm + bx_off, cx + by_off), max(bolt_dia * 0.7, 25.0), dxfattribs={"layer": "ANCHORS"})

            msp.add_text(
                f"F1 ({_grid_letter(f_idx)}{c_idx + 1})",
                dxfattribs={"layer": "TEXT", "height": 180},
            ).set_placement((zm - fl * 0.45, cx + fw * 0.5 + 110.0))

    # Bay spacing dimension chain along bottom
    for i in range(len(z_list) - 1):
        msp.add_linear_dim(
            base=(0.5 * (z_list[i] + z_list[i + 1]), -1700.0),
            p1=(z_list[i], 0.0),
            p2=(z_list[i + 1], 0.0),
            dxfattribs={"layer": "DIMENSIONS"},
        ).render()
    # Overall length & span dimensions
    msp.add_linear_dim(
        base=(len_mm * 0.5, -2400.0),
        p1=(0.0, 0.0),
        p2=(len_mm, 0.0),
        dxfattribs={"layer": "DIMENSIONS"},
    ).render()
    msp.add_linear_dim(
        base=(-1900.0, span_mm * 0.5),
        p1=(0.0, 0.0),
        p2=(0.0, span_mm),
        angle=90,
        dxfattribs={"layer": "DIMENSIONS"},
    ).render()

    # Schedule & Title block below drawing
    ty = -4200.0
    msp.add_text(f"ANCHOR-BOLT SETTING PLAN & FOUNDATION GRID — {model.meta.name}", dxfattribs={"layer": "TEXT", "height": 360}).set_placement((0.0, ty))
    notes = [
        f"BASE PLATE: PL {bp_w:.0f} x {bp_h:.0f} x {base_j.plate_thickness_mm if base_j else 20:.0f} mm ({g.base_condition.value.upper()} BASE)",
        f"ANCHOR BOLTS: {bolt_count} x M{bolt_dia:.0f} Gr.{bolt_grade} per column | Embedment = {embed_mm:.0f} mm",
        f"FOOTING F1: {fl:.0f} x {fw:.0f} x {fdn.footing_thickness_mm if fdn else 450:.0f} mm | Pedestal: {ped_l:.0f} x {ped_w:.0f} x {fdn.pedestal_height_mm if fdn else 600:.0f} mm",
        f"REBAR: {fdn.main_rebar_spec if fdn else 'T12 @ 150 c/c'} | SBC: {fdn.allowable_sbc_kpa if fdn else 150:.0f} kPa | Concrete: {fdn.total_concrete_m3 if fdn else 0:.2f} m3",
        "NOTE: Preliminary setting-out drawing. Licensed structural engineer must verify & stamp before construction.",
    ]
    for i, line in enumerate(notes):
        msp.add_text(line, dxfattribs={"layer": "TEXT", "height": 210}).set_placement((0.0, ty - 420.0 - i * 320.0))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
