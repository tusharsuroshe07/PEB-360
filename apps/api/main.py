"""FastAPI service exposing the headless ``peb_core`` engineering engine."""

from __future__ import annotations

import re
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from apps.api import db

from peb_core.codes.registry import CodeMetadata, list_codes_by_role
from peb_core.design.coupled_3d_check import Coupled3DCheckReport, run_coupled_3d_check
from peb_core.engine import analyze_model
from peb_core.model.presets import get_presets
from peb_core.model.schema import (
    DEFAULT_FLANGE_WIDTHS_MM,
    DEFAULT_PLATE_THICKNESSES_MM,
    AnalysisResult,
    OptimizationResult,
    ProjectModel,
)
from peb_core.io.staad_importer import StaadImportResult, import_staad_std
from peb_core.io.text_batch import BatchRowResult, run_batch_text
from peb_core.loads.india_cities import INDIA_CITIES, IndianCityClimate
from peb_core.modules.cold_formed import ColdFormedInput, ColdFormedResult, design_cold_formed_member
from peb_core.modules.lgsf_building import LGSFBuildingInput, LGSFBuildingResult, design_lgsf_building
from peb_core.modules.open_web_joist import JoistInput, JoistResult, design_sji_joist
from peb_core.optimizer.cost_optimizer import CostOptimizationResult, optimize_total_cost
from peb_core.optimizer.plate_optimizer import optimize_model
from peb_core.outputs.anchor_bolt_dxf import export_anchor_bolt_plan_dxf
from peb_core.outputs.bom import export_bom_csv, export_bom_xlsx
from peb_core.outputs.dxf_generator import export_frame_dxf
from peb_core.outputs.framing_plan_dxf import export_framing_plan_dxf
from peb_core.outputs.ifc_exporter import export_ifc4
from peb_core.outputs.joist_dxf import compute_joist_panels, export_joist_shop_dxf
from peb_core.outputs.nc1_exporter import export_nc1_zip
from peb_core.outputs.pdf_report import export_pdf_report
from peb_core.outputs.plate_nesting import PlateNestingResult, compute_plate_nesting, export_nesting_csv
from peb_core.outputs.quote_pdf import export_quote_pdf
from peb_core.outputs.shop_dxf import export_shop_details_dxf
from peb_core.outputs.shop_tickets_dxf import export_shop_tickets_dxf
from peb_core.outputs.staad_exporter import export_staad_std
from peb_core.solver.modal2d import ModalAnalysisResult, run_modal_analysis
from peb_core.validation import ValidationReport, run_validation_report

app = FastAPI(
    title="PEB 360 API",
    version="0.1.0",
    description="Headless PEB tapered portal frame design API (IS 800:2007 / IS 875 / IS 1893)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _safe_filename(name: str, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_") or "peb_project"
    return f"{slug}.{ext}"


db.init_db()


class SaveProjectRequest(BaseModel):
    project_id: int | None = None
    name: str = Field(min_length=1, max_length=120)
    mode: Literal["build", "check"] = "build"
    model: ProjectModel


class ReviewRequest(BaseModel):
    action: Literal["APPROVED", "REVISE"]
    note: str = Field(default="", max_length=500)
    reviewer_name: str = Field(default="Engineer", max_length=80)


class ValidateResponse(BaseModel):
    valid: bool
    warnings: list[str]
    errors: list[str]


@app.get("/api/v1/projects")
def list_projects() -> list[dict]:
    return db.list_projects()


@app.post("/api/v1/projects")
def save_project(req: SaveProjectRequest) -> dict:
    res = analyze_model(req.model, compute_buckling=False)
    total_mt = (res.full_bom.total_steel_kg if res.full_bom else res.bom.total_primary_weight_kg) / 1000.0
    return db.save_project(
        name=req.name,
        mode=req.mode,
        primary_code=req.model.meta.primary_code,
        load_code=req.model.meta.load_code,
        status=res.status,
        max_dc=res.max_strength_ratio,
        total_steel_mt=round(total_mt, 2),
        model_dict=req.model.model_dump(),
        project_id=req.project_id,
    )


@app.get("/api/v1/projects/{project_id}")
def get_project(project_id: int) -> dict:
    proj = db.get_project_detail(project_id)
    if not proj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return proj


@app.delete("/api/v1/projects/{project_id}")
def delete_project(project_id: int) -> dict:
    ok = db.delete_project(project_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return {"deleted": True}


@app.post("/api/v1/projects/{project_id}/review")
def submit_review(project_id: int, req: ReviewRequest) -> dict:
    log = db.add_review_log(
        project_id=project_id,
        action=req.action,
        note=req.note,
        reviewer_name=req.reviewer_name,
    )
    if not log:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return log


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "engine": "peb_core", "version": "0.1.0"}


@app.get("/api/v1/india-cities", response_model=list[IndianCityClimate])
def list_india_cities() -> list[IndianCityClimate]:
    """Return Indian city-wise basic wind speed (IS 875 Pt 3) & seismic zone (IS 1893)."""
    return INDIA_CITIES


@app.get("/api/v1/codes", response_model=list[CodeMetadata])
def list_codes() -> list[CodeMetadata]:
    """Return metadata for all 11 supported design standards."""
    return list_codes_by_role()


@app.post("/api/v1/design/cold-formed", response_model=ColdFormedResult)
def check_cold_formed(inp: ColdFormedInput) -> ColdFormedResult:
    """Run AISI S100 (LRFD) or IS 801:1975 (WSM) purlin/girt design check."""
    return design_cold_formed_member(inp)


@app.post("/api/v1/design/joist", response_model=JoistResult)
def check_joist(inp: JoistInput) -> JoistResult:
    """Run SJI open-web steel joist (K/LH-Series) preliminary design check."""
    return design_sji_joist(inp)


@app.post("/api/v1/design/joist-panels")
def joist_panels(inp: JoistInput) -> dict:
    res = design_sji_joist(inp)
    return {"result": res, "panels": compute_joist_panels(inp, res)}


@app.post("/api/v1/exports/joist-dxf")
def export_joist_dxf(inp: JoistInput) -> Response:
    res = design_sji_joist(inp)
    data = export_joist_shop_dxf(inp, res)
    return Response(
        content=data,
        media_type="application/dxf",
        headers={"Content-Disposition": f'attachment; filename="{res.suggested_designation}_Shop.dxf"'},
    )


@app.post("/api/v1/exports/shop-dxf")
def export_shop_dxf(model: ProjectModel) -> Response:
    res = analyze_model(model, compute_buckling=False)
    data = export_shop_details_dxf(model, res)
    fname = _safe_filename(model.meta.name + "_ShopConnections", "dxf")
    return Response(
        content=data,
        media_type="application/dxf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/v1/design/lgsf-building", response_model=LGSFBuildingResult)
def check_lgsf_building(inp: LGSFBuildingInput) -> LGSFBuildingResult:
    """Run dedicated cold-formed LGSF building design (studs, tracks & roof trusses)."""
    return design_lgsf_building(inp)


class BatchTextRequest(BaseModel):
    text: str


@app.post("/api/v1/batch/text", response_model=list[BatchRowResult])
def run_batch(req: BatchTextRequest) -> list[BatchRowResult]:
    """Parse GMatrix-style CSV/text lines and batch-analyze warehouse variants."""
    try:
        return run_batch_text(req.text)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/compare-codes")
def compare_codes(model: ProjectModel) -> list[dict]:
    """Side-by-side comparison of the current frame across 6 primary steel standards."""
    from copy import deepcopy

    out: list[dict] = []
    for p_code, l_code in [
        ("IS800", "IS800"),
        ("AISC", "ASCE7"),
        ("EC3", "EC3"),
        ("3ECP", "3ECP"),
        ("NSCP", "NSCP"),
        ("BNBC", "BNBC"),
    ]:
        m = deepcopy(model)
        m.meta.primary_code = p_code  # type: ignore[assignment]
        m.meta.load_code = l_code  # type: ignore[assignment]
        r = analyze_model(m, compute_buckling=False, fast_mode=True)
        out.append(
            {
                "primary_code": p_code,
                "load_code": l_code,
                "status": r.status,
                "max_dc": r.max_strength_ratio,
                "service_dc": r.max_serviceability_ratio,
                "governing_combo": r.governing_combo,
            }
        )
    return out


@app.get("/api/v1/presets")
def list_presets() -> dict[str, ProjectModel]:
    return get_presets()


@app.get("/api/v1/catalog")
def get_catalog() -> dict[str, list[float]]:
    return {
        "plate_thicknesses_mm": DEFAULT_PLATE_THICKNESSES_MM,
        "flange_widths_mm": DEFAULT_FLANGE_WIDTHS_MM,
    }


@app.post("/api/v1/models/validate", response_model=ValidateResponse)
def validate_model(model: ProjectModel) -> ValidateResponse:
    warnings: list[str] = []
    errors: list[str] = []

    # Check depth continuity & practical web slenderness
    if abs(model.sections.column.d_end_mm - model.sections.rafter_haunch.d_start_mm) > 100:
        warnings.append("Column top depth differs from haunch start depth by > 100 mm.")
    if model.sections.column.d_end_mm / model.sections.column.tw_mm > 200:
        warnings.append("Column web slenderness d/tw > 200; consider thicker web or transverse stiffeners.")
    if model.sections.rafter_haunch.d_start_mm / model.sections.rafter_haunch.tw_mm > 200:
        warnings.append("Rafter haunch web slenderness d/tw > 200; consider thicker web or stiffeners.")
    if model.geometry.span_mm > 45_000 and not model.geometry.interior_column_positions_mm:
        warnings.append("Clear span > 45 m: verify deflection, sway, and shipping splice lengths carefully.")

    return ValidateResponse(valid=len(errors) == 0, warnings=warnings, errors=errors)


@app.post("/api/v1/models/analyze", response_model=AnalysisResult)
def run_analysis(model: ProjectModel) -> AnalysisResult:
    try:
        return analyze_model(model, compute_buckling=True)
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/models/optimize", response_model=OptimizationResult)
def run_optimization(
    model: ProjectModel,
    max_iterations: int = Query(default=30, ge=5, le=80),
) -> OptimizationResult:
    try:
        return optimize_model(model, max_iterations=max_iterations)
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/models/optimize-cost", response_model=CostOptimizationResult)
def run_cost_optimization(
    model: ProjectModel,
    max_iterations: int = Query(default=24, ge=5, le=60),
) -> CostOptimizationResult:
    try:
        return optimize_total_cost(model, max_iterations=max_iterations)
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/exports/bom")
def export_bom(
    model: ProjectModel,
    fmt: Literal["xlsx", "csv"] = Query(default="xlsx"),
) -> Response:
    res = analyze_model(model, compute_buckling=False)
    if fmt == "csv":
        data = export_bom_csv(res.bom)
        media = "text/csv"
        fname = _safe_filename(model.meta.name + "_BOM", "csv")
    else:
        data = export_bom_xlsx(res.bom, project_name=model.meta.name, full_bom=res.full_bom)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        fname = _safe_filename(model.meta.name + "_BOM", "xlsx")
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/v1/exports/dxf")
def export_dxf(model: ProjectModel) -> Response:
    res = analyze_model(model, compute_buckling=False)
    data = export_frame_dxf(model, res)
    fname = _safe_filename(model.meta.name + "_Elevation", "dxf")
    return Response(
        content=data,
        media_type="application/dxf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/v1/exports/anchor-plan-dxf")
def export_anchor_plan(model: ProjectModel) -> Response:
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    data = export_anchor_bolt_plan_dxf(model, res)
    fname = _safe_filename(model.meta.name + "_AnchorBoltPlan", "dxf")
    return Response(
        content=data,
        media_type="application/dxf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/v1/exports/framing-plan-dxf")
def export_framing_plan(model: ProjectModel) -> Response:
    res = analyze_model(model, compute_buckling=False, fast_mode=False)
    data = export_framing_plan_dxf(model, res)
    fname = _safe_filename(model.meta.name + "_RoofFramingPlan", "dxf")
    return Response(
        content=data,
        media_type="application/dxf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/v1/exports/shop-tickets-dxf")
def export_shop_tickets(model: ProjectModel) -> Response:
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    data = export_shop_tickets_dxf(model, res)
    fname = _safe_filename(model.meta.name + "_ShopTickets", "dxf")
    return Response(
        content=data,
        media_type="application/dxf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/v1/exports/ifc")
def export_ifc_endpoint(model: ProjectModel) -> Response:
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    data = export_ifc4(model, res)
    fname = _safe_filename(model.meta.name + "_BIM", "ifc")
    return Response(
        content=data,
        media_type="application/x-step",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/v1/exports/report")
def export_report(model: ProjectModel) -> Response:
    res = analyze_model(model, compute_buckling=True)
    data = export_pdf_report(model, res)
    fname = _safe_filename(model.meta.name + "_CalcReport", "pdf")
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/v1/exports/staad")
def export_staad(model: ProjectModel) -> Response:
    res = analyze_model(model, compute_buckling=False, fast_mode=True)
    data = export_staad_std(model, res)
    fname = _safe_filename(model.meta.name, "std")
    return Response(
        content=data,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


class StaadImportRequest(BaseModel):
    content: str


@app.post("/api/v1/imports/staad", response_model=StaadImportResult)
def import_staad_endpoint(req: StaadImportRequest) -> StaadImportResult:
    try:
        return import_staad_std(req.content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/exports/nc1")
def export_nc1_endpoint(model: ProjectModel) -> Response:
    res = analyze_model(model, compute_buckling=False, fast_mode=False)
    data = export_nc1_zip(model, res)
    fname = _safe_filename(model.meta.name + "_CNC_DSTV", "zip")
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/v1/validation/report", response_model=ValidationReport)
def validation_report(model: ProjectModel) -> ValidationReport:
    return run_validation_report(model)


@app.post("/api/v1/analysis/modal", response_model=ModalAnalysisResult)
def modal_analysis_endpoint(
    model: ProjectModel,
    max_modes: int = Query(default=6, ge=1, le=12),
) -> ModalAnalysisResult:
    try:
        return run_modal_analysis(model, max_modes=max_modes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/analysis/coupled-3d", response_model=Coupled3DCheckReport)
def coupled_3d_check_endpoint(model: ProjectModel) -> Coupled3DCheckReport:
    try:
        res = analyze_model(model, compute_buckling=False, fast_mode=False)
        return run_coupled_3d_check(model, res)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class NestingRequest(BaseModel):
    model: ProjectModel
    stock_width_mm: float = Field(default=2500.0, ge=1000.0, le=4000.0)
    stock_length_mm: float = Field(default=12000.0, ge=3000.0, le=18000.0)
    kerf_mm: float = Field(default=6.0, ge=0.0, le=20.0)


@app.post("/api/v1/exports/nesting", response_model=PlateNestingResult)
def run_plate_nesting(req: NestingRequest) -> PlateNestingResult:
    res = analyze_model(req.model, compute_buckling=False, fast_mode=True)
    return compute_plate_nesting(
        res.bom,
        stock_width_mm=req.stock_width_mm,
        stock_length_mm=req.stock_length_mm,
        kerf_mm=req.kerf_mm,
        density_kg_m3=req.model.meta.steel_grade.density_kg_m3,
    )


@app.post("/api/v1/exports/nesting-csv")
def export_nesting_csv_endpoint(req: NestingRequest) -> Response:
    res = analyze_model(req.model, compute_buckling=False, fast_mode=True)
    nesting = compute_plate_nesting(
        res.bom,
        stock_width_mm=req.stock_width_mm,
        stock_length_mm=req.stock_length_mm,
        kerf_mm=req.kerf_mm,
        density_kg_m3=req.model.meta.steel_grade.density_kg_m3,
    )
    data = export_nesting_csv(nesting)
    fname = _safe_filename(req.model.meta.name + "_CutList", "csv")
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


class QuotePdfRequest(BaseModel):
    model: ProjectModel
    snapshot_data_url: str | None = None
    stock_width_mm: float = Field(default=2500.0, ge=1000.0, le=4000.0)
    stock_length_mm: float = Field(default=12000.0, ge=3000.0, le=18000.0)


@app.post("/api/v1/exports/quote-pdf")
def export_quote_pdf_endpoint(req: QuotePdfRequest) -> Response:
    # Full analysis is required so full_bom, accessories, connections & foundation appear accurately.
    res = analyze_model(req.model, compute_buckling=False, fast_mode=False)
    nesting = compute_plate_nesting(
        res.bom,
        stock_width_mm=req.stock_width_mm,
        stock_length_mm=req.stock_length_mm,
        density_kg_m3=req.model.meta.steel_grade.density_kg_m3,
    )
    data = export_quote_pdf(req.model, res, nesting=nesting, snapshot_data_url=req.snapshot_data_url)
    fname = _safe_filename(req.model.meta.name + "_Quotation", "pdf")
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
