"""Itemized plate-level BOM / steel takeoff and CSV/XLSX exporters."""

from __future__ import annotations

import csv
import io
from collections import defaultdict

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from ..geometry.frame_builder import BuiltFrame
from ..model.schema import BOMItem, BOMSummary, ProjectModel


def compute_bom(model: ProjectModel, frame: BuiltFrame) -> BOMSummary:
    """Compute exact net primary plate BOM per frame and for the full building."""
    density = model.meta.steel_grade.density_kg_m3
    grade_name = model.meta.steel_grade.name
    num_frames = len(frame.frame_z_positions_mm)

    items: list[BOMItem] = []
    by_thickness: dict[str, float] = defaultdict(float)

    for idx, m in enumerate(frame.members, start=1):
        sec = m.section
        L = m.length_mm

        # Web plate (trapezoid)
        avg_dw = 0.5 * (sec.d_start_mm + sec.d_end_mm)
        web_vol_m3 = (avg_dw * sec.tw_mm * L) * 1e-9
        web_wt = web_vol_m3 * density
        web_area_m2 = (2.0 * avg_dw * L) * 1e-6

        items.append(
            BOMItem(
                mark=f"P-{m.id}-W",
                member_role=m.role,
                plate_type="web",
                grade=grade_name,
                thickness_mm=sec.tw_mm,
                width_start_mm=round(sec.d_start_mm, 1),
                width_end_mm=round(sec.d_end_mm, 1),
                length_mm=round(L, 1),
                qty_per_frame=1,
                num_frames=num_frames,
                total_qty=num_frames,
                unit_weight_kg=round(web_wt, 2),
                total_weight_kg=round(web_wt * num_frames, 2),
                surface_area_m2=round(web_area_m2 * num_frames, 2),
            )
        )
        by_thickness[f"{sec.tw_mm:g} mm"] += web_wt * num_frames

        # Outer & inner flange plates
        for ptype, code, bf, tf in [
            ("outer_flange", "FO", sec.bf_top_mm, sec.tf_top_mm),
            ("inner_flange", "FI", sec.bf_bot_mm, sec.tf_bot_mm),
        ]:
            fl_wt = (bf * tf * L * 1e-9) * density
            fl_area_m2 = (2.0 * (bf + tf) * L) * 1e-6
            items.append(
                BOMItem(
                    mark=f"P-{m.id}-{code}",
                    member_role=m.role,
                    plate_type=ptype,  # type: ignore[arg-type]
                    grade=grade_name,
                    thickness_mm=tf,
                    width_start_mm=round(bf, 1),
                    width_end_mm=round(bf, 1),
                    length_mm=round(L, 1),
                    qty_per_frame=1,
                    num_frames=num_frames,
                    total_qty=num_frames,
                    unit_weight_kg=round(fl_wt, 2),
                    total_weight_kg=round(fl_wt * num_frames, 2),
                    surface_area_m2=round(fl_area_m2 * num_frames, 2),
                )
            )
            by_thickness[f"{tf:g} mm"] += fl_wt * num_frames

    frame_wt = sum(it.unit_weight_kg for it in items)
    total_wt = sum(it.total_weight_kg for it in items)
    total_area = sum(it.surface_area_m2 for it in items)
    plan_area_m2 = (model.geometry.span_mm * model.geometry.total_length_mm) * 1e-6

    return BOMSummary(
        num_frames=num_frames,
        frame_weight_kg=round(frame_wt, 2),
        total_primary_weight_kg=round(total_wt, 2),
        total_surface_area_m2=round(total_area, 2),
        kg_per_m2_plan=round(total_wt / max(plan_area_m2, 1e-6), 2),
        weight_by_thickness_kg={k: round(v, 2) for k, v in sorted(by_thickness.items(), key=lambda kv: float(kv[0].split()[0]))},
        items=items,
    )


def export_bom_csv(bom: BOMSummary) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Mark",
            "Member Role",
            "Plate Type",
            "Grade",
            "Thickness (mm)",
            "Width Start (mm)",
            "Width End (mm)",
            "Length (mm)",
            "Qty/Frame",
            "Frames",
            "Total Qty",
            "Unit Wt (kg)",
            "Total Wt (kg)",
            "Surface Area (m2)",
        ]
    )
    for it in bom.items:
        writer.writerow(
            [
                it.mark,
                it.member_role,
                it.plate_type,
                it.grade,
                it.thickness_mm,
                it.width_start_mm,
                it.width_end_mm,
                it.length_mm,
                it.qty_per_frame,
                it.num_frames,
                it.total_qty,
                it.unit_weight_kg,
                it.total_weight_kg,
                it.surface_area_m2,
            ]
        )
    writer.writerow([])
    writer.writerow(["Summary", f"Frame Wt: {bom.frame_weight_kg} kg", f"Total Primary Wt: {bom.total_primary_weight_kg} kg", f"Steel Rate: {bom.kg_per_m2_plan} kg/m2"])
    return buf.getvalue().encode("utf-8")


def export_bom_xlsx(bom: BOMSummary, project_name: str = "PEB Project", full_bom=None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Plate BOM"

    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws.append([f"{project_name} — Primary Frame Plate BOM"])
    ws["A1"].font = Font(size=14, bold=True)
    ws.append([f"Frames: {bom.num_frames} | Wt/Frame: {bom.frame_weight_kg:.1f} kg | Total Primary: {bom.total_primary_weight_kg:.1f} kg ({bom.total_primary_weight_kg/1000:.2f} MT) | {bom.kg_per_m2_plan:.2f} kg/m² plan"])
    ws.append([])

    headers = [
        "Mark",
        "Member Role",
        "Plate Type",
        "Grade",
        "Thickness (mm)",
        "Width Start (mm)",
        "Width End (mm)",
        "Length (mm)",
        "Qty/Frame",
        "Frames",
        "Total Qty",
        "Unit Wt (kg)",
        "Total Wt (kg)",
        "Surface Area (m²)",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=4, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for it in bom.items:
        ws.append(
            [
                it.mark,
                it.member_role,
                it.plate_type,
                it.grade,
                it.thickness_mm,
                it.width_start_mm,
                it.width_end_mm,
                it.length_mm,
                it.qty_per_frame,
                it.num_frames,
                it.total_qty,
                it.unit_weight_kg,
                it.total_weight_kg,
                it.surface_area_m2,
            ]
        )

    ws.append([])
    ws.append(["Weight by Plate Thickness"])
    ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    for thk, wt in bom.weight_by_thickness_kg.items():
        ws.append([thk, wt, "kg"])

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(26, max(12, max_len + 2))

    # Optional Sheet 2: Full-Building Takeoff & Costing
    if full_bom is not None:
        ws2 = wb.create_sheet(title="Full Building BOM")
        ws2.append([f"{project_name} — Full-Building Warehouse Takeoff ({full_bom.currency})"])
        ws2["A1"].font = Font(size=14, bold=True)
        ws2.append([f"Total Steel: {full_bom.total_steel_kg/1000:.2f} MT ({full_bom.overall_steel_rate_kg_m2:.1f} kg/m²) | Concrete: {full_bom.total_concrete_m3:.2f} m³ | Est. Cost: {full_bom.est_total_cost:,.0f} {full_bom.currency}"])
        ws2.append([])
        h2 = ["Category", "Item", "Specification", "Unit", "Qty", f"Rate ({full_bom.currency})", f"Est. Cost ({full_bom.currency})"]
        ws2.append(h2)
        for col_idx in range(1, len(h2) + 1):
            c = ws2.cell(row=4, column=col_idx)
            c.fill = header_fill
            c.font = header_font
        for li in full_bom.items:
            ws2.append([li.category, li.item, li.spec, li.unit, li.qty, li.unit_rate, li.est_cost])
        ws2.append([])
        ws2.append(["", "TOTAL ESTIMATE", "", "", "", "", full_bom.est_total_cost])
        ws2.cell(row=ws2.max_row, column=2).font = Font(bold=True)
        ws2.cell(row=ws2.max_row, column=7).font = Font(bold=True)
        for col in ws2.columns:
            max_len = max(len(str(c.value or "")) for c in col)
            ws2.column_dimensions[col[0].column_letter].width = min(38, max(12, max_len + 2))

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
