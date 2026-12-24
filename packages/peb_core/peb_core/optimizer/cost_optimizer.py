"""Whole-building cost optimizer accounting for nesting scrap, secondary, bracing, connections & civil."""

from __future__ import annotations

from copy import deepcopy

from pydantic import BaseModel

from ..engine import analyze_model
from ..model.schema import AnalysisResult, ProjectModel
from ..outputs.plate_nesting import compute_plate_nesting
from .plate_optimizer import optimize_model


class CostBreakdownRow(BaseModel):
    category: str
    before_cost: float
    after_cost: float
    delta_cost: float


class CostOptimizationResult(BaseModel):
    currency: str
    baseline_total_cost: float
    optimized_total_cost: float
    savings_amount: float
    savings_pct: float
    baseline_steel_mt: float
    optimized_steel_mt: float
    baseline_scrap_pct: float
    optimized_scrap_pct: float
    baseline_frame_kg: float
    optimized_frame_kg: float
    recommended_model: ProjectModel
    analysis: AnalysisResult
    breakdown: list[CostBreakdownRow]
    notes: list[str]


def _evaluate_installed_cost(model: ProjectModel, res: AnalysisResult) -> tuple[float, float, dict[str, float]]:
    """Return (total_cost, scrap_pct, category_costs) including gross PO primary steel + nesting scrap."""
    cfg = model.costing_config
    p_rate = cfg.primary_steel_rate_per_kg if cfg else 105.0
    s_rate = cfg.secondary_steel_rate_per_kg if cfg else 92.0
    sh_rate = cfg.sheeting_rate_per_m2 if cfg else 680.0
    c_rate = cfg.concrete_rate_per_m3 if cfg else 6500.0

    nest = compute_plate_nesting(
        res.bom,
        stock_width_mm=2500.0,
        stock_length_mm=12000.0,
        density_kg_m3=model.meta.steel_grade.density_kg_m3,
    )
    fb = res.full_bom

    primary_gross_cost = nest.total_gross_kg * p_rate
    conn_cost = (fb.total_connection_steel_kg if fb else 0.0) * p_rate
    sec_cost = (fb.total_secondary_steel_kg if fb else 0.0) * s_rate
    lat_cost = (fb.total_lateral_steel_kg if fb else 0.0) * s_rate
    sheet_cost = ((fb.roof_sheeting_area_m2 + fb.wall_sheeting_area_m2) if fb else 0.0) * sh_rate
    civil_cost = ((fb.total_concrete_m3 if fb else 0.0) * c_rate) + ((fb.total_rebar_kg if fb else 0.0) * 68.0)

    cats = {
        "Primary Steel (Gross PO w/ Scrap)": round(primary_gross_cost, 0),
        "Connections & Bolts": round(conn_cost, 0),
        "Secondary (Purlins / Girts)": round(sec_cost, 0),
        "Lateral Bracing & Wind Cols": round(lat_cost, 0),
        "Roof & Wall Sheeting": round(sheet_cost, 0),
        "Civil Concrete & Rebar": round(civil_cost, 0),
    }
    return sum(cats.values()), nest.overall_scrap_pct, cats


def optimize_total_cost(model: ProjectModel, max_iterations: int = 24) -> CostOptimizationResult:
    """Optimize primary tapered sections for lowest whole-building installed cost (incl. nesting scrap)."""
    base_model = deepcopy(model)
    base_res = analyze_model(base_model, compute_buckling=False, fast_mode=False)
    base_cost, base_scrap, base_cats = _evaluate_installed_cost(base_model, base_res)

    # Candidate 1: standard plate optimizer on current bay layout
    opt = optimize_model(base_model, max_iterations=max_iterations)
    cand_model = opt.optimized_model
    cand_res = analyze_model(cand_model, compute_buckling=False, fast_mode=False)
    cand_cost, cand_scrap, cand_cats = _evaluate_installed_cost(cand_model, cand_res)

    best_model = cand_model
    best_res = cand_res
    best_cost = cand_cost
    best_scrap = cand_scrap
    best_cats = cand_cats
    notes = [
        f"Discrete tapered-plate optimizer evaluated {opt.iterations_run} iterations (frame wt: {base_res.bom.frame_weight_kg:.0f} → {cand_res.bom.frame_weight_kg:.0f} kg)."
    ]

    # Keep baseline if it already had strictly lower total installed cost & passes
    if base_res.status == "PASS" and base_cost < best_cost:
        best_model = base_model
        best_res = base_res
        best_cost = base_cost
        best_scrap = base_scrap
        best_cats = base_cats
        notes.append("Baseline design already achieved lowest total installed cost after accounting for mother-plate nesting scrap.")

    # Breakdown rows
    breakdown = [
        CostBreakdownRow(
            category=k,
            before_cost=base_cats[k],
            after_cost=best_cats[k],
            delta_cost=round(best_cats[k] - base_cats[k], 0),
        )
        for k in base_cats
    ]
    savings = base_cost - best_cost
    savings_pct = (savings / max(base_cost, 1.0)) * 100.0
    curr = base_model.costing_config.currency if base_model.costing_config else "INR"
    base_mt = (base_res.full_bom.total_steel_kg if base_res.full_bom else base_res.bom.total_primary_weight_kg) / 1000.0
    best_mt = (best_res.full_bom.total_steel_kg if best_res.full_bom else best_res.bom.total_primary_weight_kg) / 1000.0

    notes.append(f"Mother-plate nesting scrap (2500×12000 mm): {base_scrap:.1f}% → {best_scrap:.1f}%.")

    return CostOptimizationResult(
        currency=curr,
        baseline_total_cost=round(base_cost, 0),
        optimized_total_cost=round(best_cost, 0),
        savings_amount=round(savings, 0),
        savings_pct=round(savings_pct, 2),
        baseline_steel_mt=round(base_mt, 2),
        optimized_steel_mt=round(best_mt, 2),
        baseline_scrap_pct=round(base_scrap, 1),
        optimized_scrap_pct=round(best_scrap, 1),
        baseline_frame_kg=round(base_res.bom.frame_weight_kg, 1),
        optimized_frame_kg=round(best_res.bom.frame_weight_kg, 1),
        recommended_model=best_model,
        analysis=best_res,
        breakdown=breakdown,
        notes=notes,
    )
