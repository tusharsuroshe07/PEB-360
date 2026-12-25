"""Tests for vertical soil-spring FEA wiring and polished engineering Calc Report PDF."""

from __future__ import annotations

import base64
import re
import zlib

from peb_core.engine import analyze_model
from peb_core.geometry.frame_builder import build_frame
from peb_core.model.presets import get_presets
from peb_core.outputs.pdf_report import export_pdf_report
from peb_core.solver.frame2d import solve_frame_2d


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    chunks: list[str] = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", pdf_bytes, re.DOTALL):
        raw = m.group(1).strip()
        try:
            chunks.append(zlib.decompress(raw).decode("latin-1", errors="ignore"))
            continue
        except zlib.error:
            pass
        try:
            dec = base64.a85decode(raw, adobe=True)
            chunks.append(zlib.decompress(dec).decode("latin-1", errors="ignore"))
        except Exception:
            continue
    return "\n".join(chunks)


def test_soil_spring_vertical_settlement_and_equilibrium():
    model = get_presets()["warehouse_18x36"]
    frame = build_frame(model)

    # Apply 100 kN downward load at ridge (N_RIDGE -> -100,000 N)
    loads = {"N_RIDGE": (0.0, -100_000.0, 0.0)}
    sol_rigid = solve_frame_2d(frame, e_mpa=200_000.0, nodal_loads=loads, enable_p_delta=False)
    sol_soft = solve_frame_2d(
        frame, e_mpa=200_000.0, nodal_loads=loads, enable_p_delta=False, soil_spring_ky_n_per_mm=10_000.0
    )
    sol_stiff = solve_frame_2d(
        frame, e_mpa=200_000.0, nodal_loads=loads, enable_p_delta=False, soil_spring_ky_n_per_mm=5_000_000.0
    )

    # Exact global vertical equilibrium for soft soil spring: sum(R_y) == +100,000 N
    total_ry_soft = sum(r[1] for r in sol_soft.reactions.values())
    assert abs(total_ry_soft - 100_000.0) < 1e-2

    # Soft soil settles downward ~ 50,000 / 10,000 = 5.0 mm per column base
    uy_bl_soft = sol_soft.nodal_displacements["N_BL"][1]
    uy_bl_stiff = sol_stiff.nodal_displacements["N_BL"][1]
    assert abs(uy_bl_soft + 5.0) < 0.05
    assert abs(uy_bl_soft) > abs(uy_bl_stiff) * 100
    assert abs(sol_rigid.nodal_displacements["N_BL"][1]) < 1e-9


def test_soil_spring_wired_into_analyze_model_warning():
    m = get_presets()["warehouse_24x45"]
    m.geometry.soil_spring_ky_kn_per_m = 2_000.0  # very soft soil to trigger >25 mm SLS settlement warning
    res = analyze_model(m, compute_buckling=False, fast_mode=True)
    sls = next(lc for lc in res.load_cases if lc.category == "sls_combo")
    assert abs(sls.nodal_displacements["N_BL"][1]) > 1.0
    assert any("Flexible base settlement" in w for w in res.solver_warnings)


def test_calc_report_pdf_clean_escaping_and_reconciliation():
    m = get_presets()["warehouse_24x45"]
    m.meta.name = "Alpha & Beta PEB 24x45"
    m.geometry.soil_spring_ky_kn_per_m = 25_000.0
    res = analyze_model(m, compute_buckling=True, fast_mode=False)
    pdf = export_pdf_report(m, res)
    assert pdf.startswith(b"%PDF-")
    txt = _extract_pdf_text(pdf)
    assert "Alpha & Beta PEB 24x45" in txt
    assert "&amp;" not in txt
    assert "\u2192" not in txt
    assert "Soil Spring Ky=25,000 kN/m" in txt
    assert "Page 1 of " in txt
    assert f"{res.full_bom.est_total_cost:,.0f}" in txt


def test_custom_company_branding_in_quote_and_calc_pdfs():
    import io
    from PIL import Image
    from peb_core.outputs.quote_pdf import export_quote_pdf

    buf = io.BytesIO()
    Image.new("RGBA", (220, 70), (15, 118, 110, 255)).save(buf, format="PNG")
    logo_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    branding = {
        "company_name": "Apex PEB & Steel",
        "company_address": "MIDC Bhosari, Pune",
        "company_contact": "+91 99999 88888 | info@apexpeb.in",
        "company_footer": "GSTIN: 27AAACA1234A1Z1 | ISO 9001:2015",
        "company_logo_data_url": logo_url,
    }

    m = get_presets()["warehouse_18x36"]
    res = analyze_model(m, compute_buckling=False, fast_mode=False)

    quote_pdf = export_quote_pdf(m, res, branding=branding)
    calc_pdf = export_pdf_report(m, res, branding=branding)

    assert quote_pdf.startswith(b"%PDF-") and len(quote_pdf) > 3000
    assert calc_pdf.startswith(b"%PDF-") and len(calc_pdf) > 3000

    q_txt = _extract_pdf_text(quote_pdf)
    c_txt = _extract_pdf_text(calc_pdf)

    for txt in (q_txt, c_txt):
        assert "APEX PEB & STEEL" in txt
        assert "MIDC Bhosari, Pune" in txt
        assert "GSTIN: 27AAACA1234A1Z1" in txt
        assert "&amp;" not in txt
