"""Tests for closed-form structural validation benchmarks and STAAD.Pro .std export."""

from __future__ import annotations

from peb_core.engine import analyze_model
from peb_core.model.presets import get_presets
from peb_core.outputs.staad_exporter import export_staad_std
from peb_core.validation import run_validation_report


def test_validation_benchmarks_all_pass():
    model = get_presets()["warehouse_24x45"]
    report = run_validation_report(model)
    assert report.overall_status == "PASS", [c for c in report.checks if c.status != "PASS"]
    assert report.passed_count == report.total_count
    assert report.total_count >= 10
    assert report.max_error_pct < 1.0


def test_staad_export_structure_and_cards():
    model = get_presets()["warehouse_24x45"]
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    std_text = export_staad_std(model, res).decode("utf-8")

    for required in (
        "STAAD SPACE",
        "UNIT METER KN",
        "JOINT COORDINATES",
        "MEMBER INCIDENCES",
        "DEFINE MATERIAL START",
        "ISOTROPIC STEEL",
        "MEMBER PROPERTY",
        "TAPERED ",
        "MEMBER TENSION",
        "SUPPORTS",
        "PINNED",
        "LOAD 1 LOADTYPE Dead TITLE DL",
        "LOAD COMB 101 ",
        "PERFORM ANALYSIS",
        "CODE IS800 LSD",
        "CHECK CODE ALL",
        "FINISH",
    ):
        assert required in std_text, f"Missing STAAD card: {required}"


def test_staad_export_aisc_code_card():
    model = get_presets()["warehouse_18x36"].model_copy(deep=True)
    model.meta.primary_code = "AISC"  # type: ignore[assignment]
    model.meta.load_code = "ASCE7"  # type: ignore[assignment]
    std_text = export_staad_std(model).decode("utf-8")
    assert "CODE AISC UNIFIED 2016" in std_text
