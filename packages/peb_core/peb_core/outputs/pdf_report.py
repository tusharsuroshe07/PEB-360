"""Printable PDF structural calculation report generated via pure-Python ReportLab."""

from __future__ import annotations

import io
import zlib
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..model.schema import AnalysisResult, ProjectModel
from .quote_pdf import _decode_snapshot, _p, _safe_text


class _NumberedCanvas(pdf_canvas.Canvas):
    """Two-pass canvas printing accurate ``Page X of Y`` footers on every page."""

    def __init__(self, *args, ref_code: str = "", project_name: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []
        self._ref_code = ref_code
        self._project_name = project_name

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_page_footer(num_pages)
            super().showPage()
        super().save()

    def _draw_page_footer(self, total_pages: int) -> None:
        self.saveState()
        page_w, _ = A4
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.5)
        self.line(15 * mm, 11 * mm, page_w - 15 * mm, 11 * mm)
        self.setFont("Helvetica", 7)
        self.setFillColor(colors.HexColor("#64748B"))
        left = _safe_text(f"PEB 360 Structural Calculation Report  |  {self._project_name}  |  Ref: {self._ref_code}")
        self.drawString(15 * mm, 7.5 * mm, left[:96])
        self.drawRightString(page_w - 15 * mm, 7.5 * mm, f"Page {self._pageNumber} of {total_pages}")
        self.restoreState()


def export_pdf_report(
    model: ProjectModel,
    result: AnalysisResult,
    snapshot_data_url: str | None = None,
) -> bytes:
    """Build a clean, wrapped, reconciled engineering calculation report PDF."""
    buf = io.BytesIO()
    ref_code = f"CALC-{zlib.crc32(model.meta.name.encode('utf-8')) % 9000 + 1000}"
    today_str = datetime.now(timezone.utc).strftime("%d %b %Y")

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=12 * mm,
        bottomMargin=15 * mm,
        title=_safe_text(f"{model.meta.name} - PEB 360 Calculation Report"),
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CalcTitle",
        parent=styles["Title"],
        textColor=colors.white,
        fontSize=11.5,
        leading=14,
        alignment=TA_LEFT,
        spaceBefore=0,
        spaceAfter=0,
    )
    sub_l = ParagraphStyle("CalcSubL", parent=styles["BodyText"], textColor=colors.HexColor("#CBD5E1"), fontSize=7.6, leading=10, alignment=TA_LEFT)
    sub_r = ParagraphStyle("CalcSubR", parent=sub_l, alignment=TA_RIGHT)
    h2_style = ParagraphStyle("CalcH2", parent=styles["Heading2"], textColor=colors.HexColor("#0F172A"), fontSize=10, leading=12.5, spaceBefore=8, spaceAfter=3)
    body = ParagraphStyle("CalcBody", parent=styles["BodyText"], fontSize=7.6, leading=10.5, textColor=colors.HexColor("#1E293B"))
    small = ParagraphStyle("CalcSmall", parent=styles["BodyText"], fontSize=7.0, leading=9.5, textColor=colors.HexColor("#475569"))

    cell_l = ParagraphStyle("CCellL", parent=styles["BodyText"], fontSize=6.8, leading=8.6, alignment=TA_LEFT, textColor=colors.HexColor("#0F172A"))
    cell_lb = ParagraphStyle("CCellLB", parent=cell_l, fontName="Helvetica-Bold")
    cell_c = ParagraphStyle("CCellC", parent=cell_l, alignment=TA_CENTER)
    cell_r = ParagraphStyle("CCellR", parent=cell_l, alignment=TA_RIGHT)
    cell_rb = ParagraphStyle("CCellRB", parent=cell_r, fontName="Helvetica-Bold")
    hdr_l = ParagraphStyle("CHdrL", parent=cell_l, fontName="Helvetica-Bold", textColor=colors.white, fontSize=6.9)
    hdr_c = ParagraphStyle("CHdrC", parent=hdr_l, alignment=TA_CENTER)
    hdr_r = ParagraphStyle("CHdrR", parent=hdr_l, alignment=TA_RIGHT)
    kpi_lbl = ParagraphStyle("CKpiLbl", parent=cell_c, fontName="Helvetica-Bold", textColor=colors.HexColor("#334155"), fontSize=6.8)
    kpi_val = ParagraphStyle("CKpiVal", parent=cell_c, fontName="Helvetica-Bold", fontSize=9.0, leading=11.0)
    pass_c = ParagraphStyle("CPass", parent=cell_c, fontName="Helvetica-Bold", textColor=colors.HexColor("#15803D"))
    fail_c = ParagraphStyle("CFail", parent=cell_c, fontName="Helvetica-Bold", textColor=colors.HexColor("#B91C1C"))

    def _status_p(status_txt: str) -> Paragraph:
        return _p(status_txt, pass_c if status_txt == "PASS" else fail_c)

    g = model.geometry
    span_m = g.span_mm * 0.001
    len_m = g.total_length_mm * 0.001
    h_l = g.eave_height_left_mm * 0.001
    h_r = g.eave_height_right_mm * 0.001
    topo_label = str(getattr(g, "building_topology", "gable")).replace("_", " ").title()
    soil_ky = getattr(g, "soil_spring_ky_kn_per_m", None)
    status_hex = "#4ADE80" if result.status == "PASS" else "#F87171"

    # Branded Header Banner (180 mm)
    banner = Table(
        [
            [
                Paragraph("PEB 360 &mdash; STRUCTURAL DESIGN CALCULATION REPORT", title_style),
                Paragraph(f"Date: {today_str}<br/>Ref: <b>{escape(ref_code)}</b>", sub_r),
            ],
            [
                Paragraph(
                    f"Project: <b>{escape(_safe_text(model.meta.name))}</b> &nbsp;|&nbsp; "
                    f"Location: {escape(_safe_text(model.meta.location or '-'))} &nbsp;|&nbsp; "
                    f"Grade: {escape(_safe_text(model.meta.steel_grade.name))} (fy={model.meta.steel_grade.fy_mpa:.0f} MPa)",
                    sub_l,
                ),
                Paragraph(
                    f"Status: <font color='{status_hex}'><b>{escape(_safe_text(result.status))}</b></font>",
                    sub_r,
                ),
            ],
        ],
        colWidths=[140 * mm, 40 * mm],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, 0), 8),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
                ("TOPPADDING", (0, 1), (-1, 1), 1),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
            ]
        )
    )
    story = [banner, Spacer(1, 2.5 * mm)]
    story.append(
        _p(
            f"Design Standard Pack: {result.code_pack}  |  Topology: {topo_label}  |  "
            f"Base: {g.base_condition.value.upper()}"
            + (f" + Soil Spring Ky={soil_ky:,.0f} kN/m" if soil_ky else " (Rigid)")
            + ("  |  3-Hinged Ridge" if getattr(g, "release_ridge_hinge", False) else ""),
            small,
        )
    )
    story.append(Spacer(1, 2.5 * mm))

    # Optional 3D Snapshot
    snap_io = _decode_snapshot(snapshot_data_url)
    if snap_io is not None:
        try:
            img = Image(snap_io, width=176 * mm, height=62 * mm, kind="proportional")
            img.hAlign = "CENTER"
            frame_tbl = Table([[img]], colWidths=[180 * mm])
            frame_tbl.setStyle(
                TableStyle(
                    [
                        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0B1120")),
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("TOPPADDING", (0, 0), (-1, -1), 2),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                    ]
                )
            )
            story.append(frame_tbl)
            story.append(Spacer(1, 2.5 * mm))
        except Exception:
            pass

    # Executive Summary KPI Strip (180 mm)
    fb = result.full_bom
    kpi_status = Paragraph(
        f"<font color='{'#15803D' if result.status == 'PASS' else '#B91C1C'}'><b>{escape(_safe_text(result.status))}</b></font>",
        kpi_val,
    )
    summary_data = [
        [
            _p("Overall Status", kpi_lbl),
            _p("Max Strength D/C", kpi_lbl),
            _p("Max Service D/C", kpi_lbl),
            _p("Frame Wt (kg)", kpi_lbl),
            _p("Primary Steel (MT)", kpi_lbl),
            _p("Primary Rate (kg/m²)", kpi_lbl),
        ],
        [
            kpi_status,
            _p(f"{result.max_strength_ratio:.3f}", kpi_val),
            _p(f"{result.max_serviceability_ratio:.3f}", kpi_val),
            _p(f"{result.bom.frame_weight_kg:,.1f}", kpi_val),
            _p(f"{result.bom.total_primary_weight_kg / 1000.0:.2f}", kpi_val),
            _p(f"{result.bom.kg_per_m2_plan:.2f}", kpi_val),
        ],
    ]
    t_sum = Table(summary_data, colWidths=[28 * mm, 30 * mm, 30 * mm, 28 * mm, 32 * mm, 32 * mm])
    t_sum.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F8FAFC")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, 0), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 3.5),
                ("TOPPADDING", (0, 1), (-1, 1), 5),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 5),
            ]
        )
    )
    story.append(t_sum)

    # 1. Geometry & Loading Basis (180 mm)
    story.append(Paragraph("1. Geometry &amp; Loading Basis", h2_style))
    ws = result.wind_summary
    ss = result.seismic_summary
    geo_data = [
        [
            _p("Span (m)", hdr_c),
            _p("Length (m)", hdr_c),
            _p("Eave L / R (m)", hdr_c),
            _p("Slope (deg)", hdr_c),
            _p("Base", hdr_c),
            _p("Bays", hdr_c),
        ],
        [
            _p(f"{span_m:.2f}", cell_c),
            _p(f"{len_m:.2f}", cell_c),
            _p(f"{h_l:.2f} / {h_r:.2f}", cell_c),
            _p(f"{g.roof_slope_deg:.2f}", cell_c),
            _p(g.base_condition.value.upper(), cell_c),
            _p(f"{len(g.bay_spacings_mm)} (typ {g.typical_bay_width_mm / 1000:.2f} m)", cell_c),
        ],
    ]
    t_geo = Table(geo_data, colWidths=[24 * mm, 24 * mm, 32 * mm, 25 * mm, 29 * mm, 46 * mm])
    t_geo.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (0, 1), (-1, 1), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(t_geo)
    story.append(Spacer(1, 2 * mm))
    seis_line = (
        f"Seismic ({model.meta.load_code}): Zone {ss.zone} (Z={ss.zone_factor_z}), T={ss.period_sec} s, "
        f"Sa/g={ss.sa_by_g}, Ah={ss.ah}, W={ss.seismic_weight_kn} kN, Vb={ss.base_shear_kn} kN."
        if ss.enabled
        else f"Seismic ({model.meta.load_code}): Disabled."
    )
    story.append(
        Paragraph(
            f"<b>Wind ({escape(_safe_text(model.meta.load_code))}):</b> "
            f"Vb={ws.vb_mps} m/s, k1={ws.k1}, k2={ws.k2}, k3={ws.k3}, k4={ws.k4}, "
            f"Vz={ws.vz_mps} m/s, pz={ws.pz_kpa} kPa, pd={ws.pd_kpa} kPa, Cpi={escape(str(ws.cpi_values))}.<br/>"
            f"<b>{escape(_safe_text(seis_line.split(':')[0]))}:</b> {escape(_safe_text(seis_line.split(':', 1)[1].strip()))}",
            body,
        )
    )

    # 2. Member Design Summary (180 mm)
    story.append(Paragraph(f"2. Member Design Summary ({escape(_safe_text(model.meta.primary_code))})", h2_style))
    mem_rows = [
        [
            _p("Member", hdr_l),
            _p("Role", hdr_l),
            _p("Governing Combo", hdr_l),
            _p("Governing Check", hdr_l),
            _p("D/C", hdr_r),
            _p("Mass (kg)", hdr_r),
            _p("Stiffener", hdr_c),
            _p("Status", hdr_c),
        ]
    ]
    mem_mass_total = 0.0
    for ms in result.member_summaries:
        mem_mass_total += ms.mass_kg
        mem_rows.append(
            [
                _p(ms.member_id, cell_lb),
                _p(ms.role, cell_l),
                _p(ms.governing_combo, cell_l),
                _p(ms.governing_check, cell_l),
                _p(f"{ms.max_ratio:.3f}", cell_r),
                _p(f"{ms.mass_kg:,.1f}", cell_r),
                _p("Check" if ms.requires_web_stiffener else "No", cell_c),
                _status_p(ms.status),
            ]
        )
    mem_rows.append(
        [
            _p("TOTAL", cell_lb),
            _p(f"{len(result.member_summaries)} frame members", cell_l),
            _p("", cell_l),
            _p("Max D/C:", cell_rb),
            _p(f"{result.max_strength_ratio:.3f}", cell_rb),
            _p(f"{mem_mass_total:,.1f}", cell_rb),
            _p("-", cell_c),
            _status_p("PASS" if result.max_strength_ratio <= 1.0 else "FAIL"),
        ]
    )
    t_mem = Table(mem_rows, colWidths=[16 * mm, 28 * mm, 36 * mm, 36 * mm, 14 * mm, 18 * mm, 16 * mm, 16 * mm], repeatRows=1)
    t_mem.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F8FAFC")]),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(t_mem)

    # 3. Serviceability Checks (180 mm)
    svc = result.serviceability
    story.append(Paragraph(f"3. Serviceability Checks ({escape(_safe_text(model.meta.primary_code))})", h2_style))
    svc_rows = [
        [
            _p("Check", hdr_l),
            _p("Actual (mm)", hdr_r),
            _p("Allowable (mm)", hdr_r),
            _p("D/C", hdr_r),
            _p("Governing Combo", hdr_l),
            _p("Status", hdr_c),
        ],
        [
            _p("Eave Lateral Sway", cell_lb),
            _p(f"{svc.eave_sway_mm:.2f}", cell_r),
            _p(f"{svc.allowable_sway_mm:.2f}", cell_r),
            _p(f"{svc.sway_ratio:.3f}", cell_r),
            _p(svc.sway_governing_combo, cell_l),
            _status_p(svc.sway_status),
        ],
        [
            _p("Roof / Apex Deflection", cell_lb),
            _p(f"{svc.apex_deflection_mm:.2f}", cell_r),
            _p(f"{svc.allowable_roof_deflection_mm:.2f}", cell_r),
            _p(f"{svc.roof_deflection_ratio:.3f}", cell_r),
            _p(svc.roof_governing_combo, cell_l),
            _status_p(svc.roof_status),
        ],
    ]
    t_svc = Table(svc_rows, colWidths=[38 * mm, 24 * mm, 26 * mm, 16 * mm, 58 * mm, 18 * mm])
    t_svc.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(t_svc)

    # Solver notices (including flexible soil spring warnings)
    if result.solver_warnings:
        story.append(Spacer(1, 2 * mm))
        for w in result.solver_warnings:
            story.append(_p(f"Notice: {w}", small))

    # 4. Primary Frame Plate BOM (180 mm)
    story.append(Paragraph("4. Primary Frame Plate BOM", h2_style))
    bom_rows = [
        [
            _p("Mark", hdr_l),
            _p("Type", hdr_l),
            _p("Grade", hdr_l),
            _p("Thk (mm)", hdr_r),
            _p("W1 / W2 (mm)", hdr_r),
            _p("Len (mm)", hdr_r),
            _p("Total Qty", hdr_r),
            _p("Total Wt (kg)", hdr_r),
        ]
    ]
    bom_total_qty = 0
    for it in result.bom.items:
        bom_total_qty += it.total_qty
        bom_rows.append(
            [
                _p(it.mark, cell_lb),
                _p(it.plate_type, cell_l),
                _p(it.grade, cell_l),
                _p(f"{it.thickness_mm:g}", cell_r),
                _p(f"{it.width_start_mm:.0f} / {it.width_end_mm:.0f}", cell_r),
                _p(f"{it.length_mm:,.0f}", cell_r),
                _p(str(it.total_qty), cell_r),
                _p(f"{it.total_weight_kg:,.1f}", cell_r),
            ]
        )
    bom_rows.append(
        [
            _p("TOTAL", cell_lb),
            _p(f"{result.bom.num_frames} frames", cell_l),
            _p("-", cell_l),
            _p("-", cell_r),
            _p("-", cell_r),
            _p("-", cell_r),
            _p(str(bom_total_qty), cell_rb),
            _p(f"{result.bom.total_primary_weight_kg:,.1f}", cell_rb),
        ]
    )
    t_bom = Table(bom_rows, colWidths=[24 * mm, 24 * mm, 16 * mm, 17 * mm, 27 * mm, 22 * mm, 20 * mm, 30 * mm], repeatRows=1)
    t_bom.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F8FAFC")]),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
                ("TOPPADDING", (0, 0), (-1, -1), 2.8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
            ]
        )
    )
    story.append(t_bom)

    # 5. Connections & Base Plates (180 mm) — keep heading with table so it never orphans
    if result.connections is not None:
        conn = result.connections
        conn_block = [
            Paragraph(f"5. Connections &amp; Base Plates ({escape(_safe_text(conn.code_basis))})", h2_style),
            _p(
                f"Status: {conn.status}  |  Bolt Grade: {conn.bolt_grade}  |  Anchor Grade: {conn.anchor_grade}  |  "
                f"Concrete: M{conn.concrete_fck_mpa:.0f}  |  Conn. Steel/Frame: {conn.total_connection_steel_per_frame_kg:,.1f} kg  |  "
                f"Bolts/Frame: {conn.total_bolts_per_frame} (+{conn.total_anchors_per_frame} anchors)",
                body,
            ),
            Spacer(1, 1.5 * mm),
        ]
        c_rows = [
            [
                _p("Joint", hdr_l),
                _p("Plate (W x H x T mm)", hdr_c),
                _p("Bolts / Anchors", hdr_c),
                _p("Weld (F/W)", hdr_c),
                _p("Embed", hdr_c),
                _p("D/C", hdr_r),
                _p("Status", hdr_c),
            ]
        ]
        for j in conn.joints:
            c_rows.append(
                [
                    _p(j.label, cell_lb),
                    _p(f"{j.plate_width_mm:.0f} x {j.plate_height_mm:.0f} x {j.plate_thickness_mm:.0f}", cell_c),
                    _p(f"{j.bolt_count} x M{j.bolt_diameter_mm} Gr.{j.bolt_grade}", cell_c),
                    _p(f"{j.flange_weld_mm:.0f} / {j.web_weld_mm:.0f} mm", cell_c),
                    _p(f"{j.embedment_mm:.0f} mm" if j.embedment_mm > 0 else "-", cell_c),
                    _p(f"{j.max_ratio:.3f}", cell_r),
                    _status_p(j.status),
                ]
            )
        t_conn = Table(c_rows, colWidths=[50 * mm, 30 * mm, 32 * mm, 21 * mm, 17 * mm, 14 * mm, 16 * mm], repeatRows=1)
        t_conn.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
                    ("TOPPADDING", (0, 0), (-1, -1), 2.8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
                ]
            )
        )
        conn_block.append(t_conn)
        story.append(KeepTogether(conn_block))

    # 6. Lateral Bracing & End-Wall System
    if result.lateral is not None:
        lat = result.lateral
        story.append(Paragraph("6. Lateral Bracing &amp; End-Wall System", h2_style))
        story.append(
            _p(
                f"Status: {lat.status}  |  Long. Wind Force: {lat.longitudinal_wind_force_kn:.1f} kN  |  "
                f"Roof Brace: Ø{lat.roof_brace_rod_dia_mm} mm  |  Wall Brace: Ø{lat.wall_brace_rod_dia_mm} mm  |  "
                f"Eave Strut: {lat.eave_strut_profile}  |  Wind Col: {lat.wind_column_count_per_end}x {lat.wind_column_profile} / end  |  "
                f"Steel: {lat.total_lateral_steel_kg:,.1f} kg",
                body,
            )
        )

    # 7. Preliminary Foundation Sizing
    if result.foundation is not None:
        fd = result.foundation
        story.append(Paragraph("7. Preliminary Foundation Sizing (RCC Pad + Pedestal)", h2_style))
        story.append(
            _p(
                f"Status: {fd.status}  |  Pad: {fd.footing_length_mm / 1000:.2f} x {fd.footing_width_mm / 1000:.2f} x {fd.footing_thickness_mm / 1000:.2f} m "
                f"(Df={fd.foundation_depth_mm / 1000:.2f} m)  |  Pedestal: {fd.pedestal_width_mm:.0f} x {fd.pedestal_length_mm:.0f} x {fd.pedestal_height_mm:.0f} mm  |  "
                f"Bearing: {fd.bearing_pressure_kpa:.1f} / {fd.allowable_sbc_kpa:.1f} kPa  |  Uplift FOS: {fd.uplift_fos:.2f}  |  "
                f"Concrete: {fd.total_concrete_m3:.2f} m³  |  Rebar: {fd.total_rebar_kg:,.1f} kg ({fd.main_rebar_spec})",
                body,
            )
        )

    # 8. Full-Building Material & Cost Reconciliation
    if fb is not None:
        acc_kg = max(
            0.0,
            fb.total_steel_kg - (fb.total_primary_steel_kg + fb.total_connection_steel_kg + fb.total_secondary_steel_kg + fb.total_lateral_steel_kg),
        )
        story.append(Paragraph(f"8. Full-Building Material &amp; Cost Summary ({escape(_safe_text(fb.currency))})", h2_style))
        story.append(
            _p(
                f"Total Steel: {fb.total_steel_kg / 1000:.2f} MT ({fb.overall_steel_rate_kg_m2:.1f} kg/m² plan) — "
                f"Primary {fb.total_primary_steel_kg:,.1f} + Connections {fb.total_connection_steel_kg:,.1f} + "
                f"Secondary {fb.total_secondary_steel_kg:,.1f} + Lateral {fb.total_lateral_steel_kg:,.1f} + "
                f"Accessories {acc_kg:,.1f} = {fb.total_steel_kg:,.1f} kg.  "
                f"Roof Sheeting: {fb.roof_sheeting_area_m2:,.1f} m²  |  Wall Sheeting: {fb.wall_sheeting_area_m2:,.1f} m²  |  "
                f"Concrete: {fb.total_concrete_m3:.2f} m³  |  Est. Total Cost: {fb.est_total_cost:,.0f} {fb.currency}",
                body,
            )
        )

    story.append(Spacer(1, 5 * mm))
    story.append(
        _p(
            "Disclaimer: Automated preliminary calculation report generated by PEB 360. "
            "Cross-check tapered-member buckling, connection designs, foundation reactions, and code editions "
            "in commercial FEA (e.g., STAAD.Pro / SAP2000) and obtain review and stamp from a licensed structural engineer before fabrication or construction.",
            small,
        )
    )

    def _canvas_factory(*args, **kwargs):
        return _NumberedCanvas(*args, ref_code=ref_code, project_name=model.meta.name, **kwargs)

    doc.build(story, canvasmaker=_canvas_factory)
    return buf.getvalue()
