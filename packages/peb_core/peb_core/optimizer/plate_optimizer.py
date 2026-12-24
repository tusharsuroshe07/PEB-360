"""Deterministic discrete plate-size optimizer for tapered PEB portal frames."""

from __future__ import annotations

from copy import deepcopy

from ..engine import analyze_model
from ..model.schema import (
    DEFAULT_FLANGE_WIDTHS_MM,
    DEFAULT_PLATE_THICKNESSES_MM,
    OptimizationIteration,
    OptimizationResult,
    ProjectModel,
)


def _next_up(val: float, catalog: list[float]) -> float | None:
    for c in catalog:
        if c > val + 1e-6:
            return c
    return None


def _next_down(val: float, catalog: list[float]) -> float | None:
    prev = None
    for c in catalog:
        if c < val - 1e-6:
            prev = c
        else:
            break
    return prev


def _member_group_for_role(role: str) -> str:
    if role in ("column_left", "column_right"):
        return "column"
    if role in ("rafter_left_haunch", "rafter_right_haunch"):
        return "rafter_haunch"
    if role in ("rafter_left_mid", "rafter_right_mid"):
        return "rafter_mid"
    return "interior_column"


def _apply_depth_continuity(model: ProjectModel) -> None:
    """Keep knee depth matching between column top & haunch start, and haunch end & mid rafter start."""
    knee = max(model.sections.column.d_end_mm, model.sections.rafter_haunch.d_start_mm)
    model.sections.column.d_end_mm = knee
    model.sections.rafter_haunch.d_start_mm = knee
    mid_j = max(model.sections.rafter_haunch.d_end_mm, model.sections.rafter_mid.d_start_mm)
    model.sections.rafter_haunch.d_end_mm = mid_j
    model.sections.rafter_mid.d_start_mm = mid_j


def optimize_model(
    model: ProjectModel,
    max_iterations: int = 35,
    plate_thicknesses: list[float] | None = None,
    flange_widths: list[float] | None = None,
) -> OptimizationResult:
    """Optimize tapered built-up plate dimensions to minimize primary frame weight.

    Strategy:
    1. Measure baseline weight and utilization.
    2. Phase A (Feasibility): If any member fails strength (``D/C > target``) or
       serviceability (``> 1.0``), upgrade the governing member's knee depth, flange
       thickness/width, or web thickness in small discrete steps.
    3. Phase B (Weight Reduction): Repeatedly test reducing thickness/width/depth on
       the lightest-utilized group and accept moves that stay feasible and lower weight.
    """
    t_cat = sorted(plate_thicknesses or DEFAULT_PLATE_THICKNESSES_MM)
    w_cat = sorted(flange_widths or DEFAULT_FLANGE_WIDTHS_MM)
    target = model.serviceability.target_strength_utilization

    working = deepcopy(model)
    baseline_res = analyze_model(working, compute_buckling=False, fast_mode=True)
    init_weight = baseline_res.bom.frame_weight_kg

    history: list[OptimizationIteration] = [
        OptimizationIteration(
            iteration=0,
            frame_weight_kg=init_weight,
            max_strength_ratio=baseline_res.max_strength_ratio,
            max_serviceability_ratio=baseline_res.max_serviceability_ratio,
            status=baseline_res.status,
            action="Baseline design",
        )
    ]

    best_model = deepcopy(working)
    best_res = baseline_res
    it = 0

    def is_feasible(res) -> bool:
        return res.max_strength_ratio <= target and res.max_serviceability_ratio <= 1.0

    # Phase A: drive into feasible region
    while not is_feasible(best_res) and it < max_iterations // 2 + 6:
        it += 1
        cand = deepcopy(best_model)

        # Find worst member group
        worst_ms = max(best_res.member_summaries, key=lambda m: m.max_ratio)
        grp = _member_group_for_role(worst_ms.role)
        if grp == "interior_column" and cand.sections.interior_column is None:
            break
        sec = getattr(cand.sections, grp)
        action = ""

        if best_res.max_serviceability_ratio > 1.0 and best_res.max_strength_ratio <= target:
            # Stiffen knee & column depth for sway/deflection
            cand.sections.column.d_end_mm = min(1800.0, cand.sections.column.d_end_mm + 100.0)
            cand.sections.rafter_haunch.d_start_mm = cand.sections.column.d_end_mm
            action = f"Serviceability: increased knee depth to {cand.sections.column.d_end_mm:.0f} mm"
        elif "Shear" in worst_ms.governing_check:
            nt = _next_up(sec.tw_mm, t_cat)
            if nt is not None and nt <= 16.0:
                sec.tw_mm = nt
                action = f"{grp}: tw -> {nt:.0f} mm (shear)"
            else:
                sec.d_end_mm = min(1800.0, sec.d_end_mm + 100.0)
                action = f"{grp}: d_end -> {sec.d_end_mm:.0f} mm (shear)"
        else:
            # Prefer bumping flange thickness, then depth, then flange width
            ntf = _next_up(sec.tf_top_mm, t_cat)
            if ntf is not None and ntf <= 20.0:
                sec.tf_top_mm = ntf
                sec.tf_bot_mm = ntf
                action = f"{grp}: tf -> {ntf:.0f} mm"
            else:
                nbf = _next_up(sec.bf_top_mm, w_cat)
                if nbf is not None:
                    sec.bf_top_mm = nbf
                    sec.bf_bot_mm = nbf
                    action = f"{grp}: bf -> {nbf:.0f} mm"
                elif sec.d_end_mm < 1800.0:
                    sec.d_end_mm = min(1800.0, sec.d_end_mm + 100.0)
                    action = f"{grp}: d_end -> {sec.d_end_mm:.0f} mm"
                else:
                    break

        _apply_depth_continuity(cand)
        cand_res = analyze_model(cand, compute_buckling=False, fast_mode=True)
        best_model = cand
        best_res = cand_res
        history.append(
            OptimizationIteration(
                iteration=it,
                frame_weight_kg=cand_res.bom.frame_weight_kg,
                max_strength_ratio=cand_res.max_strength_ratio,
                max_serviceability_ratio=cand_res.max_serviceability_ratio,
                status=cand_res.status,
                action=action,
            )
        )

    # Phase B: greedy down-sizing passes to minimize weight while staying feasible
    groups = ["rafter_mid", "rafter_haunch", "column"]
    if best_model.sections.interior_column is not None:
        groups.append("interior_column")

    improved = True
    while improved and it < max_iterations and is_feasible(best_res):
        improved = False
        best_cand = None
        best_cand_res = None
        best_cand_action = ""

        for grp in groups:
            sec_cur = getattr(best_model.sections, grp)
            trials: list[tuple[str, callable]] = []

            ntf = _next_down(sec_cur.tf_top_mm, t_cat)
            if ntf is not None and ntf >= 6.0:
                trials.append((f"{grp}: tf -> {ntf:.0f} mm", lambda s, v=ntf: (setattr(s, "tf_top_mm", v), setattr(s, "tf_bot_mm", v))))

            ntw = _next_down(sec_cur.tw_mm, t_cat)
            if ntw is not None and ntw >= 5.0:
                trials.append((f"{grp}: tw -> {ntw:.0f} mm", lambda s, v=ntw: setattr(s, "tw_mm", v)))

            nbf = _next_down(sec_cur.bf_top_mm, w_cat)
            if nbf is not None and nbf >= 150.0:
                trials.append((f"{grp}: bf -> {nbf:.0f} mm", lambda s, v=nbf: (setattr(s, "bf_top_mm", v), setattr(s, "bf_bot_mm", v))))

            if grp == "column" and sec_cur.d_end_mm >= 550.0:
                nd = sec_cur.d_end_mm - 50.0
                def _reduce_knee(m: ProjectModel, v=nd):
                    m.sections.column.d_end_mm = v
                    m.sections.rafter_haunch.d_start_mm = v
                trials.append((f"knee depth -> {nd:.0f} mm", _reduce_knee))

            if grp == "rafter_mid" and sec_cur.d_end_mm >= 350.0:
                nd = sec_cur.d_end_mm - 50.0
                trials.append((f"rafter_mid: d_end -> {nd:.0f} mm", lambda s, v=nd: setattr(s, "d_end_mm", v)))

            for action, mutator in trials:
                cand = deepcopy(best_model)
                if action.startswith("knee depth"):
                    mutator(cand)
                else:
                    mutator(getattr(cand.sections, grp))
                    _apply_depth_continuity(cand)

                cand_res = analyze_model(cand, compute_buckling=False, fast_mode=True)
                if is_feasible(cand_res) and cand_res.bom.frame_weight_kg < best_res.bom.frame_weight_kg - 0.1:
                    if best_cand_res is None or cand_res.bom.frame_weight_kg < best_cand_res.bom.frame_weight_kg:
                        best_cand = cand
                        best_cand_res = cand_res
                        best_cand_action = action

        if best_cand is not None and best_cand_res is not None:
            it += 1
            best_model = best_cand
            best_res = best_cand_res
            improved = True
            history.append(
                OptimizationIteration(
                    iteration=it,
                    frame_weight_kg=best_cand_res.bom.frame_weight_kg,
                    max_strength_ratio=best_cand_res.max_strength_ratio,
                    max_serviceability_ratio=best_cand_res.max_serviceability_ratio,
                    status=best_cand_res.status,
                    action=best_cand_action,
                )
            )

    # Final analysis with buckling eigenvalue factor enabled
    final_res = analyze_model(best_model, compute_buckling=True)
    opt_weight = final_res.bom.frame_weight_kg
    savings_kg = round(init_weight - opt_weight, 1)
    savings_pct = round((savings_kg / max(init_weight, 1e-6)) * 100.0, 2)

    return OptimizationResult(
        initial_frame_weight_kg=init_weight,
        optimized_frame_weight_kg=opt_weight,
        savings_kg=savings_kg,
        savings_percent=savings_pct,
        iterations_run=it,
        converged=is_feasible(final_res),
        optimized_model=best_model,
        analysis=final_res,
        history=history,
    )
