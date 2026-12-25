"""Multi-code primary steel member checker supporting IS800, AISC, EC3, 3ECP, NSCP, BNBC.

Each code pack uses its own resistance / partial safety factors, classification
limits, column buckling curve, shear buckling formula, LTB formulation, and
axial-moment interaction rule, returning auditable ``CodeCheckItem`` traces.
"""

from __future__ import annotations

import math

from ..model.schema import CodeCheckItem, MemberDefinition, SteelGrade, SubElement
from .is800_2007 import check_sub_element_is800


def _is_inner_flange_in_compression(member: MemberDefinition, moment_nmm: float) -> bool:
    is_right_rafter = member.role.startswith("rafter_right")
    return (moment_nmm > 0.0) if is_right_rafter else (moment_nmm < 0.0)


def _check_aisc_style(
    se: SubElement,
    member: MemberDefinition,
    grade: SteelGrade,
    axial_n: float,
    shear_n: float,
    moment_nmm: float,
    code_label: str,
    prefix_clause: str,
    cb_override: float | None = None,
) -> tuple[str, bool, list[CodeCheckItem]]:
    """AISC 360-22 LRFD checker (also serves as aligned baseline for NSCP 2015 & BNBC 2020)."""
    fy = grade.fy_mpa
    e = grade.e_mpa
    g = grade.g_mpa
    bf = min(se.bf_top_mm, se.bf_bot_mm)
    tf = min(se.tf_top_mm, se.tf_bot_mm)
    lam_f = (0.5 * bf) / tf
    lam_w = se.d_mid_mm / se.tw_mm
    rt_e_fy = math.sqrt(e / fy)

    # Table B4.1b flexure limits
    if lam_f <= 0.38 * rt_e_fy and lam_w <= 3.76 * rt_e_fy:
        sec_class = "compact"
    elif lam_f <= 1.0 * rt_e_fy and lam_w <= 5.70 * rt_e_fy:
        sec_class = "semi_compact"
    else:
        sec_class = "slender"

    checks: list[CodeCheckItem] = []

    # 1. Shear — Chapter G (G2.1 web buckling coefficient kv = 5.34 unstiffened)
    kv = 5.34
    aw = se.d_mid_mm * se.tw_mm
    lim1 = 1.10 * math.sqrt(kv * e / fy)
    lim2 = 1.37 * math.sqrt(kv * e / fy)
    if lam_w <= lim1:
        cv1 = 1.0
        stiff_flag = False
    elif lam_w <= lim2:
        cv1 = lim1 / lam_w
        stiff_flag = True
    else:
        cv1 = 1.51 * kv * e / ((lam_w ** 2) * fy)
        stiff_flag = True
    phi_v = 0.90
    phi_vn = phi_v * 0.6 * fy * aw * cv1
    v_ratio = abs(shear_n) / max(phi_vn, 1e-6)
    checks.append(
        CodeCheckItem(
            check_name="Shear Capacity (LRFD)",
            clause=f"{prefix_clause} Ch. G2",
            demand=round(abs(shear_n) / 1000.0, 2),
            capacity=round(phi_vn / 1000.0, 2),
            unit="kN",
            ratio=round(v_ratio, 4),
            status="PASS" if v_ratio <= 1.0 else "FAIL",
            notes=f"φv=0.90, Cv1={cv1:.3f}, h/tw={lam_w:.1f} ({code_label})",
        )
    )

    # 2. Axial — Chapter E (Compression) or Chapter D (Tension)
    phi_c = 0.90
    phi_t = 0.90
    if axial_n < 0:
        kl_z = member.effective_length_factor_major * member.length_mm / max(se.rz_mm, 1e-6)
        kl_y = member.effective_length_factor_minor * member.unbraced_outer_mm / max(se.ry_mm, 1e-6)
        kl_r = max(kl_z, kl_y)
        fe = (math.pi ** 2) * e / (kl_r ** 2)
        if fy / fe <= 2.25:
            fcr = (0.658 ** (fy / fe)) * fy
        else:
            fcr = 0.877 * fe
        # Slender web Qs/Qa reduction per E7 (simplified effective web width)
        a_eff = se.area_mm2
        if lam_w > 1.49 * rt_e_fy:
            be = min(se.d_mid_mm, 1.92 * se.tw_mm * rt_e_fy * (1.0 - 0.34 / lam_w * rt_e_fy))
            a_eff = se.area_mm2 - (se.d_mid_mm - be) * se.tw_mm
        phi_pn = phi_c * fcr * a_eff
        p_ratio = abs(axial_n) / max(phi_pn, 1e-6)
        checks.append(
            CodeCheckItem(
                check_name="Axial Compression (LRFD)",
                clause=f"{prefix_clause} Ch. E3/E7",
                demand=round(abs(axial_n) / 1000.0, 2),
                capacity=round(phi_pn / 1000.0, 2),
                unit="kN",
                ratio=round(p_ratio, 4),
                status="PASS" if p_ratio <= 1.0 else "FAIL",
                notes=f"φc=0.90, KL/r={kl_r:.1f}, Fcr={fcr:.1f} MPa, Aeff/A={a_eff/se.area_mm2:.2f}",
            )
        )
        p_cap = phi_pn
    else:
        phi_tn = phi_t * fy * se.area_mm2
        p_ratio = abs(axial_n) / max(phi_tn, 1e-6)
        checks.append(
            CodeCheckItem(
                check_name="Axial Tension (LRFD)",
                clause=f"{prefix_clause} Ch. D2",
                demand=round(abs(axial_n) / 1000.0, 2),
                capacity=round(phi_tn / 1000.0, 2),
                unit="kN",
                ratio=round(p_ratio, 4),
                status="PASS" if p_ratio <= 1.0 else "FAIL",
                notes="φt=0.90 gross yielding",
            )
        )
        p_cap = phi_tn

    # 3. Flexure, LTB, FLB & Web Plastification — AISC 360-22 Ch. F2/F3/F4/F5 + DG25 Taper
    phi_b = 0.90
    ze = min(se.zez_top_mm3, se.zez_bot_mm3)
    mp = se.zpz_mm3 * fy
    my = fy * ze
    is_inner = _is_inner_flange_in_compression(member, moment_nmm)
    lb = member.unbraced_inner_mm if is_inner else member.unbraced_outer_mm
    cb = cb_override if cb_override is not None else 1.14
    rts = math.sqrt(math.sqrt(se.iy_mm4 * se.iw_mm6) / max(ze, 1e-6))
    lp = 1.76 * se.ry_mm * rt_e_fy
    ho = se.d_mid_mm + 0.5 * (se.tf_top_mm + se.tf_bot_mm)
    jc = se.j_mm4 / max(ze * ho, 1e-6)
    lr = 1.95 * rts * (e / (0.7 * fy)) * math.sqrt(jc + math.sqrt(jc * jc + 6.76 * ((0.7 * fy / e) ** 2)))

    # AISC Design Guide 25 depth-taper factor gamma_t & modification factor
    d_lo = max(min(member.section.d_start_mm, member.section.d_end_mm), 1.0)
    d_hi = max(member.section.d_start_mm, member.section.d_end_mm)
    gamma_t = d_hi / d_lo
    taper_mod = max(0.85, min(1.0, 1.0 - 0.04 * max(0.0, gamma_t - 1.5)))

    # Web plastification factor Rpc (F4) & slender-web bending strength reduction Rpg (F5)
    lam_pw = 3.76 * rt_e_fy
    lam_rw = 5.70 * rt_e_fy
    if lam_w <= lam_pw:
        rpc = mp / max(my, 1e-6)
        rpg = 1.0
    elif lam_w <= lam_rw:
        rpc = min(mp / max(my, 1e-6), (mp / max(my, 1e-6)) - ((mp / max(my, 1e-6)) - 1.0) * ((lam_w - lam_pw) / max(lam_rw - lam_pw, 1e-6)))
        rpg = 1.0
    else:
        rpc = 1.0
        aw_af = (se.d_mid_mm * se.tw_mm) / max(bf * tf, 1e-6)
        rpg = min(1.0, max(0.70, 1.0 - (aw_af / (1200.0 + 300.0 * aw_af)) * max(0.0, lam_w - lam_rw)))

    m_max_sec = rpg * my if lam_w > lam_rw else rpc * my

    # Lateral-Torsional Buckling (F2/F4/F5 + DG25 taper modifier)
    if lb <= lp:
        mn_ltb = m_max_sec
    elif lb <= lr:
        mn_ltb = min(m_max_sec, cb * taper_mod * (m_max_sec - (m_max_sec - 0.7 * my) * ((lb - lp) / max(lr - lp, 1e-6))))
    else:
        fcr_ltb = cb * taper_mod * (math.pi ** 2) * e / ((lb / max(rts, 1e-6)) ** 2) * math.sqrt(1.0 + 0.078 * jc * ((lb / max(rts, 1e-6)) ** 2))
        mn_ltb = min(m_max_sec, rpg * fcr_ltb * ze)

    # Compression Flange Local Buckling (F3/F5 FLB)
    lam_pf = 0.38 * rt_e_fy
    lam_rf = 1.00 * rt_e_fy
    if lam_f <= lam_pf:
        mn_flb = m_max_sec
        flb_note = "compact"
    elif lam_f <= lam_rf:
        mn_flb = m_max_sec - (m_max_sec - 0.7 * my) * ((lam_f - lam_pf) / max(lam_rf - lam_pf, 1e-6))
        flb_note = "noncompact"
    else:
        kc = max(0.35, min(0.76, 4.0 / math.sqrt(max(lam_w, 1.0))))
        fcr_flb = 0.9 * e * kc / (lam_f ** 2)
        mn_flb = min(m_max_sec, rpg * fcr_flb * ze)
        flb_note = f"slender kc={kc:.2f}"

    mn = min(mn_ltb, mn_flb)
    phi_mn = phi_b * mn
    m_ratio = abs(moment_nmm) / max(phi_mn, 1e-6)
    checks.append(
        CodeCheckItem(
            check_name="Flexure + LTB + FLB (LRFD)",
            clause=f"{prefix_clause} Ch. F2–F5 / DG25",
            demand=round(abs(moment_nmm) / 1e6, 2),
            capacity=round(phi_mn / 1e6, 2),
            unit="kN·m",
            ratio=round(m_ratio, 4),
            status="PASS" if m_ratio <= 1.0 else "FAIL",
            notes=f"φb=0.90, Cb={cb:.2f}, γt={gamma_t:.2f}, Rpc={rpc:.2f}, Rpg={rpg:.2f}, FLB={flb_note}, Lb={lb:.0f} mm ({'inner' if is_inner else 'outer'})",
        )
    )

    # 4. Interaction — Chapter H1-1a / H1-1b bilinear
    pr_pc = abs(axial_n) / max(p_cap, 1e-6)
    mr_mc = abs(moment_nmm) / max(phi_mn, 1e-6)
    if pr_pc >= 0.2:
        inter = pr_pc + (8.0 / 9.0) * mr_mc
        eq_name = "H1-1a"
    else:
        inter = 0.5 * pr_pc + mr_mc
        eq_name = "H1-1b"
    checks.append(
        CodeCheckItem(
            check_name="Combined Interaction",
            clause=f"{prefix_clause} {eq_name}",
            demand=round(inter, 4),
            capacity=1.0,
            unit="D/C",
            ratio=round(inter, 4),
            status="PASS" if inter <= 1.0 else "FAIL",
            notes=f"Pr/Pc={pr_pc:.3f}, Mr/Mc={mr_mc:.3f}, class={sec_class}",
        )
    )
    return sec_class, stiff_flag, checks


def _check_ec3(
    se: SubElement,
    member: MemberDefinition,
    grade: SteelGrade,
    axial_n: float,
    shear_n: float,
    moment_nmm: float,
    cb_override: float | None = None,
    annex_id: str = "EU",
) -> tuple[str, bool, list[CodeCheckItem]]:
    """EN 1993-1-1:2005 Eurocode 3 ULS member checks using selected National Annex γ factors."""
    from ..loads.regional_codes import get_ec3_annex

    na = get_ec3_annex(annex_id)
    fy = grade.fy_mpa
    e = grade.e_mpa
    g = grade.g_mpa
    gm0 = na.gamma_m0
    gm1 = na.gamma_m1
    eps = math.sqrt(235.0 / fy)

    bf = min(se.bf_top_mm, se.bf_bot_mm)
    tf = min(se.tf_top_mm, se.tf_bot_mm)
    cf_tf = (0.5 * (bf - se.tw_mm)) / tf
    cw_tw = se.d_mid_mm / se.tw_mm

    # Table 5.2 (pure bending classification)
    if cf_tf <= 9 * eps and cw_tw <= 72 * eps:
        sec_class = "plastic"
    elif cf_tf <= 10 * eps and cw_tw <= 83 * eps:
        sec_class = "compact"
    elif cf_tf <= 14 * eps and cw_tw <= 124 * eps:
        sec_class = "semi_compact"
    else:
        sec_class = "slender"

    checks: list[CodeCheckItem] = []

    # 1. Shear — Cl. 6.2.6 / EN 1993-1-5 Cl. 5.2
    v_pl_rd = se.av_mm2 * (fy / math.sqrt(3.0)) / gm0
    stiff_flag = cw_tw > 72.0 * eps
    if stiff_flag:
        # Simplified EN 1993-1-5 shear buckling factor χw (rigid/non-rigid conservative)
        lam_w = cw_tw / (37.4 * eps * math.sqrt(5.34))
        chi_w = min(1.0, 0.83 / max(lam_w, 0.1)) if lam_w >= 1.08 else min(1.0, 1.37 / (0.7 + lam_w))
        v_rd = chi_w * v_pl_rd
        v_note = f"EN 1993-1-5 χw={chi_w:.2f}, hw/tw={cw_tw:.1f} > 72ε"
    else:
        v_rd = v_pl_rd
        v_note = f"EN 1993-1-1 Cl. 6.2.6 plastic shear ({na.id} NA, γM0={gm0:.2f})"
    v_ratio = abs(shear_n) / max(v_rd, 1e-6)
    checks.append(
        CodeCheckItem(
            check_name="Shear Resistance",
            clause="EN 1993-1-1 Cl. 6.2.6",
            demand=round(abs(shear_n) / 1000.0, 2),
            capacity=round(v_rd / 1000.0, 2),
            unit="kN",
            ratio=round(v_ratio, 4),
            status="PASS" if v_ratio <= 1.0 else "FAIL",
            notes=v_note,
        )
    )

    # 2. Axial — Cl. 6.2.3 (tension) / Cl. 6.3.1 (buckling curve c, α=0.49)
    a_eff = se.area_mm2
    if sec_class == "slender":
        dw_eff = min(se.d_mid_mm, 42.0 * eps * se.tw_mm)
        a_eff = se.bf_top_mm * se.tf_top_mm + se.bf_bot_mm * se.tf_bot_mm + dw_eff * se.tw_mm
    if axial_n < 0:
        kl_z = member.effective_length_factor_major * member.length_mm
        kl_y = member.effective_length_factor_minor * member.unbraced_outer_mm
        n_cr = min((math.pi ** 2) * e * se.iz_mm4 / (kl_z ** 2), (math.pi ** 2) * e * se.iy_mm4 / (kl_y ** 2))
        lam_bar = math.sqrt(a_eff * fy / max(n_cr, 1e-6))
        alpha = 0.49
        phi = 0.5 * (1.0 + alpha * (lam_bar - 0.2) + lam_bar ** 2)
        chi = min(1.0, 1.0 / (phi + math.sqrt(max(phi * phi - lam_bar * lam_bar, 1e-12))))
        n_rd = chi * a_eff * fy / gm1
        p_ratio = abs(axial_n) / max(n_rd, 1e-6)
        checks.append(
            CodeCheckItem(
                check_name="Compression Buckling",
                clause="EN 1993-1-1 Cl. 6.3.1",
                demand=round(abs(axial_n) / 1000.0, 2),
                capacity=round(n_rd / 1000.0, 2),
                unit="kN",
                ratio=round(p_ratio, 4),
                status="PASS" if p_ratio <= 1.0 else "FAIL",
                notes=f"Curve c (α=0.49), χ={chi:.3f}, λ̄={lam_bar:.2f}, {na.id} NA γM1={gm1:.2f}",
            )
        )
    else:
        n_rd = se.area_mm2 * fy / gm0
        p_ratio = abs(axial_n) / max(n_rd, 1e-6)
        checks.append(
            CodeCheckItem(
                check_name="Axial Tension",
                clause="EN 1993-1-1 Cl. 6.2.3",
                demand=round(abs(axial_n) / 1000.0, 2),
                capacity=round(n_rd / 1000.0, 2),
                unit="kN",
                ratio=round(p_ratio, 4),
                status="PASS" if p_ratio <= 1.0 else "FAIL",
                notes=f"Gross section yield ({na.id} NA, γM0={gm0:.2f})",
            )
        )

    # 3. Bending + LTB — Cl. 6.3.2 & EN 1993-1-5 Cl. 4.4 effective web width (Class 4)
    ze = min(se.zez_top_mm3, se.zez_bot_mm3)
    if sec_class in ("plastic", "compact"):
        w_eff = se.zpz_mm3
        rho_web = 1.0
    elif sec_class == "slender":
        # EN 1993-1-5 Cl. 4.4 for pure bending web (psi = -1, k_sigma = 23.9)
        lam_p = cw_tw / (28.4 * eps * math.sqrt(23.9))
        if lam_p > 0.673:
            rho_web = min(1.0, (lam_p - 0.055 * (3.0 - 1.0)) / (lam_p ** 2))
        else:
            rho_web = 1.0
        # Conservative effective section modulus scaled by web reduction share
        i_web_full = se.tw_mm * (se.d_mid_mm ** 3) / 12.0
        i_eff = max(0.55 * se.iz_mm4, se.iz_mm4 - (1.0 - rho_web) * i_web_full)
        w_eff = ze * (i_eff / max(se.iz_mm4, 1e-6))
    else:
        w_eff = ze
        rho_web = 1.0
    is_inner = _is_inner_flange_in_compression(member, moment_nmm)
    l_lt = member.unbraced_inner_mm if is_inner else member.unbraced_outer_mm
    c1 = cb_override if cb_override is not None else 1.14
    t1 = (math.pi ** 2) * e * se.iy_mm4 / (l_lt ** 2)
    t2 = g * se.j_mm4 + (math.pi ** 2) * e * se.iw_mm6 / (l_lt ** 2)
    mcr = c1 * math.sqrt(max(t1 * t2, 1e-6))
    lam_lt = math.sqrt(w_eff * fy / max(mcr, 1e-6))
    alpha_lt = 0.49
    phi_lt = 0.5 * (1.0 + alpha_lt * (lam_lt - 0.2) + lam_lt ** 2)
    chi_lt = min(1.0, 1.0 / (phi_lt + math.sqrt(max(phi_lt * phi_lt - lam_lt * lam_lt, 1e-12))))
    m_b_rd = chi_lt * w_eff * fy / gm1
    m_ratio = abs(moment_nmm) / max(m_b_rd, 1e-6)
    checks.append(
        CodeCheckItem(
            check_name="Bending + LTB (EC3)",
            clause="EN 1993-1-1 Cl. 6.3.2 / 1-5 Cl. 4.4",
            demand=round(abs(moment_nmm) / 1e6, 2),
            capacity=round(m_b_rd / 1e6, 2),
            unit="kN·m",
            ratio=round(m_ratio, 4),
            status="PASS" if m_ratio <= 1.0 else "FAIL",
            notes=f"χ_LT={chi_lt:.3f}, λ̄_LT={lam_lt:.2f}, C1={c1:.2f}, ρ_web={rho_web:.2f}, L_LT={l_lt:.0f} mm",
        )
    )

    # 4. Interaction — Cl. 6.3.3 Annex B k_yy (for compression + major-axis bending)
    if axial_n < 0:
        cm_y = 0.90  # sway portal frame conservative C_my
        kl_z = member.effective_length_factor_major * member.length_mm
        n_cr_y = (math.pi ** 2) * e * se.iz_mm4 / (kl_z ** 2)
        lam_y = math.sqrt(a_eff * fy / max(n_cr_y, 1e-6))
        if sec_class in ("plastic", "compact"):
            k_yy = cm_y * (1.0 + min(0.8, (lam_y - 0.2) * p_ratio))
        else:
            k_yy = cm_y * (1.0 + min(0.6, 0.6 * lam_y * p_ratio))
    else:
        k_yy = 1.0
    inter = p_ratio + k_yy * m_ratio
    checks.append(
        CodeCheckItem(
            check_name="Combined Interaction",
            clause="EN 1993-1-1 Cl. 6.3.3 (Annex B)",
            demand=round(inter, 4),
            capacity=1.0,
            unit="D/C",
            ratio=round(inter, 4),
            status="PASS" if inter <= 1.0 else "FAIL",
            notes=f"Class {sec_class}, k_yy={k_yy:.2f}",
        )
    )
    return sec_class, stiff_flag, checks


def _check_3ecp(
    se: SubElement,
    member: MemberDefinition,
    grade: SteelGrade,
    axial_n: float,
    shear_n: float,
    moment_nmm: float,
    cb_override: float | None = None,
) -> tuple[str, bool, list[CodeCheckItem]]:
    """Egyptian Code 3ECP (ECP 205-2001 ASD allowable stress method)."""
    fy = grade.fy_mpa
    e = grade.e_mpa
    bf = min(se.bf_top_mm, se.bf_bot_mm)
    tf = min(se.tf_top_mm, se.tf_bot_mm)
    cf_tf = (0.5 * (bf - se.tw_mm)) / tf
    dw_tw = se.d_mid_mm / se.tw_mm

    # Exact t/cm² conversion for ECP 205 tables: 1 t/cm² = 98.0665 MPa
    fy_tcm2 = fy / 98.0665
    rt_fy_t = math.sqrt(fy_tcm2)
    if cf_tf <= 16.9 / rt_fy_t and dw_tw <= 127.0 / rt_fy_t:
        sec_class = "compact"
    elif cf_tf <= 23.0 / rt_fy_t and dw_tw <= 190.0 / rt_fy_t:
        sec_class = "semi_compact"
    else:
        sec_class = "slender"

    checks: list[CodeCheckItem] = []

    # 1. Shear — ECP 205 Sec. 2 (q_all = 0.35 * Fy, reduced if dw/tw > 105/sqrt(Fy_tcm2))
    q_all = 0.35 * fy
    stiff_flag = dw_tw > 105.0 / rt_fy_t
    if stiff_flag:
        q_red = max(0.35, min(1.0, (105.0 / rt_fy_t) / dw_tw))
        q_all *= q_red
    v_all = q_all * se.av_mm2
    v_ratio = abs(shear_n) / max(v_all, 1e-6)
    checks.append(
        CodeCheckItem(
            check_name="Allowable Shear (ASD)",
            clause="3ECP (ECP 205) Sec. 2",
            demand=round(abs(shear_n) / 1000.0, 2),
            capacity=round(v_all / 1000.0, 2),
            unit="kN",
            ratio=round(v_ratio, 4),
            status="PASS" if v_ratio <= 1.0 else "FAIL",
            notes=f"q_all={q_all:.1f} MPa, dw/tw={dw_tw:.1f} (unfactored ASD)",
        )
    )

    # 2. Axial — ECP 205 Table 2.3 (λ <= 100 parabolic, λ > 100 Euler 7500/λ² t/cm²)
    if axial_n < 0:
        kl_r = max(
            member.effective_length_factor_major * member.length_mm / max(se.rz_mm, 1e-6),
            member.effective_length_factor_minor * member.unbraced_outer_mm / max(se.ry_mm, 1e-6),
        )
        if kl_r <= 100.0:
            # ECP 205: Fc = (0.58*Fy) * (1 - 0.5*(λ/λc)^2) simplified parabolic (E350 -> Fc in MPa)
            fc_tcm2 = max(0.75, (0.58 * fy_tcm2) - 0.000065 * (kl_r ** 2))
            fc_all = min(0.58 * fy, fc_tcm2 * 98.0665)
        else:
            fc_all = (7500.0 / (kl_r ** 2)) * 98.0665
        p_all = fc_all * se.area_mm2
        p_ratio = abs(axial_n) / max(p_all, 1e-6)
        checks.append(
            CodeCheckItem(
                check_name="Allowable Compression (ASD)",
                clause="3ECP Table 2.3",
                demand=round(abs(axial_n) / 1000.0, 2),
                capacity=round(p_all / 1000.0, 2),
                unit="kN",
                ratio=round(p_ratio, 4),
                status="PASS" if p_ratio <= 1.0 else "FAIL",
                notes=f"KL/r={kl_r:.1f}, Fc={fc_all:.1f} MPa",
            )
        )
    else:
        ft_all = 0.58 * fy
        p_all = ft_all * se.area_mm2
        p_ratio = abs(axial_n) / max(p_all, 1e-6)
        checks.append(
            CodeCheckItem(
                check_name="Allowable Tension (ASD)",
                clause="3ECP Sec. 2.2",
                demand=round(abs(axial_n) / 1000.0, 2),
                capacity=round(p_all / 1000.0, 2),
                unit="kN",
                ratio=round(p_ratio, 4),
                status="PASS" if p_ratio <= 1.0 else "FAIL",
                notes="Ft = 0.58 Fy",
            )
        )

    # 3. Bending — ECP 205 (0.64 Fy compact, 0.58 Fy non-compact, LTB reduced with Cb)
    cb_val = cb_override if cb_override is not None else 1.14
    fb_base = (0.64 if sec_class == "compact" else 0.58) * fy
    is_inner = _is_inner_flange_in_compression(member, moment_nmm)
    lu = member.unbraced_inner_mm if is_inner else member.unbraced_outer_mm
    lu_rt = lu / max(se.ry_mm, 1e-6)
    if lu_rt > 84.0 / rt_fy_t:
        f_ltb = cb_val * (12000.0 * 98.0665) / max((lu * se.d_mid_mm) / max(bf * tf, 1.0), 1.0)
        fb_all = min(fb_base, max(0.25 * fy, f_ltb))
    else:
        fb_all = fb_base
    ze = min(se.zez_top_mm3, se.zez_bot_mm3)
    m_all = fb_all * ze
    m_ratio = abs(moment_nmm) / max(m_all, 1e-6)
    checks.append(
        CodeCheckItem(
            check_name="Allowable Bending + LTB",
            clause="3ECP Sec. 2.4",
            demand=round(abs(moment_nmm) / 1e6, 2),
            capacity=round(m_all / 1e6, 2),
            unit="kN·m",
            ratio=round(m_ratio, 4),
            status="PASS" if m_ratio <= 1.0 else "FAIL",
            notes=f"Fb_all={fb_all:.1f} MPa, Cb={cb_val:.2f}, Lu={lu:.0f} mm (ASD unfactored)",
        )
    )

    # ECP 205 Sec. 2.6 combined stress interaction with Cm = 0.85 sway magnification
    cm_fac = 0.85 if axial_n < 0 else 1.0
    inter = p_ratio + cm_fac * m_ratio
    checks.append(
        CodeCheckItem(
            check_name="Combined Stress Interaction",
            clause="3ECP Sec. 2.6",
            demand=round(inter, 4),
            capacity=1.0,
            unit="D/C",
            ratio=round(inter, 4),
            status="PASS" if inter <= 1.0 else "FAIL",
            notes=f"fa/Fa + Cm·fb/Fb (Cm={cm_fac:.2f}, ASD, class={sec_class})",
        )
    )
    return sec_class, stiff_flag, checks


def check_sub_element_by_code(
    primary_code: str,
    se: SubElement,
    member: MemberDefinition,
    grade: SteelGrade,
    axial_n: float,
    shear_n: float,
    moment_nmm: float,
    cb_override: float | None = None,
    ec3_national_annex: str = "EU",
) -> tuple[str, bool, list[CodeCheckItem]]:
    """Dispatch sub-element design check to the selected primary steel standard."""
    code = primary_code.upper()
    if code == "IS800":
        return check_sub_element_is800(se, member, grade, axial_n, shear_n, moment_nmm, cb_override=cb_override)
    if code == "AISC":
        return _check_aisc_style(se, member, grade, axial_n, shear_n, moment_nmm, "AISC 360-22", "AISC 360-22", cb_override=cb_override)
    if code == "NSCP":
        return _check_aisc_style(se, member, grade, axial_n, shear_n, moment_nmm, "NSCP 2015 Ch. 5", "NSCP 2015 Sec. 505–508", cb_override=cb_override)
    if code == "BNBC":
        return _check_aisc_style(se, member, grade, axial_n, shear_n, moment_nmm, "BNBC 2020 Part 6", "BNBC 2020 Ch. 10", cb_override=cb_override)
    if code == "EC3":
        return _check_ec3(se, member, grade, axial_n, shear_n, moment_nmm, cb_override=cb_override, annex_id=ec3_national_annex)
    if code == "3ECP":
        return _check_3ecp(se, member, grade, axial_n, shear_n, moment_nmm, cb_override=cb_override)
    raise ValueError(f"Unsupported primary steel code '{primary_code}'")
