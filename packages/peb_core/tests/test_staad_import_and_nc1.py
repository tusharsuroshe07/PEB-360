"""Tests for two-way STAAD.Pro (.std) import round-trip and DSTV (.nc1) CNC export ZIP."""

from __future__ import annotations

import io
import zipfile

from peb_core.engine import analyze_model
from peb_core.io.staad_importer import import_staad_std
from peb_core.model.presets import get_presets
from peb_core.outputs.nc1_exporter import export_nc1_zip
from peb_core.outputs.staad_exporter import export_staad_std


def test_staad_roundtrip_export_then_import():
    orig = get_presets()["warehouse_24x45"]
    res = analyze_model(orig, compute_buckling=False, fast_mode=True)
    std_text = export_staad_std(orig, res).decode("utf-8")

    imp = import_staad_std(std_text)
    m = imp.model
    s = imp.summary

    assert s.joints_parsed > 20
    assert s.members_parsed > 20
    assert s.frames_detected == len(res.frame_z_positions_mm)
    assert abs(m.geometry.span_mm - orig.geometry.span_mm) < 10.0
    assert abs(m.geometry.total_length_mm - orig.geometry.total_length_mm) < 20.0
    assert m.geometry.base_condition == orig.geometry.base_condition
    assert m.meta.primary_code == "IS800"
    assert s.tapered_cards_parsed > 0


def test_staad_import_external_aisc_fixed_base():
    sample = """
    STAAD SPACE
    JOB NAME Custom AISC Shed
    UNIT METER KN
    JOINT COORDINATES
    1 0 0 0; 2 0 7.5 0; 3 10 9.5 0; 4 20 7.5 0; 5 20 0 0;
    6 0 0 8; 7 0 7.5 8; 8 10 9.5 8; 9 20 7.5 8; 10 20 0 8;
    MEMBER INCIDENCES
    1 1 2; 2 2 3; 3 3 4; 4 4 5;
    SUPPORTS
    1 5 6 10 FIXED
    PARAMETER 1
    CODE AISC UNIFIED 2016
    FINISH
    """
    imp = import_staad_std(sample)
    assert imp.model.meta.name == "Custom AISC Shed"
    assert imp.model.meta.primary_code == "AISC"
    assert imp.model.geometry.base_condition.value == "fixed"
    assert abs(imp.model.geometry.span_mm - 20000.0) < 10.0
    assert imp.summary.frames_detected == 2


def test_dstv_nc1_zip_contains_valid_plate_and_connection_files():
    model = get_presets()["warehouse_24x45"]
    res = analyze_model(model, compute_buckling=False, fast_mode=False)
    data = export_nc1_zip(model, res)

    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        names = zf.namelist()
        assert "manifest.txt" in names
        nc1_files = [n for n in names if n.endswith(".nc1")]
        assert len(nc1_files) >= len(res.bom.items)
        sample_nc1 = zf.read(nc1_files[0]).decode("utf-8")
        assert sample_nc1.startswith("ST\n")
        assert "\nAK\n" in sample_nc1
        assert "\nEN\n" in sample_nc1
        conn_files = [n for n in nc1_files if n.startswith("CONN_")]
        assert len(conn_files) >= 1
        assert "\nBO\n" in zf.read(conn_files[0]).decode("utf-8")
