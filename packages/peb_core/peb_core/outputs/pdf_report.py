"""Printable PDF structural calculation report generated via pure-Python ReportLab."""

from __future__ import annotations

import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..model.schema import AnalysisResult, ProjectModel


def export_pdf_report(model: ProjectModel, result: AnalysisResult) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"{model.meta.name} - PEB Design Calculation Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleDark", parent=styles["Title"], textColor=colors.HexColor("#0F172A"), fontSize=16)
    h2_style = ParagraphStyle("H2Dark", parent=styles["Heading2"], textColor=colors.HexColor("#1E3A8A"), fontSize=12, spaceBefore=10)
    body = styles["BodyText"]
    body.fontSize = 9

    story = [
        Paragraph(f"PEB Structural Design Calculation Report", title_style),
        Paragraph(f"<b>Project:</b> {model.meta.name} &nbsp;|&nbsp; <b>Location:</b> {model.meta.location} &nbsp;|&nbsp; <b>Steel Grade:</b> {model.meta.steel_grade.name} (fy={model.meta.steel_grade.fy_mpa:.0f} MPa)", body),
        Paragraph(f"<b>Design Standard Pack:</b> {result.code_pack}", body),
        Spacer(1, 4 * mm),
    ]

    # Executive Summary Table
    status_color = colors.HexColor("#15803D") if result.status == "PASS" else colors.HexColor("#B91C1C")
    summary_data = [
        ["Overall Status", "Max Strength D/C", "Max Serviceability D/C", "Frame Wt (kg)", "Total Primary (MT)", "Rate (kg/m²)"],
        [
            result.status,
            f"{result.max_strength_ratio:.3f}",
            f"{result.max_serviceability_ratio:.3f}",
            f"{result.bom.frame_weight_kg:.1f}",
            f"{result.bom.total_primary_weight_kg / 1000.0:.2f}",
            f"{result.bom.kg_per_m2_plan:.2f}",
        ],
    ]
    t_sum = Table(summary_data, colWidths=[28 * mm, 30 * mm, 34 * mm, 27 * mm, 31 * mm, 26 * mm])
    t_sum.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TEXTCOLOR", (0, 1), (0, 1), status_color),
                ("FONTNAME", (0, 1), (0, 1), "Helvetica-Bold"),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F8FAFC")),
            ]
        )
    )
    story.append(t_sum)
    story.append(Spacer(1, 3 * mm))

    # Geometry & Load Summary
    story.append(Paragraph("1. Geometry & Loading Basis", h2_style))
    ws = result.wind_summary
    ss = result.seismic_summary
    geo_data = [
        ["Span (m)", "Length (m)", "Eave L / R (m)", "Roof Slope (°)", "Base Condition", "Bays"],
        [
            f"{model.geometry.span_mm/1000:.2f}",
            f"{model.geometry.total_length_mm/1000:.2f}",
            f"{model.geometry.eave_height_left_mm/1000:.2f} / {model.geometry.eave_height_right_mm/1000:.2f}",
            f"{model.geometry.roof_slope_deg:.2f}",
            model.geometry.base_condition.value.upper(),
            f"{len(model.geometry.bay_spacings_mm)} (typ {model.geometry.typical_bay_width_mm/1000:.2f}m)",
        ],
    ]
    t_geo = Table(geo_data, colWidths=[24 * mm, 24 * mm, 32 * mm, 26 * mm, 30 * mm, 40 * mm])
    t_geo.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#94A3B8")),
            ]
        )
    )
    story.append(t_geo)
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            f"<b>Wind (IS 875 Pt 3:2015):</b> Vb={ws.vb_mps} m/s, k1={ws.k1}, k2={ws.k2}, k3={ws.k3}, k4={ws.k4}, Vz={ws.vz_mps} m/s, pz={ws.pz_kpa} kPa, pd={ws.pd_kpa} kPa, Cpi={ws.cpi_values}.<br/>"
            f"<b>Seismic (IS 1893:2016):</b> Zone {ss.zone} (Z={ss.zone_factor_z}), T={ss.period_sec} s, Sa/g={ss.sa_by_g}, Ah={ss.ah}, W={ss.seismic_weight_kn} kN, Vb={ss.base_shear_kn} kN.",
            body,
        )
    )

    # Member Design Summary
    story.append(Paragraph(f"2. Member Design Summary ({model.meta.primary_code})", h2_style))
    mem_rows = [["Member", "Role", "Governing Combo", "Governing Check", "D/C", "Mass (kg)", "Stiffener?", "Status"]]
    for ms in result.member_summaries:
        mem_rows.append(
            [
                ms.member_id,
                ms.role,
                ms.governing_combo,
                ms.governing_check,
                f"{ms.max_ratio:.3f}",
                f"{ms.mass_kg:.1f}",
                "Check" if ms.requires_web_stiffener else "No",
                ms.status,
            ]
        )
    t_mem = Table(mem_rows, colWidths=[17 * mm, 30 * mm, 36 * mm, 31 * mm, 14 * mm, 18 * mm, 16 * mm, 14 * mm])
    t_mem.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("ALIGN", (4, 1), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ]
        )
    )
    story.append(t_mem)

    # Serviceability
    svc = result.serviceability
    story.append(Paragraph("3. Serviceability Checks (IS 800 Table 6)", h2_style))
    story.append(
        Paragraph(
            f"<b>Eave Sway:</b> {svc.eave_sway_mm:.2f} mm / {svc.allowable_sway_mm:.2f} mm (D/C={svc.sway_ratio:.3f}, {svc.sway_status}) — {svc.sway_governing_combo}<br/>"
            f"<b>Apex Deflection:</b> {svc.apex_deflection_mm:.2f} mm / {svc.allowable_roof_deflection_mm:.2f} mm (D/C={svc.roof_deflection_ratio:.3f}, {svc.roof_status}) — {svc.roof_governing_combo}",
            body,
        )
    )

    # BOM
    story.append(Paragraph("4. Primary Frame Plate BOM", h2_style))
    bom_rows = [["Mark", "Type", "Grade", "Thk", "W1/W2 (mm)", "Len (mm)", "Total Qty", "Total Wt (kg)"]]
    for it in result.bom.items:
        bom_rows.append(
            [
                it.mark,
                it.plate_type,
                it.grade,
                f"{it.thickness_mm:g}",
                f"{it.width_start_mm:.0f}/{it.width_end_mm:.0f}",
                f"{it.length_mm:.0f}",
                str(it.total_qty),
                f"{it.total_weight_kg:.1f}",
            ]
        )
    t_bom = Table(bom_rows, colWidths=[24 * mm, 24 * mm, 16 * mm, 12 * mm, 28 * mm, 22 * mm, 20 * mm, 30 * mm])
    t_bom.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ]
        )
    )
    story.append(t_bom)

    # 5. Connections & Base Plates
    if result.connections is not None:
        conn = result.connections
        story.append(Paragraph(f"5. Connections & Base Plates ({conn.code_basis})", h2_style))
        story.append(
            Paragraph(
                f"<b>Status:</b> {conn.status} &nbsp;|&nbsp; <b>Bolt Grade:</b> {conn.bolt_grade} &nbsp;|&nbsp; "
                f"<b>Anchor Grade:</b> {conn.anchor_grade} &nbsp;|&nbsp; <b>Concrete:</b> M{conn.concrete_fck_mpa:.0f} &nbsp;|&nbsp; "
                f"<b>Conn. Steel/Frame:</b> {conn.total_connection_steel_per_frame_kg:.1f} kg &nbsp;|&nbsp; "
                f"<b>Bolts/Frame:</b> {conn.total_bolts_per_frame} (+{conn.total_anchors_per_frame} anchors)",
                body,
            )
        )
        story.append(Spacer(1, 1.5 * mm))
        c_rows = [["Joint", "Plate (W×H×T mm)", "Bolts / Anchors", "Weld (F/W)", "Embed", "D/C", "Status"]]
        for j in conn.joints:
            c_rows.append(
                [
                    j.label,
                    f"{j.plate_width_mm:.0f}×{j.plate_height_mm:.0f}×{j.plate_thickness_mm:.0f}",
                    f"{j.bolt_count}×M{j.bolt_diameter_mm} Gr.{j.bolt_grade}",
                    f"{j.flange_weld_mm:.0f}/{j.web_weld_mm:.0f} mm",
                    f"{j.embedment_mm:.0f} mm" if j.embedment_mm > 0 else "—",
                    f"{j.max_ratio:.3f}",
                    j.status,
                ]
            )
        t_conn = Table(c_rows, colWidths=[49 * mm, 29 * mm, 32 * mm, 20 * mm, 18 * mm, 14 * mm, 14 * mm])
        t_conn.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.2),
                    ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        story.append(t_conn)

    # 6. Lateral Bracing & Foundations
    if result.lateral is not None:
        lat = result.lateral
        story.append(Paragraph("6. Lateral Bracing & End-Wall System", h2_style))
        story.append(
            Paragraph(
                f"<b>Status:</b> {lat.status} &nbsp;|&nbsp; <b>Long. Wind Force:</b> {lat.longitudinal_wind_force_kn:.1f} kN &nbsp;|&nbsp; "
                f"<b>Roof Brace:</b> Ø{lat.roof_brace_rod_dia_mm} mm &nbsp;|&nbsp; <b>Wall Brace:</b> Ø{lat.wall_brace_rod_dia_mm} mm &nbsp;|&nbsp; "
                f"<b>Eave Strut:</b> {lat.eave_strut_profile} &nbsp;|&nbsp; <b>Wind Col:</b> {lat.wind_column_count_per_end}× {lat.wind_column_profile} / end &nbsp;|&nbsp; "
                f"<b>Steel:</b> {lat.total_lateral_steel_kg:.0f} kg",
                body,
            )
        )
    if result.foundation is not None:
        fd = result.foundation
        story.append(Paragraph("7. Preliminary Foundation Sizing (RCC Pad + Pedestal)", h2_style))
        story.append(
            Paragraph(
                f"<b>Status:</b> {fd.status} &nbsp;|&nbsp; <b>Pad:</b> {fd.footing_length_mm/1000:.2f}×{fd.footing_width_mm/1000:.2f}×{fd.footing_thickness_mm/1000:.2f} m (Df={fd.foundation_depth_mm/1000:.2f} m) &nbsp;|&nbsp; "
                f"<b>Pedestal:</b> {fd.pedestal_width_mm:.0f}×{fd.pedestal_length_mm:.0f}×{fd.pedestal_height_mm:.0f} mm &nbsp;|&nbsp; "
                f"<b>Bearing:</b> {fd.bearing_pressure_kpa:.1f}/{fd.allowable_sbc_kpa:.1f} kPa &nbsp;|&nbsp; "
                f"<b>Uplift FOS:</b> {fd.uplift_fos:.2f} &nbsp;|&nbsp; <b>Total Concrete:</b> {fd.total_concrete_m3:.2f} m³ &nbsp;|&nbsp; "
                f"<b>Rebar:</b> {fd.total_rebar_kg:.0f} kg ({fd.main_rebar_spec})",
                body,
            )
        )
    if result.full_bom is not None:
        fb = result.full_bom
        story.append(Paragraph(f"8. Full-Building Material & Cost Summary ({fb.currency})", h2_style))
        story.append(
            Paragraph(
                f"<b>Total Steel:</b> {fb.total_steel_kg/1000:.2f} MT ({fb.overall_steel_rate_kg_m2:.1f} kg/m² plan) &nbsp;|&nbsp; "
                f"<b>Roof Sheeting:</b> {fb.roof_sheeting_area_m2:.0f} m² &nbsp;|&nbsp; <b>Wall Sheeting:</b> {fb.wall_sheeting_area_m2:.0f} m² &nbsp;|&nbsp; "
                f"<b>Est. Total Cost:</b> {fb.est_total_cost:,.0f} {fb.currency}",
                body,
            )
        )

    story.append(Spacer(1, 5 * mm))
    story.append(
        Paragraph(
            "<i>Disclaimer: This automated report is for preliminary/engineer-assisted design only. Verify all tapered-member buckling checks, connection designs, foundation reactions, and BIS code editions with a licensed structural engineer before fabrication or construction.</i>",
            body,
        )
    )

    doc.build(story)
    return buf.getvalue()
