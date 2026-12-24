"""DSTV (.nc1) CNC plate fabrication exporter bundled as a downloadable ZIP archive.

Produces one standards-aligned DSTV ``.nc1`` file per primary plate mark
(trapezoidal tapered webs + rectangular flanges) containing:
- ``ST`` header block (order, drawing, part mark, steel grade, qty, dimensions, thickness)
- ``AK`` outer contour polygon (exact tapered trapezoid for webs, rectangle for flanges)
- ``BO`` bolt-hole pattern (included for connection end-plates & base plates when provided)
- ``EN`` end marker
Plus ``manifest.txt`` summarizing total parts & weight for plasma/laser/drill CNC lines.
"""

from __future__ import annotations

import io
import zipfile

from ..model.schema import AnalysisResult, BOMItem, ProjectModel


def _build_plate_nc1(project_name: str, item: BOMItem) -> str:
    """Format a single primary web or flange plate as a DSTV .nc1 file."""
    L = item.length_mm
    w0 = item.width_start_mm
    w1 = item.width_end_mm
    w_max = max(w0, w1)
    thk = item.thickness_mm
    safe_mark = item.mark.replace(" ", "_")

    lines = [
        "ST",
        f"  {project_name[:32]}",
        f"  {safe_mark}",
        f"  {safe_mark}",
        f"  {safe_mark}",
        f"  {item.grade}",
        f"  {item.total_qty}",
        f"  PL{thk:g}x{w_max:g}",
        "  B",  # B = plate code in DSTV
        f"  {L:10.2f}",
        f"  {w_max:10.2f}",
        f"  {thk:10.2f}",
        f"  {thk:10.2f}",
        f"  {thk:10.2f}",
        "  0.00",
        f"  {item.unit_weight_kg:10.2f}",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "AK",
        f"  v  {0.0:9.2f}  {0.0:9.2f}  0.00",
        f"     {L:9.2f}  {0.0:9.2f}  0.00",
        f"     {L:9.2f}  {w1:9.2f}  0.00",
        f"     {0.0:9.2f}  {w0:9.2f}  0.00",
        f"     {0.0:9.2f}  {0.0:9.2f}  0.00",
        "EN",
        "",
    ]
    return "\n".join(lines)


def _build_connection_plate_nc1(project_name: str, joint) -> str:
    """Format a bolted moment end-plate / base-plate with ``BO`` bolt holes as DSTV .nc1."""
    pw = joint.plate_width_mm
    ph = joint.plate_height_mm
    thk = joint.plate_thickness_mm
    hole_dia = joint.bolt_diameter_mm + 2.0
    rows = max(2, joint.bolt_rows or joint.bolt_count // 2)
    gx = min(joint.gauge_mm * 0.5, pw * 0.36)
    cx = pw * 0.5
    safe_mark = joint.joint_id.replace(" ", "_")

    lines = [
        "ST",
        f"  {project_name[:32]}",
        f"  {safe_mark}",
        f"  {safe_mark}",
        f"  {safe_mark}",
        f"  PL{thk:g}",
        "  2",
        f"  PL{thk:g}x{pw:g}",
        "  B",
        f"  {ph:10.2f}",
        f"  {pw:10.2f}",
        f"  {thk:10.2f}",
        f"  {thk:10.2f}",
        f"  {thk:10.2f}",
        "  0.00",
        f"  {joint.est_steel_weight_kg:10.2f}",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "  0.00",
        "AK",
        f"  v  {0.0:9.2f}  {0.0:9.2f}  0.00",
        f"     {ph:9.2f}  {0.0:9.2f}  0.00",
        f"     {ph:9.2f}  {pw:9.2f}  0.00",
        f"     {0.0:9.2f}  {pw:9.2f}  0.00",
        f"     {0.0:9.2f}  {0.0:9.2f}  0.00",
        "BO",
    ]
    for ri in range(rows):
        by = 60.0 + ((ph - 120.0) * ri) / max(1, rows - 1)
        lines.append(f"  v  {by:9.2f}  {cx - gx:9.2f}  {hole_dia:7.2f}")
        lines.append(f"  v  {by:9.2f}  {cx + gx:9.2f}  {hole_dia:7.2f}")
    lines.extend(["EN", ""])
    return "\n".join(lines)


def export_nc1_zip(model: ProjectModel, result: AnalysisResult) -> bytes:
    """Bundle DSTV ``.nc1`` CNC files for all primary & connection plates into a ZIP archive."""
    buf = io.BytesIO()
    manifest_lines = [
        f"PEB 360 — DSTV (.nc1) CNC FABRICATION PACKAGE",
        f"Project: {model.meta.name}",
        f"Steel Grade: {model.meta.steel_grade.name}",
        f"Frames: {result.bom.num_frames}",
        "---",
    ]
    count = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for it in result.bom.items:
            fname = f"{it.mark.replace(' ', '_')}.nc1"
            zf.writestr(fname, _build_plate_nc1(model.meta.name, it))
            manifest_lines.append(
                f"{fname:20s}  PL {it.thickness_mm:4g}mm  {it.width_start_mm:6.0f}->{it.width_end_mm:6.0f} x {it.length_mm:7.0f}mm  QTY={it.total_qty}"
            )
            count += 1
        if result.connections:
            for j in result.connections.joints:
                fname = f"CONN_{j.joint_id}.nc1"
                zf.writestr(fname, _build_connection_plate_nc1(model.meta.name, j))
                manifest_lines.append(
                    f"{fname:20s}  PL {j.plate_thickness_mm:4g}mm  {j.plate_width_mm:6.0f} x {j.plate_height_mm:6.0f}mm  HOLES={j.bolt_count}xM{j.bolt_diameter_mm:g}"
                )
                count += 1
        manifest_lines.append("---")
        manifest_lines.append(f"Total NC1 files: {count}")
        zf.writestr("manifest.txt", "\n".join(manifest_lines) + "\n")
    return buf.getvalue()
