"""Bolted moment end-plate, weld, stiffener, base-plate & anchor-bolt design module.

Design basis
------------
- Primary reference: ``IS 800:2007`` Cl. 7.4 (base plates), Cl. 10.3 (bolts),
  Cl. 10.3.6 (combined tension + shear), Cl. 10.5.7 (fillet welds), and
  standard extended end-plate T-stub yield-line thickness formulas.
- Also adapts resistance/partial-safety factors when ``AISC`` / ``EC3`` / ``3ECP`` /
  ``NSCP`` / ``BNBC`` is active (clearly cited in each ``CodeCheckItem``).
"""

from __future__ import annotations

import math
from typing import Literal

from ..model.schema import (
    CodeCheckItem,
    ConnectionDesignConfig,
    ConnectionDesignResult,
    ConnectionJointResult,
    LoadCaseResult,
    MemberDefinition,
    ProjectModel,
    SubElement,
)

# Standard metric bolt catalog (IS 1367 / ISO 4014) -> tensile stress area Asb (mm^2)
BOLT_STRESS_AREA_MM2: dict[int, float] = {
    16: 157.0,
    20: 245.0,
    24: 353.0,
    27: 459.0,
    30: 561.0,
    36: 817.0,
}

# Bolt grade -> (fub MPa, fyb MPa)
BOLT_GRADES: dict[str, tuple[float, float]] = {
    "4.6": (400.0, 240.0),
    "5.6": (500.0, 300.0),
    "8.8": (800.0, 640.0),
    "10.9": (1000.0, 900.0),
    "A325": (830.0, 635.0),
    "A490": (1040.0, 940.0),
}

PLATE_THICKNESS_STOCK_MM: list[float] = [10.0, 12.0, 14.0, 16.0, 20.0, 25.0, 32.0, 40.0, 50.0]


def _pick_plate_thickness(req_mm: float) -> float:
    for t in PLATE_THICKNESS_STOCK_MM:
        if t >= req_mm:
            return t
    return PLATE_THICKNESS_STOCK_MM[-1]


def _code_factors(primary_code: str, ec3_national_annex: str = "EU") -> tuple[float, float, float, str]:
    """Return (bolt_gamma_or_inv_phi, weld_gamma_or_inv_phi, plate_gamma_or_inv_phi, label)."""
    c = primary_code.upper()
    if c == "IS800":
        return 1.25, 1.25, 1.10, "IS 800:2007 Cl. 10.3/10.5 & Cl. 7.4"
    if c in ("AISC", "NSCP", "BNBC"):
        return 1.0 / 0.75, 1.0 / 0.75, 1.0 / 0.90, f"{c} (LRFD φb=0.75, φw=0.75, φp=0.90)"
    if c == "EC3":
        from ..loads.regional_codes import get_ec3_annex

        na = get_ec3_annex(ec3_national_annex)
        return na.gamma_m2, na.gamma_m2, na.gamma_m0, f"EN 1993-1-8 {na.id} NA (γM2={na.gamma_m2:.2f}, γM0={na.gamma_m0:.2f})"
    # 3ECP ASD conservative factor
    return 1.80, 1.80, 1.50, "3ECP (ASD conservative factor)"


def _design_moment_end_plate(
    joint_id: str,
    joint_type: Literal["knee_end_plate", "splice_end_plate", "ridge_end_plate"],
    label: str,
    node_id: str,
    member_depth_mm: float,
    flange_width_mm: float,
    flange_thk_mm: float,
    web_thk_mm: float,
    m_max_nmm: float,
    v_max_n: float,
    n_max_n: float,
    gov_combo: str,
    cfg: ConnectionDesignConfig,
    primary_code: str,
) -> ConnectionJointResult:
    """Auto-size a bolted extended moment end-plate connection with fillet welds."""
    gm_bolt, gm_weld, gm_plate, clause_base = _code_factors(primary_code)
    fub, fyb = BOLT_GRADES[cfg.bolt_grade]

    # Bolt design capacities per single bolt (shear through threaded shank & tension)
    # IS 800 Cl. 10.3.3 & 10.3.5: Vdsb = fub * Asb / (sqrt(3) * gm_b); Tdb = min(0.9*fub*Asb, fyb*Asb*gm_b/gm_0) / gm_b
    plate_w = max(200.0, math.ceil((flange_width_mm + 40.0) / 10.0) * 10.0)
    gauge = min(plate_w - 80.0, max(90.0, math.ceil((flange_width_mm * 0.55) / 10.0) * 10.0))
    pitch = 80.0
    ext = 95.0  # extension beyond outer flange face for outer bolt row
    plate_h = member_depth_mm + 2.0 * ext

    # Effective lever arm from compression flange centerline to tension bolt group
    d_eff = max(200.0, member_depth_mm - flange_thk_mm)

    # Prefer standard PEB bolt diameters (M20, M24 first) and add rows before jumping to oversized bolts
    selected = None
    best_fallback = None
    for dia in (20, 24, 27, 30, 36):
        asb = BOLT_STRESS_AREA_MM2[dia]
        v_dsb = (fub * asb) / (math.sqrt(3.0) * gm_bolt)
        t_db = min(0.90 * fub * asb, fyb * asb * (gm_bolt / gm_plate)) / gm_bolt
        for n_bolts in (4, 6, 8, 10, 12, 14, 16):
            n_rows_total = n_bolts // 2
            # Tension-side bolts share tension force (for extended 8+ bolt end-plates, 4–6 bolts on tension side)
            n_tens_bolts = max(2, min(8, n_bolts - 2 if n_bolts >= 6 else 2))

            t_total = (abs(m_max_nmm) / d_eff) + max(0.0, n_max_n) * 0.5
            t_per_bolt = t_total / n_tens_bolts
            v_per_bolt = abs(v_max_n) / n_bolts

            t_rat = t_per_bolt / max(t_db, 1e-6)
            v_rat = v_per_bolt / max(v_dsb, 1e-6)
            comb_rat = math.sqrt(v_rat ** 2 + t_rat ** 2)
            if best_fallback is None or comb_rat < best_fallback[0]:
                best_fallback = (comb_rat, dia, n_bolts, n_rows_total, t_per_bolt, t_db, v_per_bolt, v_dsb, t_total, t_rat, v_rat)
            if comb_rat <= 0.92:
                selected = (comb_rat, dia, n_bolts, n_rows_total, t_per_bolt, t_db, v_per_bolt, v_dsb, t_total, t_rat, v_rat)
                break
        if selected is not None:
            break

    comb_rat, dia, n_bolts, n_rows_total, t_per_bolt, t_db, v_per_bolt, v_dsb, t_total, t_rat, v_rat = (
        selected if selected is not None else best_fallback  # type: ignore[misc]
    )

    # End-plate bending thickness (stiffened extended end-plate T-stub per bolt row)
    # Each tension row carries 2 * t_per_bolt across full plate width with double-curvature bending
    e_arm = max(35.0, 0.5 * (gauge - web_thk_mm))
    b_eff_stub = max(160.0, plate_w)
    m_plate_nmm = (2.0 * t_per_bolt) * (e_arm * 0.50)
    req_tp = math.sqrt((4.0 * m_plate_nmm * gm_plate) / max(b_eff_stub * cfg.plate_fy_mpa, 1e-6))
    plate_t = _pick_plate_thickness(max(12.0, req_tp))
    m_plate_cap = (b_eff_stub * (plate_t ** 2) * cfg.plate_fy_mpa) / (4.0 * gm_plate)
    plate_rat = m_plate_nmm / max(m_plate_cap, 1e-6)

    # Fillet weld sizing (double-sided flange & web welds, throat = 0.7 * leg)
    # Force per mm in tension flange: T_flange / (2 * (bf - tw/2))
    fwd_n_per_mm2 = cfg.weld_fu_mpa / (math.sqrt(3.0) * gm_weld)
    f_flange = abs(m_max_nmm) / max(d_eff, 1.0)
    l_fl_weld = max(100.0, 2.0 * flange_width_mm - web_thk_mm)
    req_s_fl = f_flange / max(0.7 * fwd_n_per_mm2 * l_fl_weld, 1e-6)
    fl_weld = float(max(6, math.ceil(req_s_fl)))
    if fl_weld % 2 != 0:
        fl_weld += 1
    cap_fl_weld = 0.7 * fl_weld * fwd_n_per_mm2 * l_fl_weld
    fl_weld_rat = f_flange / max(cap_fl_weld, 1e-6)

    l_web_weld = max(150.0, 2.0 * (member_depth_mm - 2.0 * flange_thk_mm))
    req_s_web = abs(v_max_n) / max(0.7 * fwd_n_per_mm2 * l_web_weld, 1e-6)
    web_weld = float(max(5, math.ceil(req_s_web)))
    cap_web_weld = 0.7 * web_weld * fwd_n_per_mm2 * l_web_weld
    web_weld_rat = abs(v_max_n) / max(cap_web_weld, 1e-6)

    # Knee / heavy moment continuity stiffener flag + Panel-Zone Web Shear + T-Stub Bolt Prying Check
    requires_stiffener = (joint_type == "knee_end_plate") or (f_flange > 180_000.0)
    # Thickness-dependent prying allowance (AISC DG4 / T-stub ratio: thicker plate reduces prying)
    prying_frac = max(0.05, min(0.28, 0.22 * (16.0 / max(plate_t, 12.0)) ** 1.5))
    prying_kn = (t_per_bolt * prying_frac) / 1000.0
    t_with_prying = (t_per_bolt / 1000.0) + prying_kn
    prying_rat = t_with_prying / max(t_db / 1000.0, 1e-6)

    # Bolt hole bearing / edge tear-out on end-plate (IS 800 Cl. 10.3.4 / AISC J3.10)
    hole_dia = dia + 2.0
    edge_dist = max(35.0, 1.5 * dia)
    plate_fu = max(410.0, cfg.plate_fy_mpa * 1.4)
    v_dpb = min(2.5 * 0.5 * edge_dist * plate_t * plate_fu, 2.5 * dia * plate_t * plate_fu) / gm_bolt
    bearing_rat = v_per_bolt / max(v_dpb, 1e-6)

    checks = [
        CodeCheckItem(
            check_name="Bolt Tension",
            clause=f"{clause_base} (Tension)",
            demand=round(t_per_bolt / 1000.0, 2),
            capacity=round(t_db / 1000.0, 2),
            unit="kN/bolt",
            ratio=round(t_rat, 4),
            status="PASS" if t_rat <= 1.0 else "FAIL",
            notes=f"{n_bolts} × M{dia} Gr.{cfg.bolt_grade} ({n_rows_total} rows × 2 cols)",
        ),
        CodeCheckItem(
            check_name="Bolt Prying Action",
            clause="AISC DG4 / T-Stub Prying",
            demand=round(t_with_prying, 2),
            capacity=round(t_db / 1000.0, 2),
            unit="kN/bolt",
            ratio=round(prying_rat, 4),
            status="PASS" if prying_rat <= 1.0 else "WARN",
            notes=f"Est. prying force +{prying_kn:.1f} kN/bolt ({prying_frac * 100:.0f}%, t_p={plate_t:.0f} mm)",
        ),
        CodeCheckItem(
            check_name="Plate Bearing / Tear-Out",
            clause=f"{clause_base} (Bearing)",
            demand=round(v_per_bolt / 1000.0, 2),
            capacity=round(v_dpb / 1000.0, 2),
            unit="kN/bolt",
            ratio=round(bearing_rat, 4),
            status="PASS" if bearing_rat <= 1.0 else "FAIL",
            notes=f"End-plate t_p={plate_t:.0f} mm, hole={hole_dia:.0f} mm, e={edge_dist:.0f} mm",
        ),
        CodeCheckItem(
            check_name="Bolt Shear",
            clause=f"{clause_base} (Shear)",
            demand=round(v_per_bolt / 1000.0, 2),
            capacity=round(v_dsb / 1000.0, 2),
            unit="kN/bolt",
            ratio=round(v_rat, 4),
            status="PASS" if v_rat <= 1.0 else "FAIL",
            notes="Threads in shear plane (conservative)",
        ),
        CodeCheckItem(
            check_name="Bolt Combined T+V",
            clause=f"{clause_base} (Interaction)",
            demand=round(comb_rat, 4),
            capacity=1.0,
            unit="D/C",
            ratio=round(comb_rat, 4),
            status="PASS" if comb_rat <= 1.0 else "FAIL",
            notes="Combined tension + shear interaction check",
        ),
        CodeCheckItem(
            check_name="End-Plate Bending",
            clause="T-Stub Yield Line (fy plate)",
            demand=round(m_plate_nmm / 1e6, 2),
            capacity=round(m_plate_cap / 1e6, 2),
            unit="kN·m",
            ratio=round(plate_rat, 4),
            status="PASS" if plate_rat <= 1.0 else "FAIL",
            notes=f"Plate {plate_w:.0f}×{plate_h:.0f}×{plate_t:.0f} mm (fy={cfg.plate_fy_mpa:.0f} MPa)",
        ),
        CodeCheckItem(
            check_name="Flange Fillet Weld",
            clause=f"{clause_base} (Weld)",
            demand=round(f_flange / 1000.0, 1),
            capacity=round(cap_fl_weld / 1000.0, 1),
            unit="kN",
            ratio=round(fl_weld_rat, 4),
            status="PASS" if fl_weld_rat <= 1.0 else "FAIL",
            notes=f"{fl_weld:.0f} mm double-sided fillet weld (fu={cfg.weld_fu_mpa:.0f} MPa)",
        ),
        CodeCheckItem(
            check_name="Web Fillet Weld",
            clause=f"{clause_base} (Weld)",
            demand=round(abs(v_max_n) / 1000.0, 1),
            capacity=round(cap_web_weld / 1000.0, 1),
            unit="kN",
            ratio=round(web_weld_rat, 4),
            status="PASS" if web_weld_rat <= 1.0 else "FAIL",
            notes=f"{web_weld:.0f} mm double-sided fillet weld",
        ),
    ]

    if joint_type == "knee_end_plate":
        # Knee Panel-Zone Web Shear Check (IS 800 / AISC J10.6)
        pz_cap_n = 0.6 * cfg.plate_fy_mpa * member_depth_mm * web_thk_mm / gm_plate
        pz_dem_n = max(0.0, f_flange - abs(v_max_n))
        pz_rat = pz_dem_n / max(pz_cap_n, 1e-6)
        checks.append(
            CodeCheckItem(
                check_name="Knee Panel-Zone Shear",
                clause=f"{clause_base} (Panel Zone)",
                demand=round(pz_dem_n / 1000.0, 1),
                capacity=round(pz_cap_n / 1000.0, 1),
                unit="kN",
                ratio=round(pz_rat, 4),
                status="PASS" if pz_rat <= 1.0 else "WARN",
                notes="Add diagonal web doubler/stiffener plate if D/C > 1.0",
            )
        )

    max_rat = max(c.ratio for c in checks)
    # Connection pair steel mass (2 mating end plates + optional stiffener allowance)
    pair_vol_m3 = 2.0 * (plate_w * plate_h * plate_t) * 1e-9
    stiff_kg = 18.0 if requires_stiffener else 0.0
    est_wt = pair_vol_m3 * 7850.0 + stiff_kg

    return ConnectionJointResult(
        joint_id=joint_id,
        joint_type=joint_type,
        label=label,
        node_id=node_id,
        governing_combo=gov_combo,
        status="PASS" if max_rat <= 1.0 else "FAIL",
        max_ratio=round(max_rat, 4),
        moment_knm=round(m_max_nmm / 1e6, 2),
        shear_kn=round(v_max_n / 1000.0, 2),
        axial_kn=round(n_max_n / 1000.0, 2),
        plate_width_mm=plate_w,
        plate_height_mm=round(plate_h, 0),
        plate_thickness_mm=plate_t,
        bolt_diameter_mm=dia,
        bolt_grade=cfg.bolt_grade,
        bolt_count=n_bolts,
        bolt_rows=n_rows_total,
        bolt_cols=2,
        gauge_mm=gauge,
        pitch_mm=pitch,
        flange_weld_mm=fl_weld,
        web_weld_mm=web_weld,
        requires_stiffener=requires_stiffener,
        est_steel_weight_kg=round(est_wt, 1),
        checks=checks,
    )


def _design_base_plate(
    joint_id: str,
    label: str,
    node_id: str,
    col_depth_mm: float,
    col_bf_mm: float,
    comp_n: float,
    uplift_n: float,
    shear_n: float,
    moment_nmm: float,
    is_fixed: bool,
    gov_combo: str,
    cfg: ConnectionDesignConfig,
    primary_code: str,
) -> ConnectionJointResult:
    """Design a pinned or fixed column base plate & anchor bolts."""
    gm_bolt, _, gm_plate, clause_base = _code_factors(primary_code)
    fub_a, fyb_a = BOLT_GRADES[cfg.anchor_grade]

    # Bearing strength of concrete: IS 456 / IS 800 Cl. 7.4 -> 0.45 * fck (or ~0.65*0.85*fck ACI/AISC)
    fp_allow = 0.45 * cfg.concrete_fck_mpa if primary_code == "IS800" else 0.55 * cfg.concrete_fck_mpa

    # Base plate dimensions (clear overhang >= 75 mm each side for anchor bolts)
    b_plate = math.ceil((col_bf_mm + 160.0) / 25.0) * 25.0
    n_plate = math.ceil((col_depth_mm + 180.0) / 25.0) * 25.0

    # Increase length if fixed base moment or heavy bearing demands larger area
    req_area = max(comp_n, 1.0) / fp_allow
    while b_plate * n_plate < req_area * 1.1:
        n_plate += 50.0
        b_plate += 25.0

    # Peak bearing stress (with linear eccentricity allowance if fixed base)
    ecc_term = (6.0 * abs(moment_nmm)) / max(b_plate * (n_plate ** 2), 1.0) if is_fixed else 0.0
    bearing_stress = (max(0.0, comp_n) / (b_plate * n_plate)) + ecc_term
    bearing_rat = bearing_stress / max(fp_allow, 1e-6)

    # Plate bending thickness per IS 800 Cl. 7.4.3.1: ts = sqrt(2.5 * w * (a^2 - 0.3*b^2) * gm0 / fy)
    a_proj = max(40.0, 0.5 * (n_plate - col_depth_mm))
    b_proj = max(40.0, 0.5 * (b_plate - col_bf_mm))
    a_max, b_min = max(a_proj, b_proj), min(a_proj, b_proj)
    req_tp = math.sqrt(max(0.0, 2.5 * bearing_stress * (a_max ** 2 - 0.3 * (b_min ** 2)) * gm_plate) / cfg.plate_fy_mpa)
    plate_t = _pick_plate_thickness(max(16.0, req_tp))
    # Actual thickness utilization
    tp_rat = (req_tp / plate_t) ** 2

    # Anchor bolts (4 bolts for pinned, 6 bolts for fixed)
    n_anchors = 6 if is_fixed else 4
    n_tens_anchors = n_anchors // 2
    lever = max(200.0, n_plate - 100.0)
    t_total = max(0.0, uplift_n) * (n_tens_anchors / n_anchors) + (abs(moment_nmm) / lever if is_fixed else 0.0)
    t_per_anchor = t_total / n_tens_anchors
    v_per_anchor = abs(shear_n) / n_anchors

    sel_anchor = None
    best_a = None
    for dia in (16, 20, 24, 27, 30, 36):
        asb = BOLT_STRESS_AREA_MM2[dia]
        t_cap = min(0.90 * fub_a * asb, fyb_a * asb * (gm_bolt / gm_plate)) / gm_bolt
        v_cap = (fub_a * asb) / (math.sqrt(3.0) * gm_bolt)
        t_r = t_per_anchor / max(t_cap, 1e-6)
        v_r = v_per_anchor / max(v_cap, 1e-6)
        c_r = math.sqrt(t_r ** 2 + v_r ** 2)
        if best_a is None or c_r < best_a[0]:
            best_a = (c_r, dia, t_cap, v_cap, t_r, v_r)
        if c_r <= 0.95:
            sel_anchor = (c_r, dia, t_cap, v_cap, t_r, v_r)
            break

    comb_a, a_dia, t_cap_a, v_cap_a, t_r_a, v_r_a = sel_anchor if sel_anchor is not None else best_a  # type: ignore[misc]

    # Required anchor embedment length in concrete (bond stress ~ 1.4 MPa scaled by sqrt(fck/25))
    tau_bd = 1.4 * math.sqrt(cfg.concrete_fck_mpa / 25.0)
    ld_req = max(20.0 * a_dia, t_per_anchor / max(math.pi * a_dia * tau_bd, 1e-6))
    embed_mm = float(math.ceil(max(400.0, ld_req) / 50.0) * 50.0)

    # Concrete Tension Breakout Cone (ACI 318-19 Cl. 17.6.2 / EN 1992-4 simplified group check)
    # Nb = k_c * sqrt(f'c) * h_ef^1.5 (k_c = 10 for cast-in headed/J-bolts, SI units N, mm, MPa)
    # Single-anchor effective cone scaled conservatively by group factor for edge/spacing effects
    fc_cyl = 0.80 * cfg.concrete_fck_mpa  # convert cube fck -> cylinder f'c
    n_b_single_n = 10.0 * math.sqrt(max(fc_cyl, 10.0)) * (embed_mm ** 1.5)
    phi_cb = 0.70 if primary_code in ("AISC", "NSCP", "BNBC") else 1.0 / 1.50
    psi_group = 0.85  # conservative spacing/edge reduction for typical pedestal
    n_cbg_n = phi_cb * psi_group * n_b_single_n
    t_group_n = max(0.0, t_total)
    cb_rat = t_group_n / max(n_cbg_n, 1e-6)

    # Concrete Anchor Shear Pryout (ACI 318-19 Cl. 17.7.3: Vcp = k_cp * Ncb, k_cp = 2.0 for h_ef >= 65 mm)
    k_cp = 2.0 if embed_mm >= 65.0 else 1.0
    v_cp_n = phi_cb * k_cp * n_b_single_n
    pryout_rat = abs(shear_n) / max(v_cp_n, 1e-6)

    # Recommend shear key / lug when horizontal base shear exceeds 60 kN
    requires_shear_key = abs(shear_n) > 60_000.0

    checks = [
        CodeCheckItem(
            check_name="Concrete Bearing",
            clause=f"IS 456 / {clause_base}",
            demand=round(bearing_stress, 2),
            capacity=round(fp_allow, 2),
            unit="MPa",
            ratio=round(bearing_rat, 4),
            status="PASS" if bearing_rat <= 1.0 else "FAIL",
            notes=f"Base plate {b_plate:.0f}×{n_plate:.0f} mm on M{cfg.concrete_fck_mpa:.0f} pedestal",
        ),
        CodeCheckItem(
            check_name="Base Plate Bending",
            clause="IS 800:2007 Cl. 7.4.3.1",
            demand=round(req_tp, 1),
            capacity=round(plate_t, 1),
            unit="mm",
            ratio=round(tp_rat, 4),
            status="PASS" if tp_rat <= 1.0 else "FAIL",
            notes=f"Provided t_p={plate_t:.0f} mm (fy={cfg.plate_fy_mpa:.0f} MPa)",
        ),
        CodeCheckItem(
            check_name="Anchor Bolt Tension",
            clause=f"{clause_base} (Anchors)",
            demand=round(t_per_anchor / 1000.0, 2),
            capacity=round(t_cap_a / 1000.0, 2),
            unit="kN/bolt",
            ratio=round(t_r_a, 4),
            status="PASS" if t_r_a <= 1.0 else "FAIL",
            notes=f"{n_anchors} × M{a_dia} Gr.{cfg.anchor_grade}, embed={embed_mm:.0f} mm",
        ),
        CodeCheckItem(
            check_name="Anchor Bolt Shear",
            clause=f"{clause_base} (Anchors)",
            demand=round(v_per_anchor / 1000.0, 2),
            capacity=round(v_cap_a / 1000.0, 2),
            unit="kN/bolt",
            ratio=round(v_r_a, 4),
            status="PASS" if v_r_a <= 1.0 else "FAIL",
            notes="Provide shear key/lug if base shear exceeds 60 kN" if requires_shear_key else "Within anchor shear capacity",
        ),
        CodeCheckItem(
            check_name="Anchor Combined T+V",
            clause=f"{clause_base} (Interaction)",
            demand=round(comb_a, 4),
            capacity=1.0,
            unit="D/C",
            ratio=round(comb_a, 4),
            status="PASS" if comb_a <= 1.0 else "FAIL",
            notes=f"Governing uplift={uplift_n/1000.0:.1f} kN, shear={abs(shear_n)/1000.0:.1f} kN",
        ),
        CodeCheckItem(
            check_name="Concrete Tension Breakout",
            clause="ACI 318-19 Cl. 17.6.2 / EN 1992-4",
            demand=round(t_group_n / 1000.0, 1),
            capacity=round(n_cbg_n / 1000.0, 1),
            unit="kN",
            ratio=round(cb_rat, 4),
            status="PASS" if cb_rat <= 1.0 else "WARN",
            notes=f"h_ef={embed_mm:.0f} mm in M{cfg.concrete_fck_mpa:.0f} (f'c={fc_cyl:.1f} MPa); confirm pedestal edges",
        ),
        CodeCheckItem(
            check_name="Concrete Shear Pryout",
            clause="ACI 318-19 Cl. 17.7.3",
            demand=round(abs(shear_n) / 1000.0, 1),
            capacity=round(v_cp_n / 1000.0, 1),
            unit="kN",
            ratio=round(pryout_rat, 4),
            status="PASS" if pryout_rat <= 1.0 else "WARN",
            notes=f"k_cp={k_cp:.1f} pryout resistance (add shear lug if D/C > 1.0)",
        ),
    ]

    max_rat = max(c.ratio for c in checks)
    wt_kg = (b_plate * n_plate * plate_t * 1e-9) * 7850.0 + (n_anchors * math.pi * (a_dia ** 2) * 0.25 * (embed_mm + 120.0) * 1e-9 * 7850.0)

    return ConnectionJointResult(
        joint_id=joint_id,
        joint_type="base_plate",
        label=label,
        node_id=node_id,
        governing_combo=gov_combo,
        status="PASS" if max_rat <= 1.0 else "FAIL",
        max_ratio=round(max_rat, 4),
        moment_knm=round(moment_nmm / 1e6, 2),
        shear_kn=round(shear_n / 1000.0, 2),
        axial_kn=round(comp_n / 1000.0, 2),
        uplift_kn=round(uplift_n / 1000.0, 2),
        plate_width_mm=b_plate,
        plate_height_mm=n_plate,
        plate_thickness_mm=plate_t,
        bolt_diameter_mm=a_dia,
        bolt_grade=cfg.anchor_grade,
        bolt_count=n_anchors,
        bolt_rows=n_anchors // 2,
        bolt_cols=2,
        gauge_mm=max(100.0, b_plate - 100.0),
        pitch_mm=max(120.0, (n_plate - 120.0) / max(1, (n_anchors // 2) - 1)),
        flange_weld_mm=8.0,
        web_weld_mm=6.0,
        embedment_mm=embed_mm,
        requires_stiffener=is_fixed,
        requires_shear_key=requires_shear_key,
        est_steel_weight_kg=round(wt_kg, 1),
        checks=checks,
    )


def _design_gusset_connection(
    primary_code: str,
    cfg: ConnectionDesignConfig,
    rod_dia_mm: float,
    brace_tension_n: float,
    gov_combo: str,
) -> ConnectionJointResult:
    """Design a braced-bay X-bracing gusset plate (Whitmore yielding, block/rupture & fillet weld)."""
    gm_bolt, gm_weld, gm_plate, clause_base = _code_factors(primary_code)
    plate_fu = max(410.0, cfg.plate_fy_mpa * 1.4)
    plate_t = _pick_plate_thickness(max(10.0, brace_tension_n / max(180.0 * cfg.plate_fy_mpa / gm_plate, 1.0)))
    plate_w = max(220.0, math.ceil((rod_dia_mm * 8.0 + 60.0) / 10.0) * 10.0)
    plate_h = max(240.0, plate_w + 20.0)

    # Whitmore effective width (30-degree spread from pin/clevis over lug length ~160 mm)
    w_eff = min(plate_w, max(120.0, rod_dia_mm * 2.5 + 2.0 * 160.0 * math.tan(math.radians(30.0))))
    t_yield_n = (w_eff * plate_t * cfg.plate_fy_mpa) / gm_plate
    y_rat = brace_tension_n / max(t_yield_n, 1e-6)

    # Net tension / pin tear-out rupture check (cleave edge ~ 2.0 * d_pin)
    d_pin = max(20.0, round(rod_dia_mm * 1.15))
    a_net = max(100.0, (w_eff - d_pin - 2.0) * plate_t)
    t_rupt_n = 0.9 * a_net * plate_fu / gm_bolt
    r_rat = brace_tension_n / max(t_rupt_n, 1e-6)

    # Double-sided fillet weld connecting gusset to column/rafter web
    fwd = cfg.weld_fu_mpa / (math.sqrt(3.0) * gm_weld)
    weld_len = max(180.0, plate_h - 40.0) * 2.0
    req_s = brace_tension_n / max(0.7 * fwd * weld_len, 1e-6)
    weld_leg = float(max(6, math.ceil(req_s)))
    weld_cap_n = 0.7 * weld_leg * fwd * weld_len
    w_rat = brace_tension_n / max(weld_cap_n, 1e-6)

    checks = [
        CodeCheckItem(
            check_name="Gusset Whitmore Yielding",
            clause=f"{clause_base} (Whitmore 30°)",
            demand=round(brace_tension_n / 1000.0, 1),
            capacity=round(t_yield_n / 1000.0, 1),
            unit="kN",
            ratio=round(y_rat, 4),
            status="PASS" if y_rat <= 1.0 else "FAIL",
            notes=f"w_eff={w_eff:.0f} mm, t_g={plate_t:.0f} mm (PL {plate_w:.0f}×{plate_h:.0f}×{plate_t:.0f})",
        ),
        CodeCheckItem(
            check_name="Gusset Net Section Rupture",
            clause=f"{clause_base} (Rupture)",
            demand=round(brace_tension_n / 1000.0, 1),
            capacity=round(t_rupt_n / 1000.0, 1),
            unit="kN",
            ratio=round(r_rat, 4),
            status="PASS" if r_rat <= 1.0 else "FAIL",
            notes=f"Clevis pin Ø{d_pin:.0f} mm for Ø{rod_dia_mm:.0f} mm bracing rod",
        ),
        CodeCheckItem(
            check_name="Gusset-to-Frame Weld",
            clause=f"{clause_base} (Weld)",
            demand=round(brace_tension_n / 1000.0, 1),
            capacity=round(weld_cap_n / 1000.0, 1),
            unit="kN",
            ratio=round(w_rat, 4),
            status="PASS" if w_rat <= 1.0 else "FAIL",
            notes=f"{weld_leg:.0f} mm double-sided fillet weld, L={weld_len:.0f} mm total",
        ),
    ]
    max_rat = max(c.ratio for c in checks)
    wt_kg = (plate_w * plate_h * plate_t * 1e-9) * 7850.0
    return ConnectionJointResult(
        joint_id="J_GUSSET",
        joint_type="gusset_bracing",
        label="X-Bracing Gusset Plate (TYP Braced Bay)",
        node_id="Braced Bays",
        governing_combo=gov_combo,
        status="PASS" if max_rat <= 1.0 else "FAIL",
        max_ratio=round(max_rat, 4),
        moment_knm=0.0,
        shear_kn=round(brace_tension_n / 1000.0, 2),
        axial_kn=round(brace_tension_n / 1000.0, 2),
        plate_width_mm=plate_w,
        plate_height_mm=plate_h,
        plate_thickness_mm=plate_t,
        bolt_diameter_mm=int(min(36, max(16, round(d_pin / 2) * 2))),
        bolt_grade=cfg.bolt_grade,
        bolt_count=2,
        bolt_rows=1,
        bolt_cols=2,
        gauge_mm=100.0,
        pitch_mm=80.0,
        flange_weld_mm=weld_leg,
        web_weld_mm=weld_leg,
        requires_stiffener=False,
        est_steel_weight_kg=round(wt_kg, 1),
        checks=checks,
    )


def _design_crane_bracket(
    primary_code: str,
    cfg: ConnectionDesignConfig,
    crane_cap_mt: float,
    col_bf_mm: float,
    gov_combo: str,
) -> ConnectionJointResult:
    """Design a welded tapered steel crane runway corbel / bracket attached to main column flange."""
    _, gm_weld, gm_plate, clause_base = _code_factors(primary_code)
    # Factored wheel load with 25% vertical impact & 1.5 load factor (typical single-girder EOT)
    v_crane_n = (crane_cap_mt * 9.81 * 1.25 * 0.65) * 1.5 * 1000.0
    h_surge_n = 0.10 * v_crane_n
    ecc_mm = 380.0
    m_crane_nmm = v_crane_n * ecc_mm

    b_fl = max(200.0, math.ceil((col_bf_mm * 0.9) / 10.0) * 10.0)
    d_root = max(450.0, math.ceil((crane_cap_mt * 18.0 + 350.0) / 25.0) * 25.0)
    t_web = _pick_plate_thickness(max(12.0, v_crane_n / max(0.6 * cfg.plate_fy_mpa / gm_plate * d_root, 1.0)))
    t_fl = _pick_plate_thickness(max(16.0, m_crane_nmm / max(b_fl * d_root * cfg.plate_fy_mpa / gm_plate, 1.0)))

    # Corbel root bending & shear capacity
    z_root = b_fl * t_fl * d_root + (t_web * d_root * d_root) / 6.0
    m_cap_nmm = z_root * cfg.plate_fy_mpa / gm_plate
    m_rat = m_crane_nmm / max(m_cap_nmm, 1e-6)

    v_cap_n = 0.6 * cfg.plate_fy_mpa * d_root * t_web / gm_plate
    v_rat = v_crane_n / max(v_cap_n, 1e-6)

    # Combined fillet weld group attaching corbel root to column flange
    fwd = cfg.weld_fu_mpa / (math.sqrt(3.0) * gm_weld)
    l_eff = 2.0 * d_root + 2.0 * b_fl
    f_weld_res = math.hypot(v_crane_n, m_crane_nmm / max(0.75 * d_root, 1.0))
    req_s = f_weld_res / max(0.7 * fwd * l_eff, 1e-6)
    weld_leg = float(max(8, math.ceil(req_s)))
    if weld_leg % 2 != 0:
        weld_leg += 1
    weld_cap_n = 0.7 * weld_leg * fwd * l_eff
    w_rat = f_weld_res / max(weld_cap_n, 1e-6)

    checks = [
        CodeCheckItem(
            check_name="Bracket Root Flexure",
            clause=f"{clause_base} (Corbel)",
            demand=round(m_crane_nmm / 1e6, 2),
            capacity=round(m_cap_nmm / 1e6, 2),
            unit="kN·m",
            ratio=round(m_rat, 4),
            status="PASS" if m_rat <= 1.0 else "FAIL",
            notes=f"{crane_cap_mt:g} MT EOT bracket, e={ecc_mm:.0f} mm, surge={h_surge_n/1000:.1f} kN",
        ),
        CodeCheckItem(
            check_name="Bracket Web Shear",
            clause=f"{clause_base} (Corbel)",
            demand=round(v_crane_n / 1000.0, 1),
            capacity=round(v_cap_n / 1000.0, 1),
            unit="kN",
            ratio=round(v_rat, 4),
            status="PASS" if v_rat <= 1.0 else "FAIL",
            notes=f"Web t_w={t_web:.0f} mm, depth={d_root:.0f} mm",
        ),
        CodeCheckItem(
            check_name="Bracket-to-Column Weld",
            clause=f"{clause_base} (Weld)",
            demand=round(f_weld_res / 1000.0, 1),
            capacity=round(weld_cap_n / 1000.0, 1),
            unit="kN",
            ratio=round(w_rat, 4),
            status="PASS" if w_rat <= 1.0 else "FAIL",
            notes=f"{weld_leg:.0f} mm fillet weld around flange & web (add horizontal stiffeners)",
        ),
    ]
    max_rat = max(c.ratio for c in checks)
    wt_kg = ((0.5 * d_root * (ecc_mm + 180.0) * t_web) + (2.0 * b_fl * (ecc_mm + 180.0) * t_fl)) * 1e-9 * 7850.0
    return ConnectionJointResult(
        joint_id="J_CRANE_BRACKET",
        joint_type="crane_bracket",
        label=f"Crane Corbel Bracket ({crane_cap_mt:g} MT EOT, TYP)",
        node_id="Crane Rail",
        governing_combo=gov_combo,
        status="PASS" if max_rat <= 1.0 else "FAIL",
        max_ratio=round(max_rat, 4),
        moment_knm=round(m_crane_nmm / 1e6, 2),
        shear_kn=round(v_crane_n / 1000.0, 2),
        axial_kn=round(h_surge_n / 1000.0, 2),
        plate_width_mm=b_fl,
        plate_height_mm=d_root,
        plate_thickness_mm=t_fl,
        bolt_diameter_mm=20,
        bolt_grade=cfg.bolt_grade,
        bolt_count=4,
        bolt_rows=2,
        bolt_cols=2,
        gauge_mm=max(100.0, b_fl - 80.0),
        pitch_mm=100.0,
        flange_weld_mm=weld_leg,
        web_weld_mm=max(8.0, weld_leg - 2.0),
        requires_stiffener=True,
        est_steel_weight_kg=round(wt_kg, 1),
        checks=checks,
    )


def design_frame_connections(
    model: ProjectModel,
    members: list[MemberDefinition],
    sub_elements: list[SubElement],
    uls_cases: list[LoadCaseResult],
    cfg: ConnectionDesignConfig | None = None,
) -> ConnectionDesignResult:
    """Design all primary moment & base-plate connections for a single portal frame."""
    cfg = cfg or ConnectionDesignConfig()
    primary_code = model.meta.primary_code

    # Helper: envelope worst (|M|, |V|, N_tens) at start or end of a logical member
    def member_end_envelope(member_id: str, at_end: bool) -> tuple[float, float, float, str]:
        subs = [se for se in sub_elements if se.member_id == member_id]
        if not subs:
            return 0.0, 0.0, 0.0, "N/A"
        se = subs[-1] if at_end else subs[0]
        mk = "m_end" if at_end else "m_start"
        vk = "v_end" if at_end else "v_start"
        nk = "n_end" if at_end else "n_start"
        best_m = 0.0
        best_v = 0.0
        best_n = 0.0
        gov = uls_cases[0].name if uls_cases else "N/A"
        for lcr in uls_cases:
            ef = lcr.element_forces.get(se.id)
            if not ef:
                continue
            if abs(ef[mk]) >= abs(best_m):
                best_m = ef[mk]
                best_v = max(abs(best_v), abs(ef[vk]))
                best_n = ef[nk]
                gov = lcr.name
        return best_m, best_v, best_n, gov

    # Base support reactions envelope across all ULS combos (N_BL & N_BR)
    comp_max = 0.0
    uplift_max = 0.0
    shear_max = 0.0
    mom_max = 0.0
    gov_base = uls_cases[0].name if uls_cases else "N/A"
    for lcr in uls_cases:
        for bn in ("N_BL", "N_BR"):
            r = lcr.reactions.get(bn)
            if not r:
                continue
            rx, ry, mz = r
            if ry > comp_max:
                comp_max = ry
                gov_base = lcr.name
            if ry < -uplift_max:
                uplift_max = -ry
                gov_base = lcr.name
            if abs(rx) > shear_max:
                shear_max = abs(rx)
            if abs(mz) > mom_max:
                mom_max = abs(mz)

    col_sec = model.sections.column
    haunch_sec = model.sections.rafter_haunch
    mid_sec = model.sections.rafter_mid

    # 1. Knee Moment End-Plate (governs between C_L top and C_R top)
    m_kl, v_kl, n_kl, g_kl = member_end_envelope("C_L", at_end=True)
    m_kr, v_kr, n_kr, g_kr = member_end_envelope("C_R", at_end=True)
    m_k, v_k, n_k, g_k = (m_kl, v_kl, n_kl, g_kl) if abs(m_kl) >= abs(m_kr) else (m_kr, v_kr, n_kr, g_kr)
    knee = _design_moment_end_plate(
        joint_id="J_KNEE",
        joint_type="knee_end_plate",
        label="Knee Moment End-Plate (TYP L & R)",
        node_id="N_EL / N_ER",
        member_depth_mm=haunch_sec.d_start_mm,
        flange_width_mm=haunch_sec.bf_top_mm,
        flange_thk_mm=haunch_sec.tf_top_mm,
        web_thk_mm=haunch_sec.tw_mm,
        m_max_nmm=m_k,
        v_max_n=v_k,
        n_max_n=n_k,
        gov_combo=g_k,
        cfg=cfg,
        primary_code=primary_code,
    )

    # 2. Rafter Splice End-Plate (end of left/right haunch)
    m_sl, v_sl, n_sl, g_sl = member_end_envelope("R_LH", at_end=True)
    m_sr, v_sr, n_sr, g_sr = member_end_envelope("R_RH", at_end=True)
    m_s, v_s, n_s, g_s = (m_sl, v_sl, n_sl, g_sl) if abs(m_sl) >= abs(m_sr) else (m_sr, v_sr, n_sr, g_sr)
    splice = _design_moment_end_plate(
        joint_id="J_SPLICE",
        joint_type="splice_end_plate",
        label="Rafter Haunch Splice (TYP L & R)",
        node_id="N_HL / N_HR",
        member_depth_mm=haunch_sec.d_end_mm,
        flange_width_mm=mid_sec.bf_top_mm,
        flange_thk_mm=mid_sec.tf_top_mm,
        web_thk_mm=mid_sec.tw_mm,
        m_max_nmm=m_s,
        v_max_n=v_s,
        n_max_n=n_s,
        gov_combo=g_s,
        cfg=cfg,
        primary_code=primary_code,
    )

    # 3. Ridge / Mid-Rafter Moment End-Plate (end of R_LM)
    mid_left_id = next((m.id for m in members if m.role == "rafter_left_mid"), "R_LM")
    mid_left_end_node = next((m.end_node for m in members if m.id == mid_left_id), "N_RIDGE")
    m_r, v_r, n_r, g_r = member_end_envelope(mid_left_id, at_end=True)
    ridge = _design_moment_end_plate(
        joint_id="J_RIDGE",
        joint_type="ridge_end_plate",
        label="Ridge Moment End-Plate" if mid_left_end_node == "N_RIDGE" else "Rafter Splice End-Plate (Right)",
        node_id=mid_left_end_node,
        member_depth_mm=mid_sec.d_end_mm,
        flange_width_mm=mid_sec.bf_top_mm,
        flange_thk_mm=mid_sec.tf_top_mm,
        web_thk_mm=mid_sec.tw_mm,
        m_max_nmm=m_r,
        v_max_n=v_r,
        n_max_n=n_r,
        gov_combo=g_r,
        cfg=cfg,
        primary_code=primary_code,
    )

    # 4. Base Plate & Anchor Bolts
    is_fixed = model.geometry.base_condition.value == "fixed"
    base = _design_base_plate(
        joint_id="J_BASE",
        label=f"Column Base Plate & Anchors ({'FIXED' if is_fixed else 'PINNED'}, TYP L & R)",
        node_id="N_BL / N_BR",
        col_depth_mm=col_sec.d_start_mm,
        col_bf_mm=col_sec.bf_top_mm,
        comp_n=comp_max,
        uplift_n=uplift_max,
        shear_n=shear_max,
        moment_nmm=mom_max,
        is_fixed=is_fixed,
        gov_combo=gov_base,
        cfg=cfg,
        primary_code=primary_code,
    )

    joints = [knee, splice, ridge, base]

    # 5. X-Bracing Gusset Plate (typical braced bay rod tension estimated from wind base shear)
    est_brace_dia = 24.0 if model.geometry.total_length_mm >= 40_000 else 20.0
    est_brace_tension_n = max(45_000.0, abs(shear_max) * 1.15)
    gusset = _design_gusset_connection(
        primary_code=primary_code,
        cfg=cfg,
        rod_dia_mm=est_brace_dia,
        brace_tension_n=est_brace_tension_n,
        gov_combo=gov_base,
    )
    joints.append(gusset)

    # 6. Optional Crane Runway Corbel Bracket when EOT crane is enabled
    crane_wt = 0.0
    if model.accessories_config.enable_crane:
        crane_j = _design_crane_bracket(
            primary_code=primary_code,
            cfg=cfg,
            crane_cap_mt=model.accessories_config.crane_capacity_mt,
            col_bf_mm=col_sec.bf_top_mm,
            gov_combo="CRANE+DL+LL",
        )
        joints.append(crane_j)
        crane_wt = 2.0 * crane_j.est_steel_weight_kg

    # Count typical frame quantities: 2 knees + 2 splices + 1 ridge + 2 base plates + 2 gussets (+ crane brackets)
    total_wt = (
        2 * knee.est_steel_weight_kg
        + 2 * splice.est_steel_weight_kg
        + ridge.est_steel_weight_kg
        + 2 * base.est_steel_weight_kg
        + 2 * gusset.est_steel_weight_kg
        + crane_wt
    )
    total_bolts = 2 * knee.bolt_count + 2 * splice.bolt_count + ridge.bolt_count
    total_anchors = 2 * base.bolt_count

    overall_pass = all(j.status == "PASS" for j in joints)
    _, _, _, basis_label = _code_factors(primary_code, getattr(model.meta, "ec3_national_annex", "EU"))

    return ConnectionDesignResult(
        status="PASS" if overall_pass else "FAIL",
        code_basis=basis_label,
        bolt_grade=cfg.bolt_grade,
        anchor_grade=cfg.anchor_grade,
        concrete_fck_mpa=cfg.concrete_fck_mpa,
        total_connection_steel_per_frame_kg=round(total_wt, 1),
        total_bolts_per_frame=total_bolts,
        total_anchors_per_frame=total_anchors,
        joints=joints,
    )
