"""Multi-view AutoCAD DXF generator (Elevation, Roof Bracing Plan, Side-Wall Elevation, Anchor Bolt Plan)."""

from __future__ import annotations

import io
import math

import ezdxf

from ..model.schema import AnalysisResult, ProjectModel


def export_frame_dxf(model: ProjectModel, result: AnalysisResult) -> bytes:
    """Generate a 4-view scaled DXF warehouse drawing package."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    doc.layers.add("STEEL_OUTLINE", color=4)    # cyan
    doc.layers.add("STEEL_CENTER", color=1)     # red
    doc.layers.add("BRACING", color=5)          # blue
    doc.layers.add("SECONDARY", color=8)        # gray
    doc.layers.add("GRID", color=9)             # light gray
    doc.layers.add("DIMENSIONS", color=2)       # yellow
    doc.layers.add("FOUNDATION", color=3)       # green
    doc.layers.add("TEXT", color=7)             # white

    node_map = {n.id: n for n in result.nodes}
    span = model.geometry.span_mm
    total_len = model.geometry.total_length_mm
    h_l = model.geometry.eave_height_left_mm
    h_r = model.geometry.eave_height_right_mm
    h_max = max(h_l, h_r)
    z_list = result.frame_z_positions_mm

    # ------------------------------------------------------------------
    # VIEW 1: Main Frame Elevation (origin 0, 0)
    # ------------------------------------------------------------------
    for m in result.members:
        n0 = node_map[m.start_node]
        n1 = node_map[m.end_node]
        dx, dy = n1.x_mm - n0.x_mm, n1.y_mm - n0.y_mm
        length = math.hypot(dx, dy)
        if length < 1.0:
            continue
        nx, ny = -dy / length, dx / length
        d0 = m.section.d_start_mm + m.section.tf_top_mm + m.section.tf_bot_mm
        d1 = m.section.d_end_mm + m.section.tf_top_mm + m.section.tf_bot_mm

        msp.add_line((n0.x_mm, n0.y_mm), (n1.x_mm, n1.y_mm), dxfattribs={"layer": "STEEL_CENTER"})
        p0_t = (n0.x_mm + nx * 0.5 * d0, n0.y_mm + ny * 0.5 * d0)
        p1_t = (n1.x_mm + nx * 0.5 * d1, n1.y_mm + ny * 0.5 * d1)
        p1_b = (n1.x_mm - nx * 0.5 * d1, n1.y_mm - ny * 0.5 * d1)
        p0_b = (n0.x_mm - nx * 0.5 * d0, n0.y_mm - ny * 0.5 * d0)
        msp.add_lwpolyline([p0_t, p1_t, p1_b, p0_b], close=True, dxfattribs={"layer": "STEEL_OUTLINE"})

    for n in result.nodes:
        if n.support != "none":
            w, h = 900.0, 600.0
            msp.add_lwpolyline(
                [(n.x_mm - w / 2, -h), (n.x_mm + w / 2, -h), (n.x_mm + w / 2, 0), (n.x_mm - w / 2, 0)],
                close=True,
                dxfattribs={"layer": "FOUNDATION"},
            )
            msp.add_text(n.support.upper(), dxfattribs={"layer": "TEXT", "height": 220}).set_placement((n.x_mm - 260, -h - 320))

    msp.add_linear_dim(base=(span / 2, -1400), p1=(0, 0), p2=(span, 0), dxfattribs={"layer": "DIMENSIONS"}).render()
    msp.add_linear_dim(base=(-1800, h_l / 2), p1=(0, 0), p2=(0, h_l), angle=90, dxfattribs={"layer": "DIMENSIONS"}).render()
    msp.add_text(
        f"VIEW 1: MAIN FRAME ELEVATION — {model.meta.name} ({span/1000:.1f}m SPAN)",
        dxfattribs={"layer": "TEXT", "height": 360},
    ).set_placement((0, h_max + 3100))
    msp.add_text(
        f"Code: {result.code_pack} | Grade: {model.meta.steel_grade.name} | {result.status} | D/C={result.max_strength_ratio:.3f}",
        dxfattribs={"layer": "TEXT", "height": 220},
    ).set_placement((0, h_max + 2600))

    # ------------------------------------------------------------------
    # VIEW 2: Roof Framing & X-Bracing Plan (right of View 1)
    # ------------------------------------------------------------------
    plan_x0 = span + 7000.0
    ridge_x = span * model.geometry.ridge_offset_ratio
    for z_pos in z_list:
        msp.add_line((plan_x0, z_pos), (plan_x0 + span, z_pos), dxfattribs={"layer": "STEEL_CENTER"})
    # Ridge line
    msp.add_line((plan_x0 + ridge_x, 0), (plan_x0 + ridge_x, total_len), dxfattribs={"layer": "STEEL_OUTLINE"})
    msp.add_lwpolyline(
        [(plan_x0, 0), (plan_x0 + span, 0), (plan_x0 + span, total_len), (plan_x0, total_len)],
        close=True,
        dxfattribs={"layer": "GRID"},
    )
    # Braced bays X-bracing
    if result.lateral:
        for b_idx in result.lateral.braced_bay_indices:
            if b_idx + 1 >= len(z_list):
                continue
            z0, z1 = z_list[b_idx], z_list[b_idx + 1]
            msp.add_line((plan_x0, z0), (plan_x0 + ridge_x, z1), dxfattribs={"layer": "BRACING"})
            msp.add_line((plan_x0 + ridge_x, z0), (plan_x0, z1), dxfattribs={"layer": "BRACING"})
            msp.add_line((plan_x0 + ridge_x, z0), (plan_x0 + span, z1), dxfattribs={"layer": "BRACING"})
            msp.add_line((plan_x0 + span, z0), (plan_x0 + ridge_x, z1), dxfattribs={"layer": "BRACING"})
    msp.add_text(
        f"VIEW 2: ROOF FRAMING & X-BRACING PLAN (L={total_len/1000:.1f}m)",
        dxfattribs={"layer": "TEXT", "height": 340},
    ).set_placement((plan_x0, total_len + 1200))

    # ------------------------------------------------------------------
    # VIEW 3: Side-Wall Elevation & Wall Bracing (below View 2)
    # ------------------------------------------------------------------
    sw_x0 = plan_x0
    sw_y0 = -h_max - 5000.0
    for z_pos in z_list:
        msp.add_line((sw_x0 + z_pos, sw_y0), (sw_x0 + z_pos, sw_y0 + h_l), dxfattribs={"layer": "STEEL_OUTLINE"})
    msp.add_line((sw_x0, sw_y0 + h_l), (sw_x0 + total_len, sw_y0 + h_l), dxfattribs={"layer": "STEEL_CENTER"})
    # Girt lines
    n_g = max(2, int(h_l // model.geometry.girt_spacing_mm))
    for i in range(1, n_g):
        gy = sw_y0 + h_l * (i / n_g)
        msp.add_line((sw_x0, gy), (sw_x0 + total_len, gy), dxfattribs={"layer": "SECONDARY"})
    if result.lateral:
        for b_idx in result.lateral.braced_bay_indices:
            if b_idx + 1 >= len(z_list):
                continue
            x0, x1 = sw_x0 + z_list[b_idx], sw_x0 + z_list[b_idx + 1]
            msp.add_line((x0, sw_y0), (x1, sw_y0 + h_l), dxfattribs={"layer": "BRACING"})
            msp.add_line((x0, sw_y0 + h_l), (x1, sw_y0), dxfattribs={"layer": "BRACING"})
    msp.add_text(
        f"VIEW 3: SIDE-WALL ELEVATION & WALL X-BRACING",
        dxfattribs={"layer": "TEXT", "height": 340},
    ).set_placement((sw_x0, sw_y0 + h_l + 900))

    # ------------------------------------------------------------------
    # VIEW 4: Anchor Bolt & Footing Layout Plan + Connection Schedule
    # ------------------------------------------------------------------
    ab_x0 = 0.0
    ab_y0 = -max(total_len, 18000.0) - 9000.0
    if result.foundation:
        fl = result.foundation.footing_length_mm
        fw = result.foundation.footing_width_mm
        for z_pos in z_list:
            for fx in (0.0, span):
                msp.add_lwpolyline(
                    [
                        (ab_x0 + fx - fw / 2, ab_y0 + z_pos - fl / 2),
                        (ab_x0 + fx + fw / 2, ab_y0 + z_pos - fl / 2),
                        (ab_x0 + fx + fw / 2, ab_y0 + z_pos + fl / 2),
                        (ab_x0 + fx - fw / 2, ab_y0 + z_pos + fl / 2),
                    ],
                    close=True,
                    dxfattribs={"layer": "FOUNDATION"},
                )
                msp.add_circle((ab_x0 + fx, ab_y0 + z_pos), 180, dxfattribs={"layer": "STEEL_OUTLINE"})
    msp.add_text(
        "VIEW 4: ANCHOR BOLT & ISOLATED FOOTING PLAN",
        dxfattribs={"layer": "TEXT", "height": 340},
    ).set_placement((ab_x0, ab_y0 + total_len + 2000))

    # Connection & Base Plate Schedule Block (below View 1)
    if result.connections is not None:
        sy = -3200.0
        msp.add_text(
            f"CONNECTION & BASE PLATE SCHEDULE ({result.connections.code_basis})",
            dxfattribs={"layer": "TEXT", "height": 300},
        ).set_placement((0, sy))
        sy -= 520.0
        for j in result.connections.joints:
            stiff_note = " [STIFFENER]" if j.requires_stiffener else ""
            lug_note = " [SHEAR KEY]" if j.requires_shear_key else ""
            line = (
                f"{j.joint_id}: PL {j.plate_width_mm:.0f}x{j.plate_height_mm:.0f}x{j.plate_thickness_mm:.0f}mm | "
                f"{j.bolt_count}xM{j.bolt_diameter_mm} Gr.{j.bolt_grade} | "
                f"WELD {j.flange_weld_mm:.0f}/{j.web_weld_mm:.0f}mm | D/C={j.max_ratio:.3f} [{j.status}]{stiff_note}{lug_note}"
            )
            msp.add_text(line, dxfattribs={"layer": "TEXT", "height": 210}).set_placement((0, sy))
            sy -= 360.0

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
