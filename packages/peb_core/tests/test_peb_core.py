"""Analytical benchmarks, IS code checks, optimizer, and export tests for peb_core."""

from __future__ import annotations

import math

import pytest

from peb_core.design.is800_2007 import classify_section_is800
from peb_core.engine import analyze_model
from peb_core.geometry.frame_builder import BuiltFrame, build_frame, compute_i_section_properties
from peb_core.loads.is_loads import compute_k2, generate_is_loads
from peb_core.model.presets import get_preset_by_id, get_presets
from peb_core.model.schema import (
    MemberDefinition,
    Node2D,
    SubElement,
    TaperedISection,
)
from peb_core.optimizer.plate_optimizer import optimize_model
from peb_core.outputs.bom import export_bom_csv, export_bom_xlsx
from peb_core.outputs.dxf_generator import export_frame_dxf
from peb_core.outputs.pdf_report import export_pdf_report
from peb_core.solver.frame2d import ElementLoad, solve_frame_2d


def _make_single_beam_frame(
    length_mm: float,
    d_start: float,
    d_end: float,
    support_start: str,
    support_end: str,
    n_sub: int = 16,
    angle_rad: float = 0.0,
) -> BuiltFrame:
    nodes: list[Node2D] = []
    node_map: dict[str, Node2D] = {}
    subs: list[SubElement] = []
    dx = length_mm * math.cos(angle_rad) / n_sub
    dy = length_mm * math.sin(angle_rad) / n_sub

    for i in range(n_sub + 1):
        sup = support_start if i == 0 else (support_end if i == n_sub else "none")
        n = Node2D(id=f"N{i}", x_mm=i * dx, y_mm=i * dy, support=sup)  # type: ignore[arg-type]
        nodes.append(n)
        node_map[n.id] = n

    for i in range(n_sub):
        t0 = i / n_sub
        t1 = (i + 1) / n_sub
        d0 = d_start + (d_end - d_start) * t0
        d1 = d_start + (d_end - d_start) * t1
        dm = 0.5 * (d0 + d1)
        props = compute_i_section_properties(dm, 8.0, 200.0, 12.0, 200.0, 12.0)
        subs.append(
            SubElement(
                id=f"S{i}",
                member_id="M1",
                role="beam",
                index=i,
                start_node=f"N{i}",
                end_node=f"N{i+1}",
                length_mm=length_mm / n_sub,
                angle_rad=angle_rad,
                d_start_mm=d0,
                d_end_mm=d1,
                d_mid_mm=dm,
                tw_mm=8.0,
                bf_top_mm=200.0,
                tf_top_mm=12.0,
                bf_bot_mm=200.0,
                tf_bot_mm=12.0,
                **props,
            )
        )

    sec = TaperedISection(d_start_mm=d_start, d_end_mm=d_end, tw_mm=8.0, bf_top_mm=200.0, tf_top_mm=12.0, bf_bot_mm=200.0, tf_bot_mm=12.0)
    m = MemberDefinition(
        id="M1",
        role="beam",
        start_node="N0",
        end_node=f"N{n_sub}",
        section=sec,
        length_mm=length_mm,
        angle_deg=math.degrees(angle_rad),
        unbraced_outer_mm=length_mm,
        unbraced_inner_mm=length_mm,
    )
    return BuiltFrame(nodes, node_map, [m], subs, [0.0], [], length_mm / 2.0, 0.0)


def test_simply_supported_beam_exact_benchmark():
    """Verify deflection, reaction, and bending moment vs 5wL^4/384EI and wL^2/8."""
    L = 6000.0
    E = 200_000.0
    w = 10.0  # N/mm downward
    frame = _make_single_beam_frame(L, 400.0, 400.0, "pinned", "pinned", n_sub=12)
    # Free horizontal translation at right end to match simply-supported roller
    frame.nodes[-1].support = "none"
    el_loads = {se.id: ElementLoad(qy_n_per_mm=-w) for se in frame.sub_elements}
    # Use a 2-step trick: pin both ends (axial is zero for horizontal beam!)
    frame.nodes[-1].support = "pinned"
    sol = solve_frame_2d(frame, e_mpa=E, element_loads=el_loads, enable_p_delta=False)

    iz = frame.sub_elements[0].iz_mm4
    delta_exact = 5.0 * w * (L ** 4) / (384.0 * E * iz)
    m_exact = w * (L ** 2) / 8.0
    r_exact = 0.5 * w * L

    delta_num = abs(sol.nodal_displacements["N6"][1])
    m_num = sol.element_forces["S5"]["m_end"]
    r_num = sol.reactions["N0"][1]

    assert abs(delta_num - delta_exact) / delta_exact < 0.001
    assert abs(m_num - m_exact) / m_exact < 0.001
    assert abs(r_num - r_exact) / r_exact < 0.001


def test_fixed_fixed_beam_exact_benchmark():
    """Verify fixed-end hogging moment -wL^2/12 and mid-span sagging +wL^2/24."""
    L = 6000.0
    E = 200_000.0
    w = 12.0
    frame = _make_single_beam_frame(L, 400.0, 400.0, "fixed", "fixed", n_sub=10)
    el_loads = {se.id: ElementLoad(qy_n_per_mm=-w) for se in frame.sub_elements}
    sol = solve_frame_2d(frame, e_mpa=E, element_loads=el_loads, enable_p_delta=False)

    m_end_exact = -w * (L ** 2) / 12.0
    m_mid_exact = w * (L ** 2) / 24.0
    assert abs(sol.element_forces["S0"]["m_start"] - m_end_exact) / abs(m_end_exact) < 0.001
    assert abs(sol.element_forces["S4"]["m_end"] - m_mid_exact) / m_mid_exact < 0.001


def test_tapered_cantilever_deflection_vs_numerical_integral():
    """Verify stepped sub-element deflection matches exact virtual-work integral < 1%."""
    L = 5000.0
    E = 200_000.0
    P = 50_000.0  # N downward at tip
    d0, d1 = 800.0, 300.0
    frame = _make_single_beam_frame(L, d0, d1, "fixed", "none", n_sub=20)
    sol = solve_frame_2d(frame, e_mpa=E, nodal_loads={"N20": (0.0, -P, 0.0)}, enable_p_delta=False)

    # High-resolution Simpson/midpoint virtual-work integral: int M(x)^2 / (EI(x)) dx / P
    n_int = 2000
    dx = L / n_int
    integral = 0.0
    for k in range(n_int):
        x = (k + 0.5) * dx
        d = d0 + (d1 - d0) * (x / L)
        iz = compute_i_section_properties(d, 8.0, 200.0, 12.0, 200.0, 12.0)["iz_mm4"]
        m_x = P * (L - x)
        integral += (m_x ** 2) / (E * iz) * dx
    delta_exact = integral / P
    delta_num = abs(sol.nodal_displacements["N20"][1])

    assert abs(delta_num - delta_exact) / delta_exact < 0.01


def test_euler_buckling_cantilever_benchmark():
    """Verify generalized eigenvalue alpha_cr matches Euler P_cr = pi^2*EI / (4L^2) < 1%."""
    L = 6000.0
    E = 200_000.0
    P_ref = 100_000.0
    frame = _make_single_beam_frame(L, 300.0, 300.0, "fixed", "none", n_sub=12, angle_rad=math.pi / 2.0)
    sol = solve_frame_2d(
        frame,
        e_mpa=E,
        nodal_loads={"N12": (0.0, -P_ref, 0.0)},
        enable_p_delta=True,
        compute_buckling_factor=True,
    )
    iz = frame.sub_elements[0].iz_mm4
    p_cr_exact = (math.pi ** 2) * E * iz / (4.0 * L * L)
    alpha_exact = p_cr_exact / P_ref

    assert sol.elastic_critical_factor is not None
    assert abs(sol.elastic_critical_factor - alpha_exact) / alpha_exact < 0.01


def test_is_wind_k2_and_section_classification():
    assert math.isclose(compute_k2(10.0, 2), 1.00, rel_tol=1e-4)
    assert math.isclose(compute_k2(15.0, 2), 1.05, rel_tol=1e-4)
    assert math.isclose(compute_k2(12.5, 2), 1.025, rel_tol=1e-4)

    cls_p, _, _ = classify_section_is800(dw_mm=300, tw_mm=8, bf_mm=160, tf_mm=12, fy_mpa=250)
    assert cls_p == "plastic"

    cls_s, _, _ = classify_section_is800(dw_mm=1000, tw_mm=5, bf_mm=200, tf_mm=10, fy_mpa=350)
    assert cls_s == "slender"


def test_full_preset_analysis_and_bom_mass_conservation():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=True)

    # Analytical volume mass check vs BOM sum
    frame = build_frame(model)
    vol_m3 = sum(se.area_mm2 * se.length_mm for se in frame.sub_elements) * 1e-9
    analytical_frame_kg = vol_m3 * model.meta.steel_grade.density_kg_m3

    assert abs(res.bom.frame_weight_kg - analytical_frame_kg) / analytical_frame_kg < 0.0005
    assert len(res.station_results) == len(frame.sub_elements)
    assert len(res.member_summaries) == len(frame.members)
    assert res.wind_summary.pd_kpa > 0.5
    assert res.elastic_critical_factor is not None and res.elastic_critical_factor > 1.0


def test_all_presets_run_cleanly():
    for pid, preset in get_presets().items():
        res = analyze_model(preset, compute_buckling=False)
        assert res.bom.frame_weight_kg > 500.0, f"Unexpected weight for {pid}"
        assert res.max_strength_ratio > 0.1


def test_optimizer_achieves_feasible_design():
    model = get_preset_by_id("warehouse_18x36")
    opt = optimize_model(model, max_iterations=20)
    assert opt.iterations_run >= 1
    assert len(opt.history) >= 2
    assert opt.analysis.bom.frame_weight_kg == opt.optimized_frame_weight_kg
    # Should stay feasible or improve feasibility
    assert opt.analysis.max_strength_ratio <= 1.0


def test_exports_produce_valid_artifacts():
    model = get_preset_by_id("warehouse_24x45")
    res = analyze_model(model, compute_buckling=True)

    csv_bytes = export_bom_csv(res.bom)
    assert b"Mark,Member Role" in csv_bytes

    xlsx_bytes = export_bom_xlsx(res.bom, project_name=model.meta.name)
    assert xlsx_bytes[:2] == b"PK"  # ZIP magic header

    dxf_bytes = export_frame_dxf(model, res)
    assert b"STEEL_OUTLINE" in dxf_bytes
    assert b"SECTION" in dxf_bytes

    pdf_bytes = export_pdf_report(model, res)
    assert pdf_bytes[:4] == b"%PDF"
