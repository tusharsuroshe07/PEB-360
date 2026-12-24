"""Fabrication Shop Detail DXF (bolt-hole patterns, stiffener callouts, weld notes, base plate template)."""

from __future__ import annotations

import io

import ezdxf

from ..model.schema import AnalysisResult, ProjectModel


def export_shop_details_dxf(model: ProjectModel, result: AnalysisResult) -> bytes:
    """Export detailed connection fabrication drawings with bolt-hole coordinates & part marks."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    doc.layers.add("PLATE", color=4)
    doc.layers.add("BOLT_HOLES", color=3)
    doc.layers.add("SECTION", color=2)
    doc.layers.add("DIMENSIONS", color=7)
    doc.layers.add("TEXT", color=7)

    if result.connections is None:
        msp.add_text("No connection data available.", dxfattribs={"layer": "TEXT", "height": 100}).set_placement((0, 0))
    else:
        cursor_x = 0.0
        for j in result.connections.joints:
            pw = j.plate_width_mm
            ph = j.plate_height_mm
            hole_r = (j.bolt_diameter_mm + 2.0) * 0.5  # standard +2 mm clearance hole

            # Outer plate rectangle
            msp.add_lwpolyline(
                [(cursor_x, 0), (cursor_x + pw, 0), (cursor_x + pw, ph), (cursor_x, ph)],
                close=True,
                dxfattribs={"layer": "PLATE"},
            )
            # I-beam web & flange footprint
            cx = cursor_x + pw * 0.5
            msp.add_line((cx, ph * 0.12), (cx, ph * 0.88), dxfattribs={"layer": "SECTION"})
            msp.add_line((cx - pw * 0.38, ph * 0.12), (cx + pw * 0.38, ph * 0.12), dxfattribs={"layer": "SECTION"})
            msp.add_line((cx - pw * 0.38, ph * 0.88), (cx + pw * 0.38, ph * 0.88), dxfattribs={"layer": "SECTION"})

            # Bolt hole coordinates
            rows = max(2, j.bolt_rows or j.bolt_count // 2)
            gx = min(j.gauge_mm * 0.5, pw * 0.36)
            for ri in range(rows):
                by = 60.0 + ((ph - 120.0) * ri) / max(1, rows - 1)
                msp.add_circle((cx - gx, by), hole_r, dxfattribs={"layer": "BOLT_HOLES"})
                msp.add_circle((cx + gx, by), hole_r, dxfattribs={"layer": "BOLT_HOLES"})

            # Dimensions & shop notes
            msp.add_linear_dim(base=(cx, -140), p1=(cursor_x, 0), p2=(cursor_x + pw, 0), dxfattribs={"layer": "DIMENSIONS"}).render()
            msp.add_linear_dim(base=(cursor_x - 160, ph * 0.5), p1=(cursor_x, 0), p2=(cursor_x, ph), angle=90, dxfattribs={"layer": "DIMENSIONS"}).render()

            msp.add_text(f"{j.joint_id}: {j.label}", dxfattribs={"layer": "TEXT", "height": 55}).set_placement((cursor_x, ph + 190))
            msp.add_text(
                f"PL {pw:.0f}x{ph:.0f}x{j.plate_thickness_mm:.0f}mm | {j.bolt_count}xØ{j.bolt_diameter_mm+2} HOLE (M{j.bolt_diameter_mm} Gr.{j.bolt_grade})",
                dxfattribs={"layer": "TEXT", "height": 42},
            ).set_placement((cursor_x, ph + 120))
            msp.add_text(
                f"WELD: FL={j.flange_weld_mm:.0f}mm / WEB={j.web_weld_mm:.0f}mm FW | {'STIFFENER REQD' if j.requires_stiffener else 'UNSTIFFENED'}",
                dxfattribs={"layer": "TEXT", "height": 38},
            ).set_placement((cursor_x, ph + 60))

            cursor_x += pw + 680.0

    # Title
    msp.add_text(
        f"FABRICATION SHOP CONNECTION DETAILS — {model.meta.name}",
        dxfattribs={"layer": "TEXT", "height": 85},
    ).set_placement((0, -340))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
