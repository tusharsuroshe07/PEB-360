"""Closed-form textbook & equilibrium verification suite for ``peb_core``.

Every benchmark runs LIVE through the production 2D Direct Stiffness FEA solver
(``solve_frame_2d``), buckling eigensolver, and ``compute_tapered_cb`` — comparing
computed results against exact analytical structural mechanics formulas.
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel

from ..design.is800_2007 import compute_tapered_cb
from ..geometry.frame_builder import BuiltFrame, build_frame, compute_i_section_properties
from ..loads.multi_code_loads import generate_loads_for_code
from ..model.schema import MemberDefinition, Node2D, ProjectModel, SubElement, TaperedISection
from ..solver.frame2d import ElementLoad, solve_frame_2d


class BenchmarkCheckItem(BaseModel):
    id: str
    category: Literal["analytical_fea", "buckling", "code_formula", "model_equilibrium"]
    name: str
    reference_source: str
    metric: str
    computed: float
    expected: float
    unit: str
    error_pct: float
    tolerance_pct: float
    status: Literal["PASS", "FAIL"]
    notes: str = ""


class ValidationReport(BaseModel):
    overall_status: Literal["PASS", "FAIL"]
    passed_count: int
    total_count: int
    max_error_pct: float
    checks: list[BenchmarkCheckItem]
    disclaimer: str = (
        "Closed-form benchmarks verify the stiffness matrix, bending/shear/axial recovery, "
        "buckling eigensolver, and global static equilibrium. For construction/fabrication, "
        "cross-check the exported .std file in STAAD.Pro / SAP2000 and obtain a licensed "
        "structural engineer's stamp."
    )


def _prismatic_sub(
    sid: str,
    mid: str,
    n0: Node2D,
    n1: Node2D,
    sec: TaperedISection,
    role: str = "beam",
) -> SubElement:
    dx = n1.x_mm - n0.x_mm
    dy = n1.y_mm - n0.y_mm
    length = math.hypot(dx, dy)
    angle = math.atan2(dy, dx)
    props = compute_i_section_properties(
        dw=sec.d_start_mm,
        tw=sec.tw_mm,
        bf_top=sec.bf_top_mm,
        tf_top=sec.tf_top_mm,
        bf_bot=sec.bf_bot_mm,
        tf_bot=sec.tf_bot_mm,
    )
    return SubElement(
        id=sid,
        member_id=mid,
        role=role,
        index=0,
        start_node=n0.id,
        end_node=n1.id,
        length_mm=length,
        angle_rad=angle,
        d_start_mm=sec.d_start_mm,
        d_end_mm=sec.d_end_mm,
        tw_mm=sec.tw_mm,
        bf_top_mm=sec.bf_top_mm,
        tf_top_mm=sec.tf_top_mm,
        bf_bot_mm=sec.bf_bot_mm,
        tf_bot_mm=sec.tf_bot_mm,
        d_mid_mm=sec.d_start_mm,
        area_mm2=props["area_mm2"],
        iz_mm4=props["iz_mm4"],
        iy_mm4=props["iy_mm4"],
        av_mm2=props["av_mm2"],
        zez_top_mm3=props["zez_top_mm3"],
        zez_bot_mm3=props["zez_bot_mm3"],
        zpz_mm3=props["zpz_mm3"],
        j_mm4=props["j_mm4"],
        iw_mm6=props["iw_mm6"],
        ry_mm=props["ry_mm"],
        rz_mm=props["rz_mm"],
        y_na_mm=props["y_na_mm"],
        total_depth_mid_mm=props["total_depth_mid_mm"],
        self_weight_n_per_mm=0.0,
    )


def _make_frame(nodes: list[Node2D], subs: list[SubElement], sec: TaperedISection) -> BuiltFrame:
    nm = {n.id: n for n in nodes}
    mems = [
        MemberDefinition(
            id=sub.member_id,
            role=sub.role,
            start_node=sub.start_node,
            end_node=sub.end_node,
            section=sec,
            length_mm=sub.length_mm,
            angle_deg=math.degrees(sub.angle_rad),
            unbraced_outer_mm=sub.length_mm,
            unbraced_inner_mm=sub.length_mm,
        )
        for sub in subs
    ]
    return BuiltFrame(
        nodes=nodes,
        node_map=nm,
        members=mems,
        sub_elements=subs,
        frame_z_positions_mm=[0.0],
        secondary_members_3d=[],
        ridge_x_mm=0.0,
        ridge_y_mm=0.0,
    )


def _check_item(
    cid: str,
    category: Literal["analytical_fea", "buckling", "code_formula", "model_equilibrium"],
    name: str,
    ref: str,
    metric: str,
    computed: float,
    expected: float,
    unit: str,
    tol_pct: float = 0.5,
    notes: str = "",
) -> BenchmarkCheckItem:
    denom = max(abs(expected), 1e-9)
    err_pct = abs(computed - expected) / denom * 100.0 if abs(expected) > 1e-9 else abs(computed) * 100.0
    return BenchmarkCheckItem(
        id=cid,
        category=category,
        name=name,
        reference_source=ref,
        metric=metric,
        computed=round(computed, 3),
        expected=round(expected, 3),
        unit=unit,
        error_pct=round(err_pct, 4),
        tolerance_pct=tol_pct,
        status="PASS" if err_pct <= tol_pct else "FAIL",
        notes=notes,
    )


def run_validation_report(model: ProjectModel | None = None) -> ValidationReport:
    """Execute closed-form analytical benchmarks + optional active-model equilibrium audit."""
    E = 200_000.0  # MPa
    sec = TaperedISection(
        d_start_mm=400.0,
        d_end_mm=400.0,
        tw_mm=8.0,
        bf_top_mm=200.0,
        tf_top_mm=12.0,
        bf_bot_mm=200.0,
        tf_bot_mm=12.0,
    )
    props = compute_i_section_properties(400.0, 8.0, 200.0, 12.0, 200.0, 12.0)
    Iz = props["iz_mm4"]
    checks: list[BenchmarkCheckItem] = []

    # 1. Cantilever beam with tip point load P = 50 kN, L = 5 m
    L1 = 5000.0
    P1 = 50_000.0
    n0 = Node2D(id="N0", x_mm=0.0, y_mm=0.0, support="fixed", role="base")
    n1 = Node2D(id="N1", x_mm=L1, y_mm=0.0, support="none", role="tip")
    s1 = _prismatic_sub("S1", "M1", n0, n1, sec)
    out1 = solve_frame_2d(_make_frame([n0, n1], [s1], sec), E, nodal_loads={"N1": (0.0, -P1, 0.0)}, enable_p_delta=False)
    d1_ref = (P1 * L1**3) / (3.0 * E * Iz)
    m1_ref = P1 * L1 / 1e6  # kN·m
    checks.append(
        _check_item(
            "BM-01",
            "analytical_fea",
            "Cantilever Beam (Tip Load)",
            "Euler-Bernoulli: δ = PL³/3EI",
            "Tip Deflection",
            abs(out1.nodal_displacements["N1"][1]),
            d1_ref,
            "mm",
            tol_pct=0.1,
        )
    )
    checks.append(
        _check_item(
            "BM-02",
            "analytical_fea",
            "Cantilever Beam (Tip Load)",
            "Statics: M = P·L",
            "Base Moment",
            abs(out1.reactions["N0"][2]) / 1e6,
            m1_ref,
            "kN·m",
            tol_pct=0.1,
        )
    )

    # 2. Simply supported beam with UDL w = 20 kN/m, L = 8 m (2 sub-elements for mid-node)
    L2 = 8000.0
    w2 = 20.0  # N/mm == 20 kN/m
    a0 = Node2D(id="A0", x_mm=0.0, y_mm=0.0, support="pinned", role="left")
    a1 = Node2D(id="A1", x_mm=L2 * 0.5, y_mm=0.0, support="none", role="mid")
    a2 = Node2D(id="A2", x_mm=L2, y_mm=0.0, support="pinned", role="right")
    sa = _prismatic_sub("SA", "MA", a0, a1, sec)
    sb = _prismatic_sub("SB", "MB", a1, a2, sec)
    out2 = solve_frame_2d(
        _make_frame([a0, a1, a2], [sa, sb], sec),
        E,
        element_loads={"SA": ElementLoad(qy_n_per_mm=-w2), "SB": ElementLoad(qy_n_per_mm=-w2)},
        enable_p_delta=False,
    )
    d2_ref = (5.0 * w2 * L2**4) / (384.0 * E * Iz)
    m2_ref = (w2 * L2**2) / 8.0 / 1e6
    checks.append(
        _check_item(
            "BM-03",
            "analytical_fea",
            "Simply Supported Beam (UDL)",
            "Euler-Bernoulli: δ = 5wL⁴/384EI",
            "Midspan Deflection",
            abs(out2.nodal_displacements["A1"][1]),
            d2_ref,
            "mm",
            tol_pct=0.1,
        )
    )
    checks.append(
        _check_item(
            "BM-04",
            "analytical_fea",
            "Simply Supported Beam (UDL)",
            "Statics: M_mid = wL²/8",
            "Midspan Moment",
            abs(out2.element_forces["SA"]["m_end"]) / 1e6,
            m2_ref,
            "kN·m",
            tol_pct=0.1,
        )
    )

    # 3. Fixed-fixed beam with UDL w = 24 kN/m, L = 6 m (2 sub-elements)
    L3 = 6000.0
    w3 = 24.0
    f0 = Node2D(id="F0", x_mm=0.0, y_mm=0.0, support="fixed", role="left")
    f1 = Node2D(id="F1", x_mm=L3 * 0.5, y_mm=0.0, support="none", role="mid")
    f2 = Node2D(id="F2", x_mm=L3, y_mm=0.0, support="fixed", role="right")
    sf1 = _prismatic_sub("SF1", "MF1", f0, f1, sec)
    sf2 = _prismatic_sub("SF2", "MF2", f1, f2, sec)
    out3 = solve_frame_2d(
        _make_frame([f0, f1, f2], [sf1, sf2], sec),
        E,
        element_loads={"SF1": ElementLoad(qy_n_per_mm=-w3), "SF2": ElementLoad(qy_n_per_mm=-w3)},
        enable_p_delta=False,
    )
    d3_ref = (w3 * L3**4) / (384.0 * E * Iz)
    m3_end_ref = (w3 * L3**2) / 12.0 / 1e6
    checks.append(
        _check_item(
            "BM-05",
            "analytical_fea",
            "Fixed-Fixed Beam (UDL)",
            "Euler-Bernoulli: δ = wL⁴/384EI",
            "Midspan Deflection",
            abs(out3.nodal_displacements["F1"][1]),
            d3_ref,
            "mm",
            tol_pct=0.1,
        )
    )
    checks.append(
        _check_item(
            "BM-06",
            "analytical_fea",
            "Fixed-Fixed Beam (UDL)",
            "Roark / Indeterminate: M_end = wL²/12",
            "Fixed-End Moment",
            abs(out3.reactions["F0"][2]) / 1e6,
            m3_end_ref,
            "kN·m",
            tol_pct=0.1,
        )
    )

    # 4. Euler column buckling eigenvalue (fixed-free cantilever, 4 elements)
    L4 = 6000.0
    P_ref_applied = 100_000.0  # 100 kN reference axial load
    bnodes = [
        Node2D(id=f"B{i}", x_mm=0.0, y_mm=L4 * i / 4.0, support="fixed" if i == 0 else "none", role="col")
        for i in range(5)
    ]
    bsubs = [_prismatic_sub(f"BS{i}", f"BM{i}", bnodes[i], bnodes[i + 1], sec, role="column") for i in range(4)]
    out4 = solve_frame_2d(
        _make_frame(bnodes, bsubs, sec),
        E,
        nodal_loads={"B4": (0.0, -P_ref_applied, 0.0)},
        enable_p_delta=False,
        compute_buckling_factor=True,
    )
    p_cr_euler = (math.pi**2 * E * Iz) / (2.0 * L4) ** 2 / 1000.0  # kN (K=2 for fixed-free)
    p_cr_fea = (out4.elastic_critical_factor or 0.0) * (P_ref_applied / 1000.0)
    checks.append(
        _check_item(
            "BK-01",
            "buckling",
            "Fixed-Free Column Euler Buckling",
            "Euler: Pcr = π²EI / (2L)²",
            "Critical Load Pcr",
            p_cr_fea,
            p_cr_euler,
            "kN",
            tol_pct=1.0,
            notes="4-element consistent geometric stiffness matrix",
        )
    )

    # 5. AISC F1-1 uniform moment Cb and DG25 taper check
    cb_unif, b_unif = compute_tapered_cb(100.0, 100.0, 100.0, 100.0, 100.0, 500.0, 500.0)
    checks.append(
        _check_item(
            "CF-01",
            "code_formula",
            "AISC F1-1 Uniform Moment Factor",
            "AISC 360 F1-1 / DG25",
            "Cb (uniform M)",
            cb_unif,
            1.0,
            "—",
            tol_pct=0.01,
            notes=f"Prismatic taper factor B={b_unif:.3f}",
        )
    )
    cb_rev, b_rev = compute_tapered_cb(100.0, 50.0, 0.0, -50.0, -100.0, 500.0, 500.0)
    checks.append(
        _check_item(
            "CF-02",
            "code_formula",
            "AISC F1-1 Reverse Curvature Cb",
            "AISC 360 F1-1 (capped 2.27)",
            "Cb (linear reverse)",
            cb_rev,
            2.27,
            "—",
            tol_pct=0.01,
            notes=f"Exact formula gives 2.50, clamped to 2.27; B={b_rev:.3f}",
        )
    )

    # 6. Global static equilibrium audit on the active PEB building model (DL & WL)
    if model is not None:
        frame = build_frame(model)
        primary_sets, _, _, _ = generate_loads_for_code(model, frame)
        for lc_key, label in (("DL", "Active Model Equilibrium (DL)"), ("WL_0_CPI_POS", "Active Model Equilibrium (WL 0°)")):
            pset = primary_sets.get(lc_key)
            if not pset:
                continue
            out_m = solve_frame_2d(
                frame,
                e_mpa=model.meta.steel_grade.e_mpa,
                element_loads=pset.element_loads,
                nodal_loads=pset.nodal_loads,
                enable_p_delta=False,
            )
            # Sum applied global Fx, Fy from element UDLs + nodal loads
            app_fx = sum(v[0] for v in pset.nodal_loads.values())
            app_fy = sum(v[1] for v in pset.nodal_loads.values())
            for se in frame.sub_elements:
                el = pset.element_loads.get(se.id)
                if not el:
                    continue
                c = math.cos(se.angle_rad)
                s = math.sin(se.angle_rad)
                gx = el.qx_n_per_mm * c - el.qy_n_per_mm * s
                gy = el.qx_n_per_mm * s + el.qy_n_per_mm * c
                app_fx += gx * se.length_mm
                app_fy += gy * se.length_mm
            rx = sum(r[0] for r in out_m.reactions.values())
            ry = sum(r[1] for r in out_m.reactions.values())

            if lc_key == "DL":
                checks.append(
                    _check_item(
                        "EQ-01",
                        "model_equilibrium",
                        label,
                        "Global ΣFy = 0",
                        "Vertical Reaction ΣRy",
                        ry / 1000.0,
                        -app_fy / 1000.0,
                        "kN",
                        tol_pct=0.05,
                        notes=f"Imbalance = {(ry + app_fy) / 1000.0:.4f} kN",
                    )
                )
            else:
                checks.append(
                    _check_item(
                        "EQ-02",
                        "model_equilibrium",
                        label,
                        "Global ΣFx = 0",
                        "Horizontal Reaction ΣRx",
                        rx / 1000.0,
                        -app_fx / 1000.0,
                        "kN",
                        tol_pct=0.05,
                        notes=f"Imbalance = {(rx + app_fx) / 1000.0:.4f} kN",
                    )
                )

    passed = sum(1 for c in checks if c.status == "PASS")
    max_err = max((c.error_pct for c in checks), default=0.0)
    return ValidationReport(
        overall_status="PASS" if passed == len(checks) else "FAIL",
        passed_count=passed,
        total_count=len(checks),
        max_error_pct=round(max_err, 4),
        checks=checks,
    )
