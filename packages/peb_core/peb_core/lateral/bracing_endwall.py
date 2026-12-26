"""3D longitudinal lateral stability system: roof/wall X-bracing, eave struts & wind columns."""

from __future__ import annotations

import math

from ..geometry.frame_builder import BuiltFrame
from ..model.schema import (
    BracingMember3D,
    CodeCheckItem,
    LateralSystemResult,
    ProjectModel,
    WindSummary,
)
from .tension_bracing_solver import solve_tension_only_bracing

# Standard round tension rod diameters (mm)
ROD_DIAMETERS_MM: list[int] = [12, 16, 20, 22, 25, 28, 32, 36]

# Eave strut tubular hollow section candidates (name, area_mm2, r_mm, wt_kg_m)
EAVE_STRUTS: list[tuple[str, float, float, float]] = [
    ("SHS 100x100x4.0", 1536.0, 39.0, 12.1),
    ("SHS 125x125x4.5", 2169.0, 49.0, 17.0),
    ("SHS 150x150x5.0", 2900.0, 59.0, 22.8),
    ("SHS 180x180x6.0", 4176.0, 71.0, 32.8),
    ("SHS 200x200x6.0", 4656.0, 79.0, 36.5),
]

# Wind column built-up/hot-rolled I-section candidates (name, z_mm3, wt_kg_m)
WIND_COL_SECTIONS: list[tuple[str, float, float]] = [
    ("ISMB 200", 223_500.0, 25.4),
    ("ISMB 250", 410_500.0, 37.3),
    ("ISMB 300", 573_600.0, 44.2),
    ("ISMB 350", 778_900.0, 52.4),
    ("ISMB 400", 1_022_900.0, 61.6),
    ("ISMB 450", 1_350_700.0, 72.4),
    ("ISMB 500", 1_808_700.0, 86.9),
]


def _pick_tension_rod(demand_n: float, fy_mpa: float, gm0: float) -> tuple[int, float, float]:
    """Select smallest tension rod satisfying gross yielding (or threaded net area 0.78*Ag)."""
    for dia in ROD_DIAMETERS_MM:
        a_net = 0.78 * math.pi * (dia ** 2) * 0.25
        cap_n = a_net * fy_mpa / gm0
        if cap_n >= demand_n:
            return dia, cap_n, demand_n / max(cap_n, 1e-6)
    dia = ROD_DIAMETERS_MM[-1]
    a_net = 0.78 * math.pi * (dia ** 2) * 0.25
    cap_n = a_net * fy_mpa / gm0
    return dia, cap_n, demand_n / max(cap_n, 1e-6)


def design_lateral_system(
    model: ProjectModel,
    frame: BuiltFrame,
    wind_summary: WindSummary,
) -> LateralSystemResult:
    """Size roof X-bracing, wall X-bracing, eave struts, and gable end-wall wind columns."""
    g = model.geometry
    cfg = model.bracing_config
    span = g.span_mm
    h_l = g.eave_height_left_mm
    h_r = g.eave_height_right_mm
    ridge_x = frame.ridge_x_mm
    ridge_y = frame.ridge_y_mm
    z_list = frame.frame_z_positions_mm
    n_bays = len(g.bay_spacings_mm)

    # Pick braced bay indices (first and last bays when >= 2, else bay 0 and middle)
    n_braced = min(cfg.num_braced_bays, n_bays)
    if n_braced == 1:
        braced_bays = [0]
    elif n_braced == 2:
        braced_bays = [0, n_bays - 1]
    else:
        step = max(1, (n_bays - 1) // (n_braced - 1))
        braced_bays = sorted({min(n_bays - 1, i * step) for i in range(n_braced)})
        if (n_bays - 1) not in braced_bays:
            braced_bays[-1] = n_bays - 1

    # Longitudinal wind force (90° wind normal to gable end wall)
    end_area_m2 = ((span * 0.5 * (h_l + h_r)) + 0.5 * span * (ridge_y - 0.5 * (h_l + h_r))) * 1e-6
    pd_kpa = wind_summary.pd_kpa
    # Factored longitudinal wind: 1.5 (IS800/EC3) or 1.0 (LRFD/ASD)
    lf = 1.5 if model.meta.load_code in ("IS800", "EC3") else 1.0
    net_cp = 1.0  # windward +0.7 + leeward -0.3
    f_long_kn = lf * pd_kpa * net_cp * end_area_m2

    # Force baseline & iterative tension-only 3D longitudinal bracing solve
    bay_len_typ = g.bay_spacings_mm[braced_bays[0]]
    wall_h_avg = 0.5 * (h_l + h_r)
    wall_diag_len = math.hypot(bay_len_typ, wall_h_avg)
    roof_half_slope = math.hypot(ridge_x, ridge_y - h_l)
    roof_diag_len = math.hypot(bay_len_typ, roof_half_slope * 0.5)

    gm0 = model.meta.steel_grade.gamma_m0
    e_mpa = model.meta.steel_grade.e_mpa

    def _rod_area(dia_mm: int) -> float:
        return math.pi * (dia_mm ** 2) * 0.25

    def _pick_eave_strut(comp_n: float) -> tuple[str, float, float, float]:
        picked = (EAVE_STRUTS[-1][0], EAVE_STRUTS[-1][1], EAVE_STRUTS[-1][3], 1.5)
        for name, area, r_mm, wt_m in EAVE_STRUTS:
            kl_r = bay_len_typ / r_mm
            fcc = (math.pi ** 2) * e_mpa / (kl_r ** 2)
            lam = math.sqrt(cfg.rod_fy_mpa / fcc)
            phi = 0.5 * (1.0 + 0.34 * (lam - 0.2) + lam * lam)
            chi = min(1.0, 1.0 / (phi + math.sqrt(max(phi * phi - lam * lam, 1e-12))))
            cap = chi * area * cfg.rod_fy_mpa / gm0
            rat = comp_n / max(cap, 1e-6)
            picked = (name, area, wt_m, rat)
            if rat <= 0.95:
                break
        return picked

    # Pass 1: solve with nominal rod/strut stiffness to obtain exact tension-only force distribution
    tb_pass1 = solve_tension_only_bracing(
        span_mm=span,
        h_left_mm=h_l,
        h_right_mm=h_r,
        ridge_x_mm=ridge_x,
        ridge_y_mm=ridge_y,
        z_positions_mm=z_list,
        braced_bays=braced_bays,
        total_long_wind_kn=f_long_kn,
        e_mpa=e_mpa,
        roof_rod_area_mm2=_rod_area(20),
        wall_rod_area_mm2=_rod_area(22),
        eave_strut_area_mm2=EAVE_STRUTS[2][1],
    )

    t_roof_n = max(tb_pass1.max_roof_tension_n, 1e-3)
    t_wall_n = max(tb_pass1.max_wall_tension_n, 1e-3)
    eave_comp_n = max(tb_pass1.max_eave_compression_n, 0.25 * f_long_kn * 1000.0)

    roof_dia, roof_cap_n, roof_rat = _pick_tension_rod(t_roof_n, cfg.rod_fy_mpa, gm0)
    wall_dia, wall_cap_n, wall_rat = _pick_tension_rod(t_wall_n, cfg.rod_fy_mpa, gm0)
    eave_name, eave_area_mm2, eave_wt_m, eave_rat = _pick_eave_strut(eave_comp_n)

    # Pass 2: re-solve with final selected member areas for exact stiffness, drift & equilibrium
    tb_final = solve_tension_only_bracing(
        span_mm=span,
        h_left_mm=h_l,
        h_right_mm=h_r,
        ridge_x_mm=ridge_x,
        ridge_y_mm=ridge_y,
        z_positions_mm=z_list,
        braced_bays=braced_bays,
        total_long_wind_kn=f_long_kn,
        e_mpa=e_mpa,
        roof_rod_area_mm2=_rod_area(roof_dia),
        wall_rod_area_mm2=_rod_area(wall_dia),
        eave_strut_area_mm2=eave_area_mm2,
    )
    t_roof_n = max(tb_final.max_roof_tension_n, 0.0)
    t_wall_n = max(tb_final.max_wall_tension_n, 0.0)
    eave_comp_n = max(tb_final.max_eave_compression_n, 0.0)
    roof_rat = t_roof_n / max(roof_cap_n, 1e-6)
    wall_rat = t_wall_n / max(wall_cap_n, 1e-6)
    eave_name, _, eave_wt_m, eave_rat = _pick_eave_strut(max(eave_comp_n, 1e-3))

    # Gable end-wall wind columns (simply supported between floor & roof rafter)
    n_wc = cfg.num_wind_columns
    wc_spacing_m = (span / (n_wc + 1)) / 1000.0
    w_wc_n_mm = lf * pd_kpa * 0.9 * 1e-3 * (wc_spacing_m * 1000.0)
    wc_h = 0.5 * (h_l + ridge_y)
    m_wc_nmm = w_wc_n_mm * (wc_h ** 2) / 8.0
    wc_fy = model.meta.steel_grade.fy_mpa
    wc_name, wc_wt_m, wc_rat = WIND_COL_SECTIONS[-1][0], WIND_COL_SECTIONS[-1][2], 1.5
    for name, z_mm3, wt_m in WIND_COL_SECTIONS:
        cap_m = z_mm3 * wc_fy / gm0
        rat = m_wc_nmm / max(cap_m, 1e-6)
        wc_name, wc_wt_m, wc_rat = name, wt_m, rat
        if rat <= 0.95:
            break

    # Build 3D line geometry for Three.js viewport rendering (with live active/slack tension-only states!)
    members_3d: list[BracingMember3D] = []
    for am in tb_final.members:
        if am.kind not in ("roof_x_brace", "wall_x_brace"):
            continue
        f_pos_kn = tb_final.pos_z.member_forces_n.get(am.id, 0.0) / 1000.0
        f_neg_kn = tb_final.neg_z.member_forces_n.get(am.id, 0.0) / 1000.0
        st_pos = tb_final.pos_z.member_states.get(am.id, "info")
        st_neg = tb_final.neg_z.member_states.get(am.id, "info")
        cap_kn = (roof_cap_n if am.kind == "roof_x_brace" else wall_cap_n) / 1000.0
        peak_kn = max(abs(f_pos_kn) if st_pos == "active" else 0.0, abs(f_neg_kn) if st_neg == "active" else 0.0)
        members_3d.append(
            BracingMember3D(
                kind=am.kind,
                start=list(am.start_mm),
                end=list(am.end_mm),
                tension_only=True,
                state=st_pos,
                state_neg_z=st_neg,
                axial_kn=round(f_pos_kn, 2),
                axial_neg_z_kn=round(f_neg_kn, 2),
                dc_ratio=round(peak_kn / max(cap_kn, 1e-6), 4),
                bay_index=am.bay_index,
                label=am.label,
            )
        )

    # Gable end-wall wind columns (both ends: z = 0 and z = z_max)
    total_wc_len_m = 0.0
    for z_end in (0.0, z_list[-1]):
        for i in range(1, n_wc + 1):
            wx = span * (i / (n_wc + 1))
            if wx <= ridge_x:
                wy = h_l + (ridge_y - h_l) * (wx / ridge_x)
            else:
                wy = h_r + (ridge_y - h_r) * ((span - wx) / (span - ridge_x))
            members_3d.append(
                BracingMember3D(
                    kind="wind_column",
                    start=[wx, 0.0, z_end],
                    end=[wx, wy, z_end],
                    label=f"Wind Col ({'Front' if z_end == 0.0 else 'Rear'})",
                    dc_ratio=round(wc_rat, 4),
                )
            )
            total_wc_len_m += wy / 1000.0

    # Eave strut steel (2 sides along total building length)
    eave_total_len_m = 2.0 * (z_list[-1] / 1000.0)
    roof_rod_kg_m = math.pi * ((roof_dia / 1000.0) ** 2) * 0.25 * 7850.0
    wall_rod_kg_m = math.pi * ((wall_dia / 1000.0) ** 2) * 0.25 * 7850.0
    total_lateral_kg = (
        len(braced_bays) * 4.0 * (roof_diag_len / 1000.0) * roof_rod_kg_m
        + len(braced_bays) * 4.0 * (wall_diag_len / 1000.0) * wall_rod_kg_m
        + eave_total_len_m * eave_wt_m
        + total_wc_len_m * wc_wt_m
    )

    checks = [
        CodeCheckItem(
            check_name="Roof X-Bracing Rod",
            clause="IS 800 Cl. 6.2 / Tension Rod",
            demand=round(t_roof_n / 1000.0, 2),
            capacity=round(roof_cap_n / 1000.0, 2),
            unit="kN",
            ratio=round(roof_rat, 4),
            status="PASS" if roof_rat <= 1.0 else "FAIL",
            notes=f"Ø{roof_dia} mm rod in {len(braced_bays)} braced bay(s)",
        ),
        CodeCheckItem(
            check_name="Wall X-Bracing Rod",
            clause="IS 800 Cl. 6.2 / Tension Rod",
            demand=round(t_wall_n / 1000.0, 2),
            capacity=round(wall_cap_n / 1000.0, 2),
            unit="kN",
            ratio=round(wall_rat, 4),
            status="PASS" if wall_rat <= 1.0 else "FAIL",
            notes=f"Ø{wall_dia} mm rod (side-wall X-brace; use portal frame if door bay)",
        ),
        CodeCheckItem(
            check_name="Eave / Drag Strut",
            clause="IS 800 Cl. 7.1.2 (Compression)",
            demand=round(eave_comp_n / 1000.0, 2),
            capacity=round(eave_comp_n / max(eave_rat, 1e-6) / 1000.0, 2),
            unit="kN",
            ratio=round(eave_rat, 4),
            status="PASS" if eave_rat <= 1.0 else "FAIL",
            notes=f"{eave_name} continuous along both eaves",
        ),
        CodeCheckItem(
            check_name="Gable Wind Columns",
            clause="IS 800 Cl. 8.2 (Flexure)",
            demand=round(m_wc_nmm / 1e6, 2),
            capacity=round(m_wc_nmm / max(wc_rat, 1e-6) / 1e6, 2),
            unit="kN·m",
            ratio=round(wc_rat, 4),
            status="PASS" if wc_rat <= 1.0 else "FAIL",
            notes=f"{n_wc}× {wc_name} per end wall (spacing {wc_spacing_m:.2f} m)",
        ),
    ]

    overall_pass = all(c.status == "PASS" for c in checks)

    return LateralSystemResult(
        status="PASS" if overall_pass else "FAIL",
        longitudinal_wind_force_kn=round(f_long_kn, 2),
        braced_bay_indices=braced_bays,
        roof_brace_rod_dia_mm=roof_dia,
        roof_brace_demand_kn=round(t_roof_n / 1000.0, 2),
        roof_brace_capacity_kn=round(roof_cap_n / 1000.0, 2),
        roof_brace_ratio=round(roof_rat, 4),
        wall_brace_rod_dia_mm=wall_dia,
        wall_brace_demand_kn=round(t_wall_n / 1000.0, 2),
        wall_brace_capacity_kn=round(wall_cap_n / 1000.0, 2),
        wall_brace_ratio=round(wall_rat, 4),
        eave_strut_profile=eave_name,
        eave_strut_ratio=round(eave_rat, 4),
        wind_column_count_per_end=n_wc,
        wind_column_profile=wc_name,
        wind_column_ratio=round(wc_rat, 4),
        total_lateral_steel_kg=round(total_lateral_kg, 1),
        tension_only_solver=True,
        iterations_pos_z=tb_final.pos_z.iterations,
        iterations_neg_z=tb_final.neg_z.iterations,
        converged=bool(tb_final.pos_z.converged and tb_final.neg_z.converged),
        active_rod_count=tb_final.active_rod_count_pos_z,
        slack_rod_count=tb_final.slack_rod_count_pos_z,
        max_bracing_drift_z_mm=round(max(tb_final.pos_z.max_abs_disp_mm, tb_final.neg_z.max_abs_disp_mm), 3),
        base_shear_equilibrium_err_kn=round(max(tb_final.pos_z.equilibrium_err_kn, tb_final.neg_z.equilibrium_err_kn), 6),
        solver_notes=tb_final.notes,
        members_3d=members_3d,
        checks=checks,
    )
