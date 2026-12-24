"""Client-ready commercial Quotation / Proposal PDF generator (ReportLab)."""

from __future__ import annotations

import base64
import io
import zlib
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..model.schema import AnalysisResult, ProjectModel
from .plate_nesting import PlateNestingResult, compute_plate_nesting

# Glyphs missing in ReportLab's built-in Helvetica (WinAnsi / cp1252) would render as black squares.
_UNICODE_REPLACEMENTS = {
    "\u2192": "to",     # →
    "\u2190": "<-",     # ←
    "\u2194": "<->",    # ↔
    "\u20b9": "INR ",   # ₹
    "\u2248": "~",      # ≈
    "\u2264": "<=",     # ≤
    "\u2265": ">=",     # ≥
    "\u2212": "-",      # −
    "\u2022": "-",      # bullet fallback only when explicitly needed
    "\u25a0": "",       # ■
}


def _safe_text(value: object) -> str:
    """Convert any value to WinAnsi-safe text for ReportLab Helvetica."""
    s = str(value if value is not None else "")
    for src, dst in _UNICODE_REPLACEMENTS.items():
        if src == "\u2022":
            continue
        s = s.replace(src, dst)
    # Encode/decode through cp1252 (WinAnsi) replacing unsupported codepoints cleanly.
    return s.encode("cp1252", errors="replace").decode("cp1252")


def _p(text: object, style: ParagraphStyle) -> Paragraph:
    """Build an XML-escaped, WinAnsi-safe ReportLab Paragraph."""
    return Paragraph(escape(_safe_text(text)), style)


def _decode_snapshot(snapshot_data_url: str | None) -> io.BytesIO | None:
    if not snapshot_data_url:
        return None
    raw = snapshot_data_url.strip()
    if "," in raw:
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw)
        if len(data) < 128:
            return None
        # Validate and normalize PNG/JPEG via Pillow when available so ReportLab never fails on alpha modes.
        try:
            from PIL import Image as PILImage

            pil_img = PILImage.open(io.BytesIO(data))
            if pil_img.mode in ("RGBA", "LA", "P"):
                bg = PILImage.new("RGB", pil_img.size, (11, 17, 32))
                rgba = pil_img.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[-1])
                pil_img = bg
            elif pil_img.mode != "RGB":
                pil_img = pil_img.convert("RGB")
            out = io.BytesIO()
            pil_img.save(out, format="PNG")
            out.seek(0)
            return out
        except Exception:
            return io.BytesIO(data)
    except Exception:
        return None


def _extract_accessory_items(accessories: object) -> list[dict[str, object]]:
    """Extract accessory line items safely whether accessories is a dict or model."""
    if not accessories:
        return []
    raw_items = accessories.get("items", []) if isinstance(accessories, dict) else getattr(accessories, "items", [])
    if callable(raw_items) or not raw_items:
        return []
    out: list[dict[str, object]] = []
    for ai in raw_items:
        if isinstance(ai, dict):
            out.append(
                {
                    "name": ai.get("name", "Accessory"),
                    "spec": ai.get("spec", ""),
                    "steel_kg": float(ai.get("steel_kg", 0.0) or 0.0),
                    "area_m2": float(ai.get("area_m2", 0.0) or 0.0),
                }
            )
        else:
            out.append(
                {
                    "name": getattr(ai, "name", "Accessory"),
                    "spec": getattr(ai, "spec", ""),
                    "steel_kg": float(getattr(ai, "steel_kg", 0.0) or 0.0),
                    "area_m2": float(getattr(ai, "area_m2", 0.0) or 0.0),
                }
            )
    return out


def _fmt_qty(qty: float, unit: str) -> str:
    return f"{qty:,.2f}" if unit.strip() in ("m³", "m3") else f"{qty:,.1f}"


def _draw_footer(canvas, doc, ref_code: str, project_name: str, total_pages: int = 2) -> None:
    canvas.saveState()
    page_w, _ = A4
    canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
    canvas.setLineWidth(0.5)
    canvas.line(15 * mm, 11 * mm, page_w - 15 * mm, 11 * mm)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.HexColor("#64748B"))
    left = _safe_text(f"PEB 360 Commercial Proposal  |  {project_name}  |  Ref: {ref_code}")
    canvas.drawString(15 * mm, 7.5 * mm, left[:95])
    canvas.drawRightString(page_w - 15 * mm, 7.5 * mm, f"Page {doc.page} of {total_pages}")
    canvas.restoreState()


def export_quote_pdf(
    model: ProjectModel,
    result: AnalysisResult,
    nesting: PlateNestingResult | None = None,
    snapshot_data_url: str | None = None,
) -> bytes:
    """Build an executive 2-page commercial proposal PDF with optional 3D snapshot."""
    if nesting is None:
        nesting = compute_plate_nesting(result.bom, density_kg_m3=model.meta.steel_grade.density_kg_m3)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=12 * mm,
        bottomMargin=15 * mm,
        title=_safe_text(f"{model.meta.name} - Commercial Proposal"),
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "QuoteTitle",
        parent=styles["Title"],
        textColor=colors.white,
        fontSize=13.5,
        alignment=TA_LEFT,
        leading=16.5,
        spaceAfter=0,
        spaceBefore=0,
    )
    sub_left = ParagraphStyle(
        "QuoteSubLeft",
        parent=styles["BodyText"],
        textColor=colors.HexColor("#CBD5E1"),
        fontSize=7.8,
        leading=10.5,
        alignment=TA_LEFT,
    )
    sub_right = ParagraphStyle(
        "QuoteSubRight",
        parent=styles["BodyText"],
        textColor=colors.HexColor("#CBD5E1"),
        fontSize=7.8,
        leading=10.5,
        alignment=TA_RIGHT,
    )
    h2_style = ParagraphStyle(
        "QuoteH2",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#0F172A"),
        fontSize=10.2,
        leading=13,
        spaceBefore=7,
        spaceAfter=3,
    )
    body = ParagraphStyle("QuoteBody", parent=styles["BodyText"], fontSize=8, leading=11)
    small = ParagraphStyle(
        "QuoteSmall",
        parent=styles["BodyText"],
        fontSize=7.2,
        textColor=colors.HexColor("#475569"),
        leading=9.6,
    )
    kpi_lbl = ParagraphStyle(
        "KpiLbl",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=7.0,
        leading=8.8,
        textColor=colors.HexColor("#334155"),
        alignment=TA_CENTER,
    )
    kpi_val = ParagraphStyle(
        "KpiVal",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=11.5,
        textColor=colors.HexColor("#0F172A"),
        alignment=TA_CENTER,
    )
    kpi_sub = ParagraphStyle(
        "KpiSub",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=6.7,
        leading=8.2,
        textColor=colors.HexColor("#475569"),
        alignment=TA_CENTER,
    )
    cell_l = ParagraphStyle("CellL", parent=styles["BodyText"], fontSize=7.1, leading=9.0, alignment=TA_LEFT, textColor=colors.HexColor("#0F172A"))
    cell_l_bold = ParagraphStyle("CellLB", parent=cell_l, fontName="Helvetica-Bold")
    cell_cat = ParagraphStyle("CellCat", parent=cell_l, fontName="Helvetica-Bold", fontSize=6.6, textColor=colors.HexColor("#0369A1"))
    cell_muted = ParagraphStyle("CellMuted", parent=cell_l, fontSize=6.8, textColor=colors.HexColor("#334155"))
    cell_r = ParagraphStyle("CellR", parent=cell_l, alignment=TA_RIGHT)
    cell_r_bold = ParagraphStyle("CellRB", parent=cell_r, fontName="Helvetica-Bold")
    hdr_l = ParagraphStyle("HdrL", parent=cell_l, fontName="Helvetica-Bold", textColor=colors.white, fontSize=7.1)
    hdr_r = ParagraphStyle("HdrR", parent=hdr_l, alignment=TA_RIGHT)
    hdr_c = ParagraphStyle("HdrC", parent=hdr_l, alignment=TA_CENTER)

    g = model.geometry
    span_m = g.span_mm * 0.001
    len_m = g.total_length_mm * 0.001
    h_left_m = g.eave_height_left_mm * 0.001
    h_right_m = g.eave_height_right_mm * 0.001
    height_label = f"{h_left_m:.1f}" if abs(h_left_m - h_right_m) < 0.05 else f"{h_left_m:.1f}-{h_right_m:.1f}"
    area_m2 = span_m * len_m

    fb = result.full_bom
    currency = _safe_text(fb.currency if fb else (model.costing_config.currency if model.costing_config else "INR")).strip()
    primary_kg = result.bom.total_primary_weight_kg
    has_full_bom = fb is not None and bool(fb.items)
    total_steel_kg = fb.total_steel_kg if has_full_bom else primary_kg
    total_steel_mt = total_steel_kg / 1000.0
    rate_kg_m2 = fb.overall_steel_rate_kg_m2 if has_full_bom else result.bom.kg_per_m2_plan
    est_cost = sum(it.est_cost for it in fb.items) if has_full_bom else 0.0
    cost_per_m2 = est_cost / max(area_m2, 1.0)
    today_str = datetime.now(timezone.utc).strftime("%d %b %Y")
    ref_code = f"PEB360-{zlib.crc32(model.meta.name.encode('utf-8')) % 9000 + 1000}"
    status_hex = "#4ADE80" if result.status == "PASS" else "#F87171"

    # Header Banner (180 mm total)
    banner = Table(
        [
            [
                Paragraph("PEB 360 &mdash; COMMERCIAL PROPOSAL &amp; QUOTATION", title_style),
                Paragraph(f"Date: {today_str}<br/>Ref: <b>{escape(ref_code)}</b>", sub_right),
            ],
            [
                Paragraph(
                    f"Project: <b>{escape(_safe_text(model.meta.name))}</b> &nbsp;|&nbsp; "
                    f"Client: {escape(_safe_text(model.meta.client or 'Valued Client'))} &nbsp;|&nbsp; "
                    f"Location: {escape(_safe_text(model.meta.location or '-'))}",
                    sub_left,
                ),
                Paragraph(
                    f"Design: <font color='{status_hex}'><b>{escape(_safe_text(result.status))}</b></font> "
                    f"(D/C {result.max_strength_ratio:.3f})",
                    sub_right,
                ),
            ],
        ],
        colWidths=[132 * mm, 48 * mm],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, 0), 8),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 3),
                ("TOPPADDING", (0, 1), (-1, 1), 1),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
            ]
        )
    )

    story = [banner, Spacer(1, 3.5 * mm)]

    # Optional 3D Snapshot
    snap_io = _decode_snapshot(snapshot_data_url)
    if snap_io is not None:
        try:
            img = Image(snap_io, width=176 * mm, height=76 * mm, kind="proportional")
            img.hAlign = "CENTER"
            cap_style = ParagraphStyle("SnapCap", parent=small, alignment=TA_CENTER, fontSize=6.6, textColor=colors.HexColor("#CBD5E1"))
            frame_tbl = Table([[img], [Paragraph("Live 3D PEB Model Snapshot", cap_style)]], colWidths=[180 * mm])
            frame_tbl.setStyle(
                TableStyle(
                    [
                        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0B1120")),
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("TOPPADDING", (0, 0), (-1, 0), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, 0), 1),
                        ("TOPPADDING", (0, 1), (-1, 1), 1),
                        ("BOTTOMPADDING", (0, 1), (-1, 1), 3),
                    ]
                )
            )
            story.append(frame_tbl)
            story.append(Spacer(1, 3.5 * mm))
        except Exception:
            pass

    # Executive KPI Strip (180 mm total)
    steel_lbl = "Total Steel (Full Bldg)" if has_full_bom else "Primary Steel Only"
    steel_sub = (
        f"({total_steel_kg:,.0f} kg incl. sec/bracing)"
        if has_full_bom
        else f"({primary_kg:,.0f} kg; run full analysis)"
    )
    val_cell = (
        Paragraph(f"<b>{est_cost:,.0f}</b><br/><font size='6.8' color='#475569'>({cost_per_m2:,.0f} {escape(currency)}/m&sup2;)</font>", kpi_val)
        if has_full_bom
        else Paragraph("N/A<br/><font size='6.8' color='#475569'>(full analysis required)</font>", kpi_val)
    )
    kpi = Table(
        [
            [
                _p("Plan Area", kpi_lbl),
                _p("Dimensions (W x L x H)", kpi_lbl),
                _p(steel_lbl, kpi_lbl),
                _p("Steel Rate", kpi_lbl),
                _p(f"Est. Value ({currency})", kpi_lbl),
            ],
            [
                Paragraph(f"<b>{area_m2:,.0f} m&sup2;</b>", kpi_val),
                Paragraph(f"<b>{span_m:.1f} &times; {len_m:.1f} &times; {height_label} m</b>", kpi_val),
                Paragraph(f"<b>{total_steel_mt:.2f} MT</b><br/><font size='6.5' color='#475569'>{escape(steel_sub)}</font>", kpi_val),
                Paragraph(f"<b>{rate_kg_m2:.1f} kg/m&sup2;</b>", kpi_val),
                val_cell,
            ],
        ],
        colWidths=[26 * mm, 44 * mm, 38 * mm, 26 * mm, 46 * mm],
    )
    kpi.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F8FAFC")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, 0), 4),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 4),
                ("TOPPADDING", (0, 1), (-1, 1), 6),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 6),
            ]
        )
    )
    story.append(kpi)
    story.append(Spacer(1, 2.5 * mm))

    # 1. Building Specification & Design Basis
    story.append(Paragraph("1. Building Specification &amp; Design Basis", h2_style))
    ws = result.wind_summary
    ss = result.seismic_summary
    topo = getattr(g, "building_topology", "gable")
    topo_label = str(topo).replace("_", " ").title()
    spec_pairs = [
        ("Design Codes", result.code_pack, "Steel Grade", f"{model.meta.steel_grade.name} (fy={model.meta.steel_grade.fy_mpa:.0f} MPa)"),
        ("Building Type", f"{topo_label} | {g.base_condition.value.upper()} Base", "Portal Frames", f"{len(result.frame_z_positions_mm)} nos. ({len(g.bay_spacings_mm)} bays)"),
        ("Roof Slope", f"{g.roof_slope_deg:.2f} deg (ridge {g.ridge_offset_ratio * 100:.0f}%)", "Wind (Vb / pd)", f"{ws.vb_mps} m/s | {ws.pd_kpa} kPa"),
        ("Dead / Live Roof", f"{model.loads.dead_roof_kn_m2} / {model.loads.live_roof_kn_m2} kN/m²", "Seismic Zone / Ah", f"Zone {ss.zone} | Ah={ss.ah}" if ss.enabled else "Disabled"),
        ("Eave Sway", f"{result.serviceability.eave_sway_mm:.1f} / {result.serviceability.allowable_sway_mm:.1f} mm", "Roof Deflection", f"{result.serviceability.apex_deflection_mm:.1f} / {result.serviceability.allowable_roof_deflection_mm:.1f} mm"),
        ("Eave Ht (L / R)", f"{h_left_m:.2f} m / {h_right_m:.2f} m", "Foundation Concrete", f"{fb.total_concrete_m3:.2f} m³ | {fb.total_rebar_kg:,.0f} kg rebar" if has_full_bom else "See full analysis"),
    ]
    spec_rows = [[_p("Parameter", hdr_l), _p("Specification", hdr_l), _p("Parameter", hdr_l), _p("Specification", hdr_l)]]
    for k1, v1, k2, v2 in spec_pairs:
        spec_rows.append([_p(k1, cell_l_bold), _p(v1, cell_l), _p(k2, cell_l_bold), _p(v2, cell_l)])

    t_spec = Table(spec_rows, colWidths=[31 * mm, 59 * mm, 33 * mm, 57 * mm])
    t_spec.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#F1F5F9")),
                ("BACKGROUND", (2, 1), (2, -1), colors.HexColor("#F1F5F9")),
                ("ROWBACKGROUNDS", (1, 1), (1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("ROWBACKGROUNDS", (3, 1), (3, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.8),
            ]
        )
    )
    story.append(t_spec)

    # 2. Included Warehouse Accessories (dict-safe!)
    acc_items = _extract_accessory_items(result.accessories)
    if acc_items:
        story.append(Paragraph("2. Included Warehouse Accessories", h2_style))
        acc_rows = [[_p("Accessory Item", hdr_l), _p("Specification", hdr_l), _p("Est. Steel (kg)", hdr_r), _p("Opening Area (m²)", hdr_r)]]
        acc_total_kg = 0.0
        acc_total_area = 0.0
        for ai in acc_items:
            skg = float(ai["steel_kg"])
            am2 = float(ai["area_m2"])
            acc_total_kg += skg
            acc_total_area += am2
            acc_rows.append([_p(ai["name"], cell_l_bold), _p(ai["spec"], cell_muted), _p(f"{skg:,.1f}", cell_r), _p(f"{am2:,.1f}", cell_r)])
        acc_rows.append([_p("TOTAL ACCESSORIES", cell_l_bold), _p(f"{len(acc_items)} active package(s)", cell_muted), _p(f"{acc_total_kg:,.1f}", cell_r_bold), _p(f"{acc_total_area:,.1f}", cell_r_bold)])
        t_acc = Table(acc_rows, colWidths=[56 * mm, 74 * mm, 25 * mm, 25 * mm])
        t_acc.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.8),
                ]
            )
        )
        story.append(t_acc)

    # Page 2: Commercial Cost Schedule & Plate Nesting Purchase Order
    story.append(PageBreak())
    story.append(Paragraph("3. Itemized Commercial Cost Schedule", h2_style))
    if has_full_bom and fb is not None:
        cost_rows = [
            [
                _p("Category", hdr_l),
                _p("Item", hdr_l),
                _p("Specification", hdr_l),
                _p("Qty", hdr_r),
                _p("Unit", hdr_c),
                _p(f"Rate ({currency})", hdr_r),
                _p(f"Amount ({currency})", hdr_r),
            ]
        ]
        for it in fb.items:
            cost_rows.append(
                [
                    _p(it.category.upper(), cell_cat),
                    _p(it.item, cell_l),
                    _p(it.spec, cell_muted),
                    _p(_fmt_qty(it.qty, it.unit), cell_r),
                    _p(it.unit, ParagraphStyle("UnitC", parent=cell_l, alignment=TA_CENTER, fontSize=6.8)),
                    _p(f"{it.unit_rate:,.1f}", cell_r),
                    _p(f"{it.est_cost:,.0f}", cell_r),
                ]
            )
        cost_rows.append(
            [
                _p(f"GRAND TOTAL ({currency})", cell_r_bold),
                "",
                "",
                "",
                "",
                "",
                _p(f"{est_cost:,.0f}", cell_r_bold),
            ]
        )
        t_cost = Table(cost_rows, colWidths=[21 * mm, 44 * mm, 47 * mm, 18 * mm, 10 * mm, 18 * mm, 22 * mm], repeatRows=1)
        t_cost.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("SPAN", (0, -1), (5, -1)),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(t_cost)
        acc_kg_fb = max(
            0.0,
            fb.total_steel_kg - (fb.total_primary_steel_kg + fb.total_connection_steel_kg + fb.total_secondary_steel_kg + fb.total_lateral_steel_kg),
        )
        story.append(Spacer(1, 2 * mm))
        story.append(
            _p(
                f"Steel Weight Reconciliation (Full Building): Primary Plates {fb.total_primary_steel_kg:,.1f} kg + "
                f"Connections {fb.total_connection_steel_kg:,.1f} kg + Secondary (Purlins/Girts) {fb.total_secondary_steel_kg:,.1f} kg + "
                f"Lateral {fb.total_lateral_steel_kg:,.1f} kg + Accessories {acc_kg_fb:,.1f} kg = "
                f"{fb.total_steel_kg:,.1f} kg ({fb.total_steel_kg / 1000.0:.2f} MT, {fb.overall_steel_rate_kg_m2:.1f} kg/m²). "
                f"Each row Amount equals Qty x Rate (rounded to nearest {currency}).",
                small,
            )
        )
    else:
        story.append(_p("Cost schedule unavailable (run full analysis to populate connections, secondary steel, accessories & civil takeoff).", body))

    story.append(Spacer(1, 3.5 * mm))
    story.append(
        _p(
            f"4. Primary Built-Up Plate Nesting & Purchase Order ({nesting.stock_width_mm:.0f} x {nesting.stock_length_mm:.0f} mm Stock)",
            h2_style,
        )
    )
    story.append(
        _p(
            "Scope note: Primary built-up frame plates ONLY (excl. purlins, girts, bracing, connections & accessories). "
            "Gross Order Weight includes plasma/flame cutting scrap & 6 mm kerf.",
            small,
        )
    )
    story.append(Spacer(1, 1.5 * mm))

    total_pieces = sum(s.pieces_count for s in nesting.by_thickness)
    total_paired = sum(s.paired_web_groups for s in nesting.by_thickness)
    nest_rows = [
        [
            _p("Thickness", hdr_l),
            _p("Grade", hdr_l),
            _p("Pieces", hdr_r),
            _p("Paired", hdr_r),
            _p("Sheets", hdr_r),
            _p("Net Wt (kg)", hdr_r),
            _p("Order Wt (kg)", hdr_r),
            _p("Scrap %", hdr_r),
            _p("Util. %", hdr_r),
        ]
    ]
    for s in nesting.by_thickness:
        nest_rows.append(
            [
                _p(f"{s.thickness_mm:g} mm", cell_l_bold),
                _p(s.grade, cell_l),
                _p(str(s.pieces_count), cell_r),
                _p(str(s.paired_web_groups), cell_r),
                _p(str(s.sheets_required), cell_r),
                _p(f"{s.net_weight_kg:,.1f}", cell_r),
                _p(f"{s.gross_stock_weight_kg:,.1f}", cell_r),
                _p(f"{s.scrap_pct:.1f}%", cell_r),
                _p(f"{s.utilization_pct:.1f}%", cell_r),
            ]
        )
    nest_rows.append(
        [
            _p("TOTAL", cell_l_bold),
            _p("-", cell_l_bold),
            _p(str(total_pieces), cell_r_bold),
            _p(str(total_paired), cell_r_bold),
            _p(str(nesting.total_sheets), cell_r_bold),
            _p(f"{nesting.total_net_kg:,.1f}", cell_r_bold),
            _p(f"{nesting.total_gross_kg:,.1f}", cell_r_bold),
            _p(f"{nesting.overall_scrap_pct:.1f}%", cell_r_bold),
            _p(f"{nesting.overall_utilization_pct:.1f}%", cell_r_bold),
        ]
    )
    t_nest = Table(nest_rows, colWidths=[20 * mm, 18 * mm, 15 * mm, 15 * mm, 15 * mm, 26 * mm, 29 * mm, 21 * mm, 21 * mm])
    t_nest.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F8FAFC")]),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(t_nest)
    story.append(Spacer(1, 2 * mm))
    story.append(
        _p(
            f"Purchase Reconciliation: Gross Order Wt ({nesting.total_gross_kg:,.1f} kg) = Net Primary Plates "
            f"({nesting.total_net_kg:,.1f} kg) + Nesting Scrap ({nesting.total_scrap_kg:,.1f} kg, {nesting.overall_scrap_pct:.1f}%). "
            + (
                f"Tapered-web head-to-tail nesting saved approx. {nesting.pairing_savings_kg:,.1f} kg vs. naive rectangular cutting "
                f"({nesting.naive_scrap_pct_est:.1f}% down to {nesting.overall_scrap_pct:.1f}% scrap)."
                if nesting.pairing_savings_kg > 0
                else ""
            ),
            small,
        )
    )

    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph("5. Commercial Terms, Exclusions &amp; Engineering Disclaimer", h2_style))
    terms = [
        "• Quantities &amp; pricing are preliminary budget estimates excluding taxes, freight, crane erection, flooring, electrical, plumbing, and statutory approvals unless itemized above.",
        "• Final foundation sizes assume the input soil bearing capacity (SBC); geotechnical investigation is required prior to construction.",
        "• Steel market rates, freight, and plate availability are valid for 15 days from proposal date.",
        "• Primary plate costing in Section 3 reflects net built-up plate weight; commercial purchase orders should budget Section 4 Gross Order Weight including cutting scrap.",
        "• IMPORTANT: Preliminary design output generated by PEB 360. Cross-check against commercial FEA (e.g., exported STAAD.Pro .std file) and obtain a licensed structural engineer's review and stamp before fabrication or construction.",
    ]
    for line in terms:
        story.append(Paragraph(_safe_text(line), small))
        story.append(Spacer(1, 1.3 * mm))

    def _on_page(canvas, d):
        _draw_footer(canvas, d, ref_code=ref_code, project_name=model.meta.name, total_pages=2)

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return buf.getvalue()
