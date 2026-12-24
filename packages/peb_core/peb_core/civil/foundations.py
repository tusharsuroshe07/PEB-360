"""Preliminary RCC pedestal & isolated pad footing design (IS 456:2000 concept)."""

from __future__ import annotations

import math

from ..model.schema import (
    CodeCheckItem,
    ConnectionDesignResult,
    FoundationDesignResult,
    LoadCaseResult,
    ProjectModel,
)


def design_isolated_footing(
    model: ProjectModel,
    sls_cases: list[LoadCaseResult],
    uls_cases: list[LoadCaseResult],
    connections: ConnectionDesignResult | None,
    num_frames: int,
) -> FoundationDesignResult:
    """Size typical main-column RCC pedestal and isolated pad footing."""
    cfg = model.foundation_config

    # Service-level (SLS) reactions for bearing & stability
    sls_comp = 0.0
    sls_uplift = 0.0
    sls_shear = 0.0
    sls_mom = 0.0
    for lcr in sls_cases:
        for bn in ("N_BL", "N_BR"):
            r = lcr.reactions.get(bn)
            if not r:
                continue
            rx, ry, mz = r
            sls_comp = max(sls_comp, ry)
            sls_uplift = max(sls_uplift, -ry)
            sls_shear = max(sls_shear, abs(rx))
            sls_mom = max(sls_mom, abs(mz))

    # Factored (ULS) reactions for structural depth & rebar
    uls_comp = 0.0
    uls_uplift = 0.0
    for lcr in uls_cases:
        for bn in ("N_BL", "N_BR"):
            r = lcr.reactions.get(bn)
            if not r:
                continue
            uls_comp = max(uls_comp, r[1])
            uls_uplift = max(uls_uplift, -r[1])

    # Pedestal footprint = base plate + 100 mm cover edge all around
    bp_w = 400.0
    bp_l = 550.0
    if connections:
        base_j = next((j for j in connections.joints if j.joint_id == "J_BASE"), None)
        if base_j:
            bp_w = base_j.plate_width_mm
            bp_l = base_j.plate_height_mm
    ped_w = math.ceil((bp_w + 200.0) / 50.0) * 50.0
    ped_l = math.ceil((bp_l + 200.0) / 50.0) * 50.0

    # Iterative footing pad sizing for SBC bearing & uplift FOS >= 1.50
    f_l = 1800.0
    f_w = 1800.0
    f_t = 400.0
    df = cfg.foundation_depth_mm
    gamma_c = 25.0  # kN/m^3
    gamma_s = cfg.soil_unit_weight_kn_m3

    comp_kn = sls_comp / 1000.0
    uplift_kn = sls_uplift / 1000.0
    shear_kn = sls_shear / 1000.0
    mom_knm = sls_mom / 1000.0

    bearing_kpa = 0.0
    uplift_fos = 0.0
    sliding_fos = 0.0
    ped_h = max(600.0, df - f_t + 300.0)  # +300 mm above finished floor level

    for _ in range(30):
        area_m2 = (f_l * f_w) * 1e-6
        ped_area_m2 = (ped_w * ped_l) * 1e-6
        ped_h = max(600.0, df - f_t + 300.0)
        vol_pad = area_m2 * (f_t / 1000.0)
        vol_ped = ped_area_m2 * (ped_h / 1000.0)
        vol_soil = max(0.0, (area_m2 - ped_area_m2) * max(0.0, (df - f_t) / 1000.0))

        self_wt_kn = (vol_pad + vol_ped) * gamma_c + vol_soil * gamma_s
        tot_comp_kn = comp_kn + self_wt_kn
        # Eccentricity term from base moment + horizontal shear * depth df
        m_tot_knm = mom_knm + shear_kn * (df / 1000.0)
        bearing_kpa = (tot_comp_kn / area_m2) + (6.0 * m_tot_knm) / (area_m2 * (f_l / 1000.0))

        uplift_fos = self_wt_kn / max(uplift_kn, 1.0)
        mu_soil = 0.45
        sliding_fos = (mu_soil * max(1.0, self_wt_kn + 0.5 * comp_kn)) / max(shear_kn, 1.0)

        if bearing_kpa <= cfg.sbc_kpa and uplift_fos >= 1.50 and sliding_fos >= 1.50:
            break
        f_l += 200.0
        f_w += 200.0
        if f_l >= 2800.0 and f_t < 550.0:
            f_t += 50.0

    # Preliminary main rebar sizing + IS 456 One-Way & Punching Shear thickness verification
    area_m2 = (f_l * f_w) * 1e-6
    q_u_kpa = (uls_comp / 1000.0) / max(area_m2, 0.1)
    tau_c_allow = 0.36  # IS 456 Table 19 (M25, pt ≈ 0.25%)
    tau_p_allow = 0.25 * math.sqrt(cfg.concrete_fck_mpa)  # IS 456 Cl. 31.6.3.1 punching shear

    for _ in range(10):
        d_eff_mm = max(250.0, f_t - 65.0)
        # One-way shear at distance d from pedestal face
        proj_1w_mm = max(0.0, 0.5 * (f_l - ped_l) - d_eff_mm)
        v_u1_n = (q_u_kpa * 1e-3) * f_w * proj_1w_mm
        tau_1w = v_u1_n / max(f_w * d_eff_mm, 1.0)
        # Two-way punching shear at perimeter d/2 from pedestal face
        b_p = ped_w + d_eff_mm
        l_p = ped_l + d_eff_mm
        perim_p = 2.0 * (b_p + l_p)
        v_up_n = max(0.0, uls_comp - (q_u_kpa * 1e-3) * b_p * l_p)
        tau_p = v_up_n / max(perim_p * d_eff_mm, 1.0)
        if tau_1w <= tau_c_allow and tau_p <= tau_p_allow:
            break
        f_t += 50.0
        ped_h = max(600.0, df - f_t + 300.0)

    # Recompute final concrete & rebar estimates after shear thickness check
    ped_area_m2 = (ped_w * ped_l) * 1e-6
    vol_pad = area_m2 * (f_t / 1000.0)
    vol_ped = ped_area_m2 * (ped_h / 1000.0)
    conc_per_ftg = vol_pad + vol_ped

    proj_m = max(0.2, 0.5 * (f_l - ped_l) / 1000.0)
    m_u_knm_m = 0.5 * q_u_kpa * (proj_m ** 2)
    d_eff_mm = max(250.0, f_t - 65.0)
    ast_req = max(0.0012 * 1000.0 * f_t, (m_u_knm_m * 1e6) / max(0.87 * cfg.rebar_fy_mpa * 0.9 * d_eff_mm, 1e-6))
    spacing = min(200, max(100, int((113.0 / max(ast_req, 1.0)) * 1000.0 // 25 * 25)))
    rebar_spec = f"T12 @ {spacing} mm c/c both ways"

    # Rebar mass estimate (~65 kg/m³ pad + ~110 kg/m³ pedestal typical PEB)
    rebar_per_ftg = vol_pad * 68.0 + vol_ped * 115.0

    n_ftg = num_frames * 2
    total_conc = conc_per_ftg * n_ftg
    total_rebar = rebar_per_ftg * n_ftg

    bearing_rat = bearing_kpa / cfg.sbc_kpa
    uplift_rat = 1.50 / max(uplift_fos, 0.01) if uplift_kn > 1.0 else 0.0
    slide_rat = 1.50 / max(sliding_fos, 0.01) if shear_kn > 1.0 else 0.0

    checks = [
        CodeCheckItem(
            check_name="Soil Bearing Pressure",
            clause="IS 456 / Geotechnical SBC",
            demand=round(bearing_kpa, 1),
            capacity=round(cfg.sbc_kpa, 1),
            unit="kPa",
            ratio=round(bearing_rat, 4),
            status="PASS" if bearing_rat <= 1.0 else "FAIL",
            notes=f"Pad {f_l/1000:.2f}×{f_w/1000:.2f}×{f_t/1000:.2f} m at Df={df/1000:.2f} m",
        ),
        CodeCheckItem(
            check_name="Wind Uplift Stability",
            clause="IS 875 / FOS ≥ 1.50",
            demand=1.50,
            capacity=round(min(uplift_fos, 99.0), 2),
            unit="FOS",
            ratio=round(uplift_rat, 4),
            status="PASS" if uplift_fos >= 1.50 or uplift_kn <= 1.0 else "FAIL",
            notes=f"Service uplift={uplift_kn:.1f} kN resisted by pad + soil overburden",
        ),
        CodeCheckItem(
            check_name="Base Sliding Stability",
            clause="μ = 0.45 / FOS ≥ 1.50",
            demand=1.50,
            capacity=round(min(sliding_fos, 99.0), 2),
            unit="FOS",
            ratio=round(slide_rat, 4),
            status="PASS" if sliding_fos >= 1.50 or shear_kn <= 1.0 else "FAIL",
            notes=f"Service horizontal shear={shear_kn:.1f} kN (add tie beam if required)",
        ),
        CodeCheckItem(
            check_name="One-Way Shear",
            clause="IS 456 Cl. 34.2.4.1",
            demand=round(tau_1w, 3),
            capacity=round(tau_c_allow, 3),
            unit="MPa",
            ratio=round(tau_1w / max(tau_c_allow, 1e-6), 4),
            status="PASS" if tau_1w <= tau_c_allow else "FAIL",
            notes=f"Critical section at d={d_eff_mm:.0f} mm from pedestal face",
        ),
        CodeCheckItem(
            check_name="Punching Shear",
            clause="IS 456 Cl. 31.6.3.1",
            demand=round(tau_p, 3),
            capacity=round(tau_p_allow, 3),
            unit="MPa",
            ratio=round(tau_p / max(tau_p_allow, 1e-6), 4),
            status="PASS" if tau_p <= tau_p_allow else "FAIL",
            notes=f"Perimeter at d/2={d_eff_mm/2:.0f} mm from pedestal (M{cfg.concrete_fck_mpa:.0f})",
        ),
    ]

    overall_pass = all(c.status == "PASS" for c in checks)

    return FoundationDesignResult(
        status="PASS" if overall_pass else "FAIL",
        footing_length_mm=round(f_l, 0),
        footing_width_mm=round(f_w, 0),
        footing_thickness_mm=round(f_t, 0),
        pedestal_length_mm=round(ped_l, 0),
        pedestal_width_mm=round(ped_w, 0),
        pedestal_height_mm=round(ped_h, 0),
        foundation_depth_mm=round(df, 0),
        governing_compression_kn=round(comp_kn, 1),
        governing_uplift_kn=round(uplift_kn, 1),
        governing_shear_kn=round(shear_kn, 1),
        bearing_pressure_kpa=round(bearing_kpa, 1),
        allowable_sbc_kpa=round(cfg.sbc_kpa, 1),
        uplift_fos=round(min(uplift_fos, 99.0), 2),
        sliding_fos=round(min(sliding_fos, 99.0), 2),
        concrete_volume_per_footing_m3=round(conc_per_ftg, 2),
        total_concrete_m3=round(total_conc, 2),
        est_rebar_per_footing_kg=round(rebar_per_ftg, 1),
        total_rebar_kg=round(total_rebar, 1),
        main_rebar_spec=rebar_spec,
        num_main_footings=n_ftg,
        checks=checks,
    )
