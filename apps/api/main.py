"""FastAPI service exposing the headless ``peb_core`` engineering engine."""

from __future__ import annotations

import os
import re
import sqlite3
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from apps.api import auth, db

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
from peb_core.loads.regional_codes import BNBC_CITIES, EC3_NATIONAL_ANNEXES, NSCP_CITIES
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

_default_origins = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8080,http://localhost:8080"
_cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", _default_origins).split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _safe_filename(name: str, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_") or "peb_project"
    return f"{slug}.{ext}"


db.init_db()


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    full_name: str = Field(default="", max_length=80)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class UpdateProfileRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=80)


class UpdateBrandingRequest(BaseModel):
    company_name: str = Field(default="", max_length=120)
    company_address: str = Field(default="", max_length=220)
    company_contact: str = Field(default="", max_length=160)
    company_footer: str = Field(default="", max_length=180)
    company_logo_data_url: str = Field(default="", max_length=800_000)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class SaveProjectRequest(BaseModel):
    project_id: int | None = None
    name: str = Field(min_length=1, max_length=120)
    mode: Literal["build", "check"] = "build"
    model: ProjectModel


class UpdateProjectDetailsRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    client: str = Field(default="", max_length=120)
    location: str = Field(default="", max_length=160)
    engineer: str = Field(default="", max_length=100)


class ReviewRequest(BaseModel):
    action: Literal["APPROVED", "REVISE"]
    note: str = Field(default="", max_length=500)
    reviewer_name: str | None = Field(default=None, max_length=80)


class ValidateResponse(BaseModel):
    valid: bool
    warnings: list[str]
    errors: list[str]


def _client_key(request: Request, email: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{host}:{auth.normalize_email(email)}"


@app.post("/api/v1/auth/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest, request: Request, response: Response) -> dict:
    auth.auth_rate_limiter.check(_client_key(request, req.email))
    email = auth.validate_email(req.email)
    auth.validate_password(req.password)
    pw_hash = auth.hash_password(req.password)
    try:
        user = db.create_user(email=email, full_name=req.full_name, password_hash=pw_hash)
    except db.DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )
    # Require explicit login after account creation — do not issue a session cookie here.
    prev_tok = auth.extract_session_token(request)
    if prev_tok:
        db.delete_session(auth.hash_token(prev_tok))
    auth.clear_session_cookie(response)
    return {
        "user": auth.public_user_dict(user),
        "message": "Account created successfully. Please sign in.",
    }


@app.post("/api/v1/auth/login")
def login(req: LoginRequest, request: Request, response: Response) -> dict:
    key = _client_key(request, req.email)
    auth.auth_rate_limiter.check(key)
    email = auth.normalize_email(req.email)
    user = db.get_user_by_email(email)
    if not user or not auth.verify_password(req.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    auth.auth_rate_limiter.reset(key)
    # Regenerate session ID on login to prevent session fixation.
    prev_tok = auth.extract_session_token(request)
    if prev_tok:
        db.delete_session(auth.hash_token(prev_tok))
    db.update_last_login(user["id"])
    raw_token, token_hash, expires_at = auth.generate_session_token()
    db.create_session(token_hash=token_hash, user_id=user["id"], expires_at=expires_at)
    auth.set_session_cookie(response, raw_token)
    return {"user": auth.public_user_dict(user), "expires_at": expires_at}


@app.post("/api/v1/auth/logout")
def logout(request: Request, response: Response) -> dict:
    raw_token = auth.extract_session_token(request)
    if raw_token:
        db.delete_session(auth.hash_token(raw_token))
    auth.clear_session_cookie(response)
    return {"logged_out": True}


@app.get("/api/v1/auth/me")
def get_me(current_user: dict = Depends(auth.get_current_user)) -> dict:
    return {"user": auth.public_user_dict(current_user)}


@app.patch("/api/v1/auth/profile")
def update_profile(
    req: UpdateProfileRequest,
    current_user: dict = Depends(auth.get_current_user),
) -> dict:
    clean_name = req.full_name.strip()
    if not clean_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Display name cannot be empty.")
    updated = db.update_user_profile(current_user["id"], clean_name)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return {"user": auth.public_user_dict(updated)}


@app.patch("/api/v1/auth/branding")
def update_branding(
    req: UpdateBrandingRequest,
    current_user: dict = Depends(auth.get_current_user),
) -> dict:
    norm_logo = auth.validate_and_normalize_logo(req.company_logo_data_url)
    updated = db.update_user_branding(
        user_id=current_user["id"],
        company_name=req.company_name,
        company_address=req.company_address,
        company_contact=req.company_contact,
        company_footer=req.company_footer,
        company_logo_data_url=norm_logo,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return {"user": auth.public_user_dict(updated)}


@app.post("/api/v1/auth/change-password")
def change_password(
    req: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: dict = Depends(auth.get_current_user),
) -> dict:
    key = _client_key(request, current_user["email"])
    auth.auth_rate_limiter.check(key)
    user_row = db.get_user_by_id(current_user["id"])
    if not user_row or not auth.verify_password(req.current_password, user_row["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect.")
    auth.validate_password(req.new_password)
    if req.new_password == req.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from your current password.",
        )
    new_hash = auth.hash_password(req.new_password)
    db.update_user_password(current_user["id"], new_hash)
    auth.auth_rate_limiter.reset(key)
    # Revoke all previous sessions (including other devices) and rotate a fresh cookie for this browser.
    db.delete_user_sessions(current_user["id"])
    raw_token, token_hash, expires_at = auth.generate_session_token()
    db.create_session(token_hash=token_hash, user_id=current_user["id"], expires_at=expires_at)
    auth.set_session_cookie(response, raw_token)
    return {
        "changed": True,
        "message": "Password updated. Other active sessions have been signed out.",
        "expires_at": expires_at,
    }


class UpdateUserRoleRequest(BaseModel):
    role: Literal["admin", "engineer"]


@app.get("/api/v1/admin/projects")
def admin_list_projects(
    owner_id: str | None = Query(default=None),
    current_user: dict = Depends(auth.require_admin),
) -> list[dict]:
    if owner_id == "unassigned":
        return db.list_all_projects(unassigned_only=True)
    if owner_id is not None and owner_id.strip():
        try:
            oid = int(owner_id)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid owner_id.")
        return db.list_all_projects(owner_user_id=oid)
    return db.list_all_projects()


@app.get("/api/v1/admin/users")
def admin_list_users(current_user: dict = Depends(auth.require_admin)) -> list[dict]:
    return db.list_all_users()


@app.patch("/api/v1/admin/users/{user_id}/role")
def admin_update_user_role(
    user_id: int,
    req: UpdateUserRoleRequest,
    current_user: dict = Depends(auth.require_admin),
) -> dict:
    if user_id == current_user["id"] and req.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot remove your own admin role.",
        )
    updated = db.set_user_role(user_id=user_id, role=req.role)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return {"user": auth.public_user_dict(updated)}


@app.get("/api/v1/projects")
def list_projects(current_user: dict = Depends(auth.get_current_user)) -> list[dict]:
    return db.list_projects(owner_user_id=current_user["id"])


@app.post("/api/v1/projects")
def save_project(req: SaveProjectRequest, current_user: dict = Depends(auth.get_current_user)) -> dict:
    res = analyze_model(req.model, compute_buckling=False)
    total_mt = (res.full_bom.total_steel_kg if res.full_bom else res.bom.total_primary_weight_kg) / 1000.0
    try:
        return db.save_project(
            name=req.name,
            mode=req.mode,
            primary_code=req.model.meta.primary_code,
            load_code=req.model.meta.load_code,
            status=res.status,
            max_dc=res.max_strength_ratio,
            total_steel_mt=round(total_mt, 2),
            model_dict=req.model.model_dump(),
            owner_user_id=current_user["id"],
            project_id=req.project_id,
            allow_all=auth.is_admin(current_user),
        )
    except db.ProjectNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")


@app.get("/api/v1/projects/{project_id}")
def get_project(project_id: int, current_user: dict = Depends(auth.get_current_user)) -> dict:
    proj = db.get_project_detail(
        project_id,
        owner_user_id=current_user["id"],
        allow_all=auth.is_admin(current_user),
    )
    if not proj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return proj


@app.patch("/api/v1/projects/{project_id}")
def update_project_details(
    project_id: int,
    req: UpdateProjectDetailsRequest,
    current_user: dict = Depends(auth.get_current_user),
) -> dict:
    clean_name = req.name.strip()
    if not clean_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Project name cannot be empty.")
    updated = db.update_project_details(
        project_id=project_id,
        owner_user_id=current_user["id"],
        name=clean_name,
        client=req.client,
        location=req.location,
        engineer=req.engineer,
        allow_all=auth.is_admin(current_user),
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return updated


@app.delete("/api/v1/projects/{project_id}")
def delete_project(project_id: int, current_user: dict = Depends(auth.get_current_user)) -> dict:
    ok = db.delete_project(
        project_id,
        owner_user_id=current_user["id"],
        allow_all=auth.is_admin(current_user),
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return {"deleted": True}


@app.post("/api/v1/projects/{project_id}/review")
def submit_review(
    project_id: int,
    req: ReviewRequest,
    current_user: dict = Depends(auth.get_current_user),
) -> dict:
    reviewer = (req.reviewer_name or current_user.get("full_name") or current_user["email"]).strip()
    log = db.add_review_log(
        project_id=project_id,
        owner_user_id=current_user["id"],
        action=req.action,
        note=req.note,
        reviewer_name=reviewer,
        allow_all=auth.is_admin(current_user),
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


@app.get("/api/v1/regional-presets")
def list_regional_presets() -> dict:
    """Return NSCP 2015, BNBC 2020 city wind/seismic tables & EC3 National Annex factors."""
    return {
        "nscp_cities": [c.model_dump() for c in NSCP_CITIES],
        "bnbc_cities": [c.model_dump() for c in BNBC_CITIES],
        "ec3_annexes": [a.model_dump() for a in EC3_NATIONAL_ANNEXES.values()],
    }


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
def export_report(model: ProjectModel, request: Request) -> Response:
    branding = auth.branding_dict_from_user(auth.get_optional_user(request))
    res = analyze_model(model, compute_buckling=True)
    data = export_pdf_report(model, res, branding=branding)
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
def export_quote_pdf_endpoint(req: QuotePdfRequest, request: Request) -> Response:
    branding = auth.branding_dict_from_user(auth.get_optional_user(request))
    # Full analysis is required so full_bom, accessories, connections & foundation appear accurately.
    res = analyze_model(req.model, compute_buckling=False, fast_mode=False)
    nesting = compute_plate_nesting(
        res.bom,
        stock_width_mm=req.stock_width_mm,
        stock_length_mm=req.stock_length_mm,
        density_kg_m3=req.model.meta.steel_grade.density_kg_m3,
    )
    data = export_quote_pdf(
        req.model,
        res,
        nesting=nesting,
        snapshot_data_url=req.snapshot_data_url,
        branding=branding,
    )
    fname = _safe_filename(req.model.meta.name + "_Quotation", "pdf")
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
