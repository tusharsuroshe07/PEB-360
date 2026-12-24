"""Roof Framing Plan & Purlin/Bracing Layout DXF (ezdxf R2010)."""

from __future__ import annotations

import io

import ezdxf

from ..model.schema import AnalysisResult, ProjectModel


def _grid_letter(idx: int) -> str:
    out = ""
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


def export_framing_plan_dxf(model: ProjectModel, result: AnalysisResult) -> bytes:
    """Export a Roof Framing Plan DXF with grids, rafters, purlins, eave struts, X-bracing & schedule."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    doc.layers.add("GRID", color=8, linetype="CENTER")
    doc.layers.add("RAFTERS", color=4)
    doc.layers.add("PURLINS", color=2)
    doc.layers.add("EAVE_STRUT", color=5)
    doc.layers.add("BRACING", color=1)
    doc.layers.add("ACCESSORY", color=6)
    doc.layers.add("DIMENSIONS", color=7)
    doc.layers.add("TEXT", color=7)

    z_list = result.frame_z_positions_mm
    len_mm = z_list[-1] if z_list else model.geometry.total_length_mm
    span_mm = model.geometry.span_mm
    margin = 2400.0

    # Grid lines (plan X = building length Z, plan Y = building span X)
    for idx, zm in enumerate(z_list):
        msp.add_line((zm, -margin), (zm, span_mm + margin), dxfattribs={"layer": "GRID"})
        lbl = _grid_letter(idx)
        for by in (-margin - 450.0, span_mm + margin + 450.0):
            msp.add_circle((zm, by), 420.0, dxfattribs={"layer": "GRID"})
            msp.add_text(lbl, dxfattribs={"layer": "TEXT", "height": 340}).set_placement((zm - 120.0, by - 160.0))
        # Primary portal rafter line
        msp.add_line((zm, 0.0), (zm, span_mm), dxfattribs={"layer": "RAFTERS"})

    for side_idx, cx in enumerate((0.0, span_mm), start=1):
        msp.add_line((-margin, cx), (len_mm + margin, cx), dxfattribs={"layer": "GRID"})
        for bx in (-margin - 450.0, len_mm + margin + 450.0):
            msp.add_circle((bx, cx), 420.0, dxfattribs={"layer": "GRID"})
            msp.add_text(str(side_idx), dxfattribs={"layer": "TEXT", "height": 340}).set_placement((bx - 100.0, cx - 160.0))

    # Purlins & Eave Struts (projected to roof plan)
    purlin_xs = sorted({round(sm.start[0], 1) for sm in result.secondary_members_3d if sm.kind == "purlin"})
    eave_xs = sorted({round(sm.start[0], 1) for sm in result.secondary_members_3d if sm.kind == "eave_strut"})

    for i, px in enumerate(purlin_xs, start=1):
        msp.add_line((0.0, px), (len_mm, px), dxfattribs={"layer": "PURLINS"})
        if len(z_list) >= 2:
            mid_z = 0.5 * (z_list[0] + z_list[1])
            msp.add_text(f"P{i}", dxfattribs={"layer": "TEXT", "height": 150}).set_placement((mid_z - 120.0, px + 80.0))

    for ex in eave_xs:
        msp.add_line((0.0, ex), (len_mm, ex), dxfattribs={"layer": "EAVE_STRUT"})
        lbl = "EAVE STRUT" if (ex < 100.0 or ex > span_mm - 100.0) else "RIDGE / VALLEY"
        msp.add_text(lbl, dxfattribs={"layer": "TEXT", "height": 160}).set_placement((len_mm * 0.5 - 800.0, ex + 100.0))

    # Roof X-Bracing in braced bays
    lat = result.lateral
    braced_bays = lat.braced_bay_indices if lat else [0, max(0, len(z_list) - 2)]
    braced_bays = sorted({b for b in braced_bays if 0 <= b < len(z_list) - 1})
    mid_y = span_mm * 0.5
    for b in braced_bays:
        z0, z1 = z_list[b], z_list[b + 1]
        for y0, y1 in ((0.0, mid_y), (mid_y, span_mm)):
            msp.add_line((z0, y0), (z1, y1), dxfattribs={"layer": "BRACING"})
            msp.add_line((z0, y1), (z1, y0), dxfattribs={"layer": "BRACING"})
        msp.add_text(
            f"X-BR Ø{lat.roof_brace_rod_dia_mm if lat else 20}",
            dxfattribs={"layer": "BRACING", "height": 180},
        ).set_placement((0.5 * (z0 + z1) - 550.0, mid_y * 0.5))

    # Monitor Vent / Canopy outlines (plan)
    acc = result.accessories
    if acc:
        boxes = acc.get("boxes_3d", []) if isinstance(acc, dict) else getattr(acc, "boxes_3d", [])
        for bx in boxes:
            kind = bx["kind"] if isinstance(bx, dict) else bx.kind
            if kind in ("monitor_vent", "canopy"):
                c = bx["center"] if isinstance(bx, dict) else bx.center
                s = bx["size"] if isinstance(bx, dict) else bx.size
                x0, x1 = c[2] - s[2] * 0.5, c[2] + s[2] * 0.5
                y0, y1 = c[0] - s[0] * 0.5, c[0] + s[0] * 0.5
                msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "ACCESSORY"})

    # Bay dimension chains
    for i in range(len(z_list) - 1):
        msp.add_linear_dim(base=(0.5 * (z_list[i] + z_list[i + 1]), -1550.0), p1=(z_list[i], 0.0), p2=(z_list[i + 1], 0.0), dxfattribs={"layer": "DIMENSIONS"}).render()
    msp.add_linear_dim(base=(len_mm * 0.5, -2250.0), p1=(0.0, 0.0), p2=(len_mm, 0.0), dxfattribs={"layer": "DIMENSIONS"}).render()
    msp.add_linear_dim(base=(-1850.0, span_mm * 0.5), p1=(0.0, 0.0), p2=(0.0, span_mm), angle=90, dxfattribs={"layer": "DIMENSIONS"}).render()

    # Title & Schedule
    ty = -3900.0
    msp.add_text(f"ROOF FRAMING & BRACING PLAN — {model.meta.name}", dxfattribs={"layer": "TEXT", "height": 360}).set_placement((0.0, ty))
    sched = [
        f"TOPOLOGY: {getattr(model.geometry, 'building_topology', 'gable').upper()} | SPAN: {span_mm/1000:.2f} m | LENGTH: {len_mm/1000:.2f} m | FRAMES: {len(z_list)}",
        f"PURLIN LINES: {len(purlin_xs)} x Cold-Formed Z-Purlin @ ~{model.geometry.purlin_spacing_mm:.0f} mm c/c ({model.meta.cold_formed_code})",
        f"EAVE STRUT: {lat.eave_strut_profile if lat else 'SHS 150x150'} | ROOF X-BRACE: Ø{lat.roof_brace_rod_dia_mm if lat else 20} mm ROD in bays {[b+1 for b in braced_bays]}",
        "NOTE: Preliminary framing layout generated by PEB 360. Licensed structural engineer must review & stamp.",
    ]
    for i, line in enumerate(sched):
        msp.add_text(line, dxfattribs={"layer": "TEXT", "height": 200}).set_placement((0.0, ty - 420.0 - i * 310.0))

    # Piece-Marked Secondary & Bracing Cut Schedule (right of main plan)
    sx0 = len_mm + margin + 1800.0
    sy0 = span_mm + 400.0
    num_bays = max(1, len(z_list) - 1)
    typ_bay_mm = model.geometry.typical_bay_width_mm
    girt_ys = sorted({round(sm.start[1], 1) for sm in result.secondary_members_3d if sm.kind == "girt"})
    n_braced = max(1, len(braced_bays))
    roof_diag_mm = ((typ_bay_mm ** 2) + ((span_mm * 0.5) ** 2)) ** 0.5
    wall_diag_mm = ((typ_bay_mm ** 2) + (model.geometry.eave_height_left_mm ** 2)) ** 0.5

    piece_rows = [
        ("MARK", "ELEMENT", "PROFILE / SPEC", "QTY", "CUT LEN (mm)"),
        ("P-1", "Roof Z-Purlin", f"Z200x75x20x2.0 ({model.meta.cold_formed_code})", str(len(purlin_xs) * num_bays), f"{typ_bay_mm + 600:.0f} (incl. lap)"),
        ("G-1", "Wall C-Girt", f"C175x65x20x1.8 ({model.meta.cold_formed_code})", str(max(2, len(girt_ys)) * 2 * num_bays), f"{typ_bay_mm:.0f}"),
        ("ES-1", "Eave Strut", lat.eave_strut_profile if lat else "SHS 150x150x5.0", str(max(2, len(eave_xs)) * num_bays), f"{typ_bay_mm:.0f}"),
        ("RB-1", "Roof X-Brace Rod", f"Ø{lat.roof_brace_rod_dia_mm if lat else 20} mm w/ turnbuckle", str(n_braced * 4), f"{roof_diag_mm:.0f}"),
        ("WB-1", "Wall X-Brace Rod", f"Ø{lat.wall_brace_rod_dia_mm if lat else 24} mm w/ clevis", str(n_braced * 4), f"{wall_diag_mm:.0f}"),
        ("WC-1", "End-Wall Wind Col", lat.wind_column_profile if lat else "ISMB 250", str((lat.wind_column_count_per_end if lat else 2) * 2), f"{model.geometry.eave_height_left_mm:.0f}+"),
    ]
    tbl_w = 13800.0
    row_h = 620.0
    msp.add_text("PIECE-MARKED SECONDARY & BRACING SCHEDULE", dxfattribs={"layer": "TEXT", "height": 260}).set_placement((sx0, sy0 + 300.0))
    col_xs = [sx0, sx0 + 1600.0, sx0 + 4900.0, sx0 + 9500.0, sx0 + 10900.0]
    for r_i, row in enumerate(piece_rows):
        ry = sy0 - r_i * row_h
        msp.add_lwpolyline([(sx0, ry), (sx0 + tbl_w, ry), (sx0 + tbl_w, ry - row_h), (sx0, ry - row_h)], close=True, dxfattribs={"layer": "DIMENSIONS"})
        for cx, val in zip(col_xs, row):
            msp.add_text(val, dxfattribs={"layer": "TEXT", "height": 175}).set_placement((cx + 120.0, ry - 410.0))

    # Revision & Title Block
    ry_rev = sy0 - (len(piece_rows) + 1) * row_h
    msp.add_text("REVISION BLOCK & TITLE", dxfattribs={"layer": "TEXT", "height": 240}).set_placement((sx0, ry_rev + 220.0))
    rev_rows = [
        ("REV", "DESCRIPTION", "AUTHOR", "STATUS"),
        ("0", "Preliminary Framing Issue", "PEB 360", "FOR REVIEW"),
        ("PROJECT", model.meta.name[:28], "CODE", f"{model.meta.primary_code}/{model.meta.load_code}"),
    ]
    rev_xs = [sx0, sx0 + 1800.0, sx0 + 7800.0, sx0 + 10400.0]
    for r_i, row in enumerate(rev_rows):
        ry = ry_rev - r_i * row_h
        msp.add_lwpolyline([(sx0, ry), (sx0 + tbl_w, ry), (sx0 + tbl_w, ry - row_h), (sx0, ry - row_h)], close=True, dxfattribs={"layer": "DIMENSIONS"})
        for cx, val in zip(rev_xs, row):
            msp.add_text(val, dxfattribs={"layer": "TEXT", "height": 165}).set_placement((cx + 120.0, ry - 400.0))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
