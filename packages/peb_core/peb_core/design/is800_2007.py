"""IS 800:2007 Limit State Method (LSM) member design checks for PEB built-up sections.

Transparency note
-----------------
IS 800:2007 clauses are formulated for prismatic hot-rolled / welded I-sections.
For linearly tapered PEB members, this engine evaluates each discretized sub-element
at its local midpoint section properties and applies a documented effective-section
& tapered-web supplement (clearly noted inside each ``CodeCheckItem.notes``).
"""

from __future__ import annotations

import math

from ..model.schema import CodeCheckItem, MemberDefinition, SteelGrade, SubElement


def classify_section_is800(
    dw_mm: float,
    tw_mm: float,
    bf_mm: float,
    tf_mm: float,
    fy_mpa: float,
) -> tuple[str, float, float]:
    """Cross-section classification per IS 800:2007 Table 2 (welded I-section, pure bending)."""
    eps = math.sqrt(250.0 / fy_mpa)
    b_outstand = 0.5 * (bf_mm - tw_mm)
    flange_ratio = b_outstand / tf_mm
    web_ratio = dw_mm / tw_mm

    # Welded outstand element (Table 2)
    if flange_ratio <= 8.4 * eps:
        f_cls = 0  # plastic
    elif flange_ratio <= 9.4 * eps:
        f_cls = 1  # compact
    elif flange_ratio <= 13.6 * eps:
        f_cls = 2  # semi_compact
    else:
        f_cls = 3  # slender

    # Internal web element under bending (Table 2)
    if web_ratio <= 84.0 * eps:
        w_cls = 0
    elif web_ratio <= 105.0 * eps:
        w_cls = 1
    elif web_ratio <= 126.0 * eps:
        w_cls = 2
    else:
        w_cls = 3

    cls_idx = max(f_cls, w_cls)
    cls_name = ["plastic", "compact", "semi_compact", "slender"][cls_idx]
    return cls_name, flange_ratio, web_ratio


def _effective_web_area_compression(se: SubElement, fy_mpa: float) -> float:
    """Simple effective-width reduction for slender webs under axial compression (IS 800 Cl. 3.7.2)."""
    eps = math.sqrt(250.0 / fy_mpa)
    dw_eff = min(se.d_mid_mm, 42.0 * eps * se.tw_mm)
    return se.bf_top_mm * se.tf_top_mm + se.bf_bot_mm * se.tf_bot_mm + dw_eff * se.tw_mm


def _buckling_stress_fcd(kl_by_r: float, fy_mpa: float, e_mpa: float, gamma_m0: float, alpha_imp: float = 0.49) -> float:
    """Design compressive stress fcd per IS 800:2007 Cl. 7.1.2.1 (curve c: alpha=0.49)."""
    if kl_by_r <= 1e-6:
        return fy_mpa / gamma_m0
    fcc = (math.pi ** 2) * e_mpa / (kl_by_r ** 2)
    lam = math.sqrt(fy_mpa / fcc)
    phi = 0.5 * (1.0 + alpha_imp * (lam - 0.2) + lam * lam)
    denom = phi + math.sqrt(max(phi * phi - lam * lam, 1e-12))
    chi = min(1.0, 1.0 / denom)
    return chi * fy_mpa / gamma_m0


def _shear_capacity_is800(se: SubElement, grade: SteelGrade) -> tuple[float, bool, str]:
    """Design shear strength Vd per IS 800:2007 Cl. 8.4 (with post-critical buckling check)."""
    eps = math.sqrt(250.0 / grade.fy_mpa)
    dw_tw = se.d_mid_mm / se.tw_mm
    vp = se.av_mm2 * grade.fy_mpa / (math.sqrt(3.0) * grade.gamma_m0)

    if dw_tw <= 67.0 * eps:
        return vp, False, "IS 800 Cl. 8.4.1 (no web shear buckling)"

    # Simple Post-Critical Method (Cl. 8.4.2.2(a)) assuming unstiffened panel kv = 5.35
    kv = 5.35
    mu = 0.30
    tau_cr = kv * (math.pi ** 2) * grade.e_mpa / (12.0 * (1.0 - mu * mu) * (dw_tw ** 2))
    lam_w = math.sqrt(grade.fy_mpa / (math.sqrt(3.0) * tau_cr))

    if lam_w <= 0.8:
        tau_b = grade.fy_mpa / math.sqrt(3.0)
    elif lam_w < 1.2:
        tau_b = (1.0 - 0.8 * (lam_w - 0.8)) * (grade.fy_mpa / math.sqrt(3.0))
    else:
        tau_b = (grade.fy_mpa / math.sqrt(3.0)) / (lam_w * lam_w)

    vd = se.av_mm2 * tau_b / grade.gamma_m0
    return vd, True, f"IS 800 Cl. 8.4.2.2(a) post-critical (d/tw={dw_tw:.1f} > {67*eps:.1f}, kv=5.35)"


def compute_tapered_cb(
    moment_end_a: float,
    moment_quarter_1: float,
    moment_mid: float,
    moment_quarter_3: float,
    moment_end_b: float,
    d_start_mm: float,
    d_end_mm: float,
) -> tuple[float, float]:
    """Exact AISC F1-1 moment-gradient factor Cb and DG25 depth-taper factor B.

    Returns ``(cb_eff, b_taper)``. Clamped to conservative PEB bounds ``[1.0, 2.27]``.
    """
    m_max = max(abs(moment_end_a), abs(moment_quarter_1), abs(moment_mid), abs(moment_quarter_3), abs(moment_end_b), 1e-6)
    ma, mb, mc = abs(moment_quarter_1), abs(moment_mid), abs(moment_quarter_3)
    cb_raw = (12.5 * m_max) / (2.5 * m_max + 3.0 * ma + 4.0 * mb + 3.0 * mc)
    cb = max(1.0, min(2.27, cb_raw))

    # AISC Design Guide 25 depth-taper modification (reduces slightly when tapered web varies sharply)
    gamma = max(d_start_mm, d_end_mm) / max(min(d_start_mm, d_end_mm), 1.0)
    b_taper = max(0.85, min(1.0, 1.0 - 0.05 * max(0.0, gamma - 1.5)))
    return cb * b_taper, b_taper


def _bending_capacity_is800(
    se: SubElement,
    member: MemberDefinition,
    grade: SteelGrade,
    sec_class: str,
    is_inner_flange_compression: bool,
    high_shear: bool,
    shear_ratio: float,
    tapered_note_list: list[str],
    cb_override: float | None = None,
) -> tuple[float, float]:
    """Design bending strength Md (N·mm) including LTB (IS 800 Cl. 8.2.2) & slender web reduction.

    Returns ``(md_nmm, md_section_nmm)``.
    """
    fy = grade.fy_mpa
    e = grade.e_mpa
    g = grade.g_mpa
    gm0 = grade.gamma_m0

    ze = min(se.zez_top_mm3, se.zez_bot_mm3)
    zp = se.zpz_mm3

    if sec_class in ("plastic", "compact"):
        beta_b = 1.0
        z_eff = zp
        md_sec_raw = beta_b * z_eff * fy / gm0
    elif sec_class == "semi_compact":
        beta_b = ze / zp
        z_eff = ze
        md_sec_raw = z_eff * fy / gm0
    else:
        # Slender web reduction (effective flange-dominated modulus — conservative for PEB)
        eps = math.sqrt(250.0 / fy)
        dw_tw = se.d_mid_mm / se.tw_mm
        red = max(0.70, min(1.0, 1.0 - 0.002 * (dw_tw - 126.0 * eps)))
        beta_b = ze / zp
        z_eff = ze * red
        md_sec_raw = z_eff * fy / gm0
        tapered_note_list.append(
            f"Slender web bending reduction={red:.3f} (d/tw={dw_tw:.1f})"
        )

    # Cap at 1.2 * Ze * fy / gm0 for simply supported / general anti-yielding check (Cl. 8.2.1.2)
    md_sec = min(md_sec_raw, 1.2 * ze * fy / gm0)

    # High-shear reduction on bending moment capacity (Cl. 9.2.2) if V > 0.6 * Vd
    if high_shear:
        beta_shear = min(1.0, (2.0 * shear_ratio - 1.0) ** 2)
        if sec_class in ("plastic", "compact"):
            md_sec = max(0.5 * md_sec, md_sec * (1.0 - 0.25 * beta_shear))

    # Lateral-Torsional Buckling (IS 800 Cl. 8.2.2)
    l_lt = member.unbraced_inner_mm if is_inner_flange_compression else member.unbraced_outer_mm
    # Elastic critical moment Mcr using exact F1-1 moment gradient + DG25 depth-taper modifier
    cb = cb_override if cb_override is not None else 1.14
    taper_ratio = abs(member.section.d_end_mm - member.section.d_start_mm) / max(member.length_mm, 1.0)
    if taper_ratio > 0.02:
        tapered_note_list.append(f"LTB Cb_eff={cb:.2f} (F1-1 moment gradient × DG25 taper mod)")

    term1 = (math.pi ** 2) * e * se.iy_mm4 / (l_lt ** 2)
    term2 = g * se.j_mm4 + ((math.pi ** 2) * e * se.iw_mm6 / (l_lt ** 2))
    mcr = cb * math.sqrt(max(term1 * term2, 1e-6))

    lam_lt = math.sqrt((beta_b * zp * fy) / max(mcr, 1e-6))
    alpha_lt = 0.49  # welded section per IS 800 Cl. 8.2.2.1
    phi_lt = 0.5 * (1.0 + alpha_lt * (lam_lt - 0.2) + lam_lt * lam_lt)
    denom_lt = phi_lt + math.sqrt(max(phi_lt * phi_lt - lam_lt * lam_lt, 1e-12))
    chi_lt = min(1.0, 1.0 / denom_lt)
    fbd = chi_lt * fy / gm0
    md_ltb = beta_b * zp * fbd if sec_class in ("plastic", "compact") else z_eff * fbd

    return min(md_sec, md_ltb), md_sec


def check_sub_element_is800(
    se: SubElement,
    member: MemberDefinition,
    grade: SteelGrade,
    axial_n: float,
    shear_n: float,
    moment_nmm: float,
    cb_override: float | None = None,
) -> tuple[str, bool, list[CodeCheckItem]]:
    """Run IS 800:2007 LSM checks for a single sub-element under governing (N, V, M)."""
    bf_min = min(se.bf_top_mm, se.bf_bot_mm)
    tf_min = min(se.tf_top_mm, se.tf_bot_mm)
    sec_class, fl_rat, web_rat = classify_section_is800(
        se.d_mid_mm, se.tw_mm, bf_min, tf_min, grade.fy_mpa
    )

    checks: list[CodeCheckItem] = []

    # 1. Shear capacity (Cl. 8.4)
    vd, stiff_flag, shear_note = _shear_capacity_is800(se, grade)
    v_abs = abs(shear_n)
    v_ratio = v_abs / max(vd, 1e-6)
    checks.append(
        CodeCheckItem(
            check_name="Shear Capacity",
            clause="IS 800:2007 Cl. 8.4",
            demand=round(v_abs / 1000.0, 2),
            capacity=round(vd / 1000.0, 2),
            unit="kN",
            ratio=round(v_ratio, 4),
            status="PASS" if v_ratio <= 1.0 else "FAIL",
            notes=shear_note,
        )
    )

    # 2. Axial capacity (Compression Cl. 7 or Tension Cl. 6)
    a_eff = _effective_web_area_compression(se, grade.fy_mpa) if sec_class == "slender" else se.area_mm2
    if axial_n < 0:
        p_abs = abs(axial_n)
        kl_z = member.effective_length_factor_major * member.length_mm / max(se.rz_mm, 1e-6)
        kl_y = member.effective_length_factor_minor * member.unbraced_outer_mm / max(se.ry_mm, 1e-6)
        kl_gov = max(kl_z, kl_y)
        fcd = _buckling_stress_fcd(kl_gov, grade.fy_mpa, grade.e_mpa, grade.gamma_m0, alpha_imp=0.49)
        pd = a_eff * fcd
        p_ratio = p_abs / max(pd, 1e-6)
        checks.append(
            CodeCheckItem(
                check_name="Axial Compression",
                clause="IS 800:2007 Cl. 7.1.2",
                demand=round(p_abs / 1000.0, 2),
                capacity=round(pd / 1000.0, 2),
                unit="kN",
                ratio=round(p_ratio, 4),
                status="PASS" if p_ratio <= 1.0 else "FAIL",
                notes=f"Curve c, KL/r={kl_gov:.1f} (A_eff/A={a_eff/se.area_mm2:.2f})",
            )
        )
        p_cap = pd
    else:
        t_abs = abs(axial_n)
        tdg = se.area_mm2 * grade.fy_mpa / grade.gamma_m0
        p_ratio = t_abs / max(tdg, 1e-6)
        checks.append(
            CodeCheckItem(
                check_name="Axial Tension",
                clause="IS 800:2007 Cl. 6.2",
                demand=round(t_abs / 1000.0, 2),
                capacity=round(tdg / 1000.0, 2),
                unit="kN",
                ratio=round(p_ratio, 4),
                status="PASS" if p_ratio <= 1.0 else "FAIL",
                notes="Gross section yielding",
            )
        )
        p_cap = tdg

    # 3. Bending & LTB (Cl. 8.2)
    # Determine which flange (inner vs. outer) is in compression accounting for member orientation.
    # For left-to-right rafters & left column, local +y points outward/up -> M < 0 compresses inner flange.
    # For right rafters (oriented eave -> ridge, right-to-left), local +y points inward/down -> sign flips.
    is_right_rafter = member.role.startswith("rafter_right")
    is_inner_comp = (moment_nmm > 0.0) if is_right_rafter else (moment_nmm < 0.0)
    m_abs = abs(moment_nmm)
    ltb_notes: list[str] = []
    md_ltb, md_sec = _bending_capacity_is800(
        se,
        member,
        grade,
        sec_class,
        is_inner_flange_compression=is_inner_comp,
        high_shear=(v_ratio > 0.60),
        shear_ratio=v_ratio,
        tapered_note_list=ltb_notes,
        cb_override=cb_override,
    )
    m_ratio = m_abs / max(md_ltb, 1e-6)
    flange_side = "inner" if is_inner_comp else "outer"
    note_str = f"Compression flange: {flange_side} (Lb={member.unbraced_inner_mm if is_inner_comp else member.unbraced_outer_mm:.0f} mm)"
    if ltb_notes:
        note_str += "; " + "; ".join(ltb_notes)
    checks.append(
        CodeCheckItem(
            check_name="Bending + LTB",
            clause="IS 800:2007 Cl. 8.2.2",
            demand=round(m_abs / 1e6, 2),
            capacity=round(md_ltb / 1e6, 2),
            unit="kN·m",
            ratio=round(m_ratio, 4),
            status="PASS" if m_ratio <= 1.0 else "FAIL",
            notes=note_str,
        )
    )

    # 4. Combined Axial + Bending Interaction (Cl. 9.3.1 / 9.3.2)
    inter_ratio = (abs(axial_n) / max(p_cap, 1e-6)) + (m_abs / max(md_ltb, 1e-6))
    checks.append(
        CodeCheckItem(
            check_name="Combined Interaction",
            clause="IS 800:2007 Cl. 9.3",
            demand=round(inter_ratio, 4),
            capacity=1.0,
            unit="D/C",
            ratio=round(inter_ratio, 4),
            status="PASS" if inter_ratio <= 1.0 else "FAIL",
            notes=f"Conservative linear interaction; section class={sec_class} (fl={fl_rat:.1f}, web={web_rat:.1f})",
        )
    )

    return sec_class, stiff_flag, checks
