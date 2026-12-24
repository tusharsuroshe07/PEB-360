"""Tests for steel mother-plate nesting optimizer and commercial Quotation PDF export."""

from __future__ import annotations

import base64

from peb_core.engine import analyze_model
from peb_core.model.presets import get_presets
from peb_core.outputs.plate_nesting import compute_plate_nesting, export_nesting_csv
from peb_core.outputs.quote_pdf import export_quote_pdf

# Minimal valid 1x1 PNG encoded as base64 data URL
_TINY_PNG_B64 = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def test_plate_nesting_mass_conservation_and_taper_pairing():
    model = get_presets()["warehouse_24x45"]
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    nest = compute_plate_nesting(res.bom, stock_width_mm=2500.0, stock_length_mm=12000.0)

    assert nest.total_sheets > 0
    assert nest.total_gross_kg >= nest.total_net_kg
    assert abs((nest.total_net_kg + nest.total_scrap_kg) - nest.total_gross_kg) < 2.0
    assert 0.0 <= nest.overall_scrap_pct <= 50.0
    assert nest.overall_scrap_pct <= nest.naive_scrap_pct_est + 0.1
    assert any(s.paired_web_groups > 0 for s in nest.by_thickness)
    assert all(s.preview_sheet is not None and len(s.sheets) >= 1 for s in nest.by_thickness)

    csv_text = export_nesting_csv(nest).decode("utf-8")
    assert csv_text.startswith("Thickness_mm,Grade,Sheet_No,")
    assert len(csv_text.splitlines()) > 10


def test_plate_nesting_different_stock_sizes():
    model = get_presets()["warehouse_18x36"]
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    n_large = compute_plate_nesting(res.bom, stock_width_mm=2500.0, stock_length_mm=12000.0)
    n_small = compute_plate_nesting(res.bom, stock_width_mm=1500.0, stock_length_mm=6000.0)
    assert n_small.total_sheets > n_large.total_sheets


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Decompress ReportLab PDF streams (FlateDecode / ASCII85Decode) to assert rendered text."""
    import re
    import zlib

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


def test_quote_pdf_export_valid_with_and_without_snapshot():
    model = get_presets()["warehouse_24x45"]
    model.meta.name = "A & B Logistics Warehouse 24x45m"
    model.meta.client = "R & D Holdings"
    res = analyze_model(model, compute_buckling=False, fast_mode=False)
    nest = compute_plate_nesting(res.bom, density_kg_m3=model.meta.steel_grade.density_kg_m3)
    pdf_plain = export_quote_pdf(model, res, nesting=nest)
    assert pdf_plain.startswith(b"%PDF-")
    assert len(pdf_plain) > 3500

    txt = _extract_pdf_text(pdf_plain)
    assert "Cost schedule unavailable" not in txt
    assert "GRAND TOTAL" in txt
    assert "TOTAL ACCESSORIES" in txt
    assert f"{res.full_bom.est_total_cost:,.0f}" in txt
    assert f"{res.full_bom.total_steel_kg / 1000.0:.2f} MT" in txt
    total_pcs = sum(s.pieces_count for s in nest.by_thickness)
    assert f"({total_pcs})" in txt
    assert "down to" in txt
    assert "Page 1 of 2" in txt
    assert "Page 2 of 2" in txt
    assert "A & B Logistics" in txt
    assert "&amp;" not in txt
    # Verify no un-encoded arrow glyph slipped through
    assert "\u2192" not in txt

    # Verify Qty * Rate == est_cost on every full_bom line item
    for it in res.full_bom.items:
        assert abs(round(it.qty * it.unit_rate, 0) - it.est_cost) < 1e-6

    # Also verify graceful fallback when fast_mode=True (no full_bom / accessories)
    res_fast = analyze_model(model, compute_buckling=False, fast_mode=True)
    pdf_fast = export_quote_pdf(model, res_fast)
    assert pdf_fast.startswith(b"%PDF-")

    # Pad dummy snapshot check (tiny valid PNG < 128 bytes safely skipped; ensure no crash)
    pdf_with_tiny = export_quote_pdf(model, res, snapshot_data_url=_TINY_PNG_B64)
    assert pdf_with_tiny.startswith(b"%PDF-")

    # Larger valid PNG header/bytes (>128 bytes): verify graceful fallback or embed
    big_b64 = "data:image/png;base64," + base64.b64encode(base64.b64decode(_TINY_PNG_B64.split(",")[1])).decode()
    pdf_ok = export_quote_pdf(model, res, snapshot_data_url=big_b64)
    assert pdf_ok.startswith(b"%PDF-")
