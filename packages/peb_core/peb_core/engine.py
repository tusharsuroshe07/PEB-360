"""High-level analysis orchestrator combining geometry, IS loads, FEA, checks, and BOM."""

from __future__ import annotations

from collections import defaultdict

from .civil.foundations import design_isolated_footing
from .codes.registry import get_code_metadata
from .connections.designer import design_frame_connections
from .design.is800_2007 import compute_tapered_cb
from .design.multi_code import check_sub_element_by_code
from .geometry.frame_builder import build_frame
from .lateral.bracing_endwall import design_lateral_system
from .loads.multi_code_loads import generate_loads_for_code, get_combinations_for_code
from .modules.accessories import AccessoriesConfig, design_warehouse_accessories
from .solver.frame3d_warping import solve_building_3d_warping
from .model.schema import (
    AnalysisResult,
    LoadCaseResult,
    MemberSummary,
    ProjectModel,
    ServiceabilityResult,
    StationResult,
)
from .outputs.bom import compute_bom
from .outputs.full_bom import compute_full_building_bom
from .solver.frame2d import ElementLoad, solve_frame_2d


def analyze_model(
    model: ProjectModel,
    compute_buckling: bool = True,
    fast_mode: bool = False,
) -> AnalysisResult:
    """Execute complete PEB frame analysis, IS 800 checks, serviceability, and BOM."""
    frame = build_frame(model)
    grade = model.meta.steel_grade
    pinned_ids = {m.id for m in frame.members if m.is_pinned_both_ends}
    if getattr(model.geometry, "release_ridge_hinge", False):
        # Optional 3-hinged portal behavior (releases both end moments on mid rafters meeting ridge)
        for m in frame.members:
            if m.end_node == "N_RIDGE" and m.role in ("rafter_left_mid", "rafter_right_mid"):
                pinned_ids.add(m.id)
    member_map = {m.id: m for m in frame.members}

    primary_code = model.meta.primary_code
    load_code = model.meta.load_code
    primary_meta = get_code_metadata(primary_code)
    load_meta = get_code_metadata(load_code)
    ec3_annex = getattr(model.meta, "ec3_national_annex", "EU")
    primary_label = f"{primary_meta.short_name}-{ec3_annex}" if primary_code == "EC3" else primary_meta.short_name
    active_pack_label = f"{primary_label} ({primary_meta.philosophy}) + {load_meta.short_name} + {model.meta.cold_formed_code} + {model.meta.joist_code}"

    primary_loads, wind_summary, seismic_summary, load_arrows = generate_loads_for_code(model, frame)
    combo_defs = get_combinations_for_code(
        load_code,
        include_seismic=model.loads.seismic.enabled,
        primary_names=set(primary_loads.keys()),
    )

    load_case_results: list[LoadCaseResult] = []
    solver_warnings: list[str] = []
    min_alpha_cr: float | None = None
    max_p_delta_amp = 1.0

    # Optional vertical soil spring stiffness at supports (1 kN/m == 1 N/mm)
    soil_ky_n_mm = getattr(model.geometry, "soil_spring_ky_kn_per_m", None)

    # Solve primary cases (skipped in fast_mode during optimization trials)
    if not fast_mode:
        for pname, pset in primary_loads.items():
            sol = solve_frame_2d(
                frame,
                e_mpa=grade.e_mpa,
                element_loads=pset.element_loads,
                nodal_loads=pset.nodal_loads,
                pinned_member_ids=pinned_ids,
                enable_p_delta=False,
                soil_spring_ky_n_per_mm=soil_ky_n_mm,
            )
            load_case_results.append(
                LoadCaseResult(
                    name=pname,
                    category="primary",
                    description=pset.description,
                    nodal_displacements=sol.nodal_displacements,
                    reactions=sol.reactions,
                    element_forces=sol.element_forces,
                    p_delta_iterations=1,
                    p_delta_converged=True,
                )
            )

    # Solve all ULS and SLS combinations (with P-Delta on ULS)
    uls_results: list[LoadCaseResult] = []
    sls_results: list[LoadCaseResult] = []

    for cdef in combo_defs:
        c_elem: dict[str, ElementLoad] = {}
        c_nodal: dict[str, tuple[float, float, float]] = defaultdict(lambda: (0.0, 0.0, 0.0))

        for pname, fac in cdef.factors.items():
            pset = primary_loads.get(pname)
            if pset is None:
                continue
            for sid, el in pset.element_loads.items():
                if sid in c_elem:
                    c_elem[sid].qx_n_per_mm += fac * el.qx_n_per_mm
                    c_elem[sid].qy_n_per_mm += fac * el.qy_n_per_mm
                else:
                    c_elem[sid] = ElementLoad(
                        qx_n_per_mm=fac * el.qx_n_per_mm,
                        qy_n_per_mm=fac * el.qy_n_per_mm,
                    )
            for nid, (fx, fy, mz) in pset.nodal_loads.items():
                ox, oy, oz = c_nodal[nid]
                c_nodal[nid] = (ox + fac * fx, oy + fac * fy, oz + fac * mz)

        is_uls = cdef.category == "uls_combo"
        do_buck = compute_buckling and is_uls and (cdef == combo_defs[0])

        sol = solve_frame_2d(
            frame,
            e_mpa=grade.e_mpa,
            element_loads=c_elem,
            nodal_loads=dict(c_nodal),
            pinned_member_ids=pinned_ids,
            enable_p_delta=(model.enable_p_delta and is_uls and not fast_mode),
            compute_buckling_factor=do_buck,
            soil_spring_ky_n_per_mm=soil_ky_n_mm,
        )

        if sol.elastic_critical_factor is not None:
            if min_alpha_cr is None or sol.elastic_critical_factor < min_alpha_cr:
                min_alpha_cr = sol.elastic_critical_factor
            if sol.elastic_critical_factor > 1.0:
                amp = 1.0 / (1.0 - 1.0 / sol.elastic_critical_factor)
                max_p_delta_amp = max(max_p_delta_amp, amp)

        for w in sol.warnings:
            msg = f"[{cdef.name}] {w}"
            if msg not in solver_warnings:
                solver_warnings.append(msg)

        desc = " + ".join(f"{fac:g}*{k}" for k, fac in cdef.factors.items())
        lcr = LoadCaseResult(
            name=cdef.name,
            category=cdef.category,  # type: ignore[arg-type]
            description=desc,
            nodal_displacements=sol.nodal_displacements,
            reactions=sol.reactions,
            element_forces=sol.element_forces,
            p_delta_iterations=sol.p_delta_iterations,
            p_delta_converged=sol.p_delta_converged,
        )
        load_case_results.append(lcr)
        if is_uls:
            uls_results.append(lcr)
        else:
            sls_results.append(lcr)

    # Evaluate IS 800 / multi-code checks across all ULS combos for every sub-element
    station_results: list[StationResult] = []
    member_worst: dict[str, tuple[float, str, str, bool]] = {}
    member_subs: dict[str, list] = defaultdict(list)
    for se_tmp in frame.sub_elements:
        member_subs[se_tmp.member_id].append(se_tmp)

    for se in frame.sub_elements:
        member = member_map[se.member_id]
        n0 = frame.node_map[se.start_node]
        n1 = frame.node_map[se.end_node]

        best_ratio = -1.0
        best_tuple = None

        # Precompute exact F1-1 moment gradient Cb * DG25 taper modifier per (member, combo)
        cb_map: dict[str, float] = {}
        subs_m = member_subs[se.member_id]
        for lcr in uls_results:
            m_pts = [lcr.element_forces[s.id]["m_mid"] for s in subs_m]
            m0 = lcr.element_forces[subs_m[0].id]["m_start"]
            m_end = lcr.element_forces[subs_m[-1].id]["m_end"]
            q1 = m_pts[max(0, len(m_pts) // 4)]
            qm = m_pts[len(m_pts) // 2]
            q3 = m_pts[min(len(m_pts) - 1, (3 * len(m_pts)) // 4)]
            cb_val, _ = compute_tapered_cb(m0, q1, qm, q3, m_end, member.section.d_start_mm, member.section.d_end_mm)
            cb_map[lcr.name] = cb_val

        for lcr in uls_results:
            ef = lcr.element_forces[se.id]
            # Evaluate worst envelope position across start, mid, end of sub-element
            positions = [
                (ef["n_start"], ef["v_start"], ef["m_start"]),
                (ef["n_mid"], ef["v_mid"], ef["m_mid"]),
                (ef["n_end"], ef["v_end"], ef["m_end"]),
            ]
            for ax, sh, mo in positions:
                sec_cls, stiff_flag, checks = check_sub_element_by_code(
                    primary_code,
                    se,
                    member,
                    grade,
                    ax,
                    sh,
                    mo,
                    cb_override=cb_map[lcr.name],
                    ec3_national_annex=ec3_annex,
                )
                max_r = max(c.ratio for c in checks)
                if max_r > best_ratio:
                    best_ratio = max_r
                    best_tuple = (lcr.name, sec_cls, stiff_flag, ax, sh, mo, checks)

        assert best_tuple is not None
        gov_combo, sec_cls, stiff_flag, ax, sh, mo, checks = best_tuple
        gov_check_item = max(checks, key=lambda c: c.ratio)

        station_results.append(
            StationResult(
                sub_element_id=se.id,
                member_id=se.member_id,
                role=se.role,
                x_start_mm=n0.x_mm,
                y_start_mm=n0.y_mm,
                x_end_mm=n1.x_mm,
                y_end_mm=n1.y_mm,
                d_mid_mm=round(se.d_mid_mm, 1),
                total_depth_mid_mm=round(se.total_depth_mid_mm, 1),
                section_class=sec_cls,  # type: ignore[arg-type]
                governing_combo=gov_combo,
                axial_n=round(ax, 1),
                shear_n=round(sh, 1),
                moment_nmm=round(mo, 1),
                max_ratio=round(best_ratio, 4),
                status="PASS" if best_ratio <= 1.0 else "FAIL",
                requires_web_stiffener=stiff_flag,
                checks=checks,
            )
        )

        prev = member_worst.get(se.member_id)
        if prev is None or best_ratio > prev[0]:
            member_worst[se.member_id] = (best_ratio, gov_combo, gov_check_item.check_name, stiff_flag)
        elif stiff_flag and not prev[3]:
            member_worst[se.member_id] = (prev[0], prev[1], prev[2], True)

    # Member mass summaries
    member_mass: dict[str, float] = defaultdict(float)
    for se in frame.sub_elements:
        member_mass[se.member_id] += (se.area_mm2 * se.length_mm * 1e-9) * grade.density_kg_m3

    member_summaries: list[MemberSummary] = []
    for m in frame.members:
        mr, mc, mchk, mstiff = member_worst[m.id]
        member_summaries.append(
            MemberSummary(
                member_id=m.id,
                role=m.role,
                max_ratio=round(mr, 4),
                governing_combo=mc,
                governing_check=mchk,
                status="PASS" if mr <= 1.0 else "FAIL",
                mass_kg=round(member_mass[m.id], 1),
                requires_web_stiffener=mstiff,
            )
        )

    # Serviceability checks (SLS)
    eave_h = max(model.geometry.eave_height_left_mm, model.geometry.eave_height_right_mm)
    allow_sway = eave_h / model.serviceability.sway_denominator
    allow_roof = model.geometry.span_mm / model.serviceability.roof_deflection_denominator

    max_sway = 0.0
    sway_combo = ""
    max_roof_def = 0.0
    roof_combo = ""

    for lcr in sls_results:
        sw_l = abs(lcr.nodal_displacements["N_EL"][0])
        sw_r = abs(lcr.nodal_displacements["N_ER"][0])
        sw = max(sw_l, sw_r)
        if sw >= max_sway:
            max_sway = sw
            sway_combo = lcr.name

        if "N_RIDGE" in lcr.nodal_displacements:
            rd = abs(lcr.nodal_displacements["N_RIDGE"][1])
        else:
            rafter_nodes = {se.start_node for se in frame.sub_elements if se.role.startswith("rafter_")} | {
                se.end_node for se in frame.sub_elements if se.role.startswith("rafter_")
            }
            rd = max((abs(lcr.nodal_displacements[nid][1]) for nid in rafter_nodes if nid in lcr.nodal_displacements), default=0.0)
        if rd >= max_roof_def:
            max_roof_def = rd
            roof_combo = lcr.name

    sway_ratio = max_sway / allow_sway
    roof_ratio = max_roof_def / allow_roof
    svc = ServiceabilityResult(
        eave_sway_mm=round(max_sway, 2),
        allowable_sway_mm=round(allow_sway, 2),
        sway_ratio=round(sway_ratio, 4),
        sway_governing_combo=sway_combo,
        sway_status="PASS" if sway_ratio <= 1.0 else "FAIL",
        apex_deflection_mm=round(max_roof_def, 2),
        allowable_roof_deflection_mm=round(allow_roof, 2),
        roof_deflection_ratio=round(roof_ratio, 4),
        roof_governing_combo=roof_combo,
        roof_status="PASS" if roof_ratio <= 1.0 else "FAIL",
    )

    max_str = max(sr.max_ratio for sr in station_results)
    max_svc = max(sway_ratio, roof_ratio)
    gov_station = max(station_results, key=lambda sr: sr.max_ratio)
    overall_pass = max_str <= 1.0 and max_svc <= 1.0

    if min_alpha_cr is not None and min_alpha_cr < 10.0:
        solver_warnings.append(
            f"Sway-sensitive frame: elastic critical factor alpha_cr={min_alpha_cr:.2f} < 10 (P-Delta active)."
        )

    if soil_ky_n_mm is not None and soil_ky_n_mm > 0.0:
        max_settle_mm = 0.0
        support_ids = [n.id for n in frame.nodes if n.support != "none"]
        for lcr in sls_results:
            for sid in support_ids:
                max_settle_mm = max(max_settle_mm, abs(lcr.nodal_displacements[sid][1]))
        if max_settle_mm > 25.0:
            solver_warnings.append(
                f"Flexible base settlement: max SLS vertical support displacement {max_settle_mm:.1f} mm > 25 mm (soil spring Ky={soil_ky_n_mm:,.0f} kN/m)."
            )

    bom = compute_bom(model, frame)
    conn_res = None
    lat_res = None
    fdn_res = None
    full_bom_res = None
    s3d_dict = None
    acc_dict = None
    if not fast_mode:
        conn_res = design_frame_connections(
            model,
            frame.members,
            frame.sub_elements,
            uls_results,
            cfg=model.connection_config,
        )
        lat_res = design_lateral_system(model, frame, wind_summary)
        fdn_res = design_isolated_footing(
            model,
            sls_results,
            uls_results,
            conn_res,
            num_frames=bom.num_frames,
        )
        acc_cfg = AccessoriesConfig(**model.accessories_config.model_dump())
        acc = design_warehouse_accessories(model, frame, cfg=acc_cfg)
        acc_dict = acc.model_dump()
        full_bom_res = compute_full_building_bom(
            model,
            frame,
            bom,
            conn_res,
            lat_res,
            fdn_res,
            accessories=acc_dict,
        )
        s3d = solve_building_3d_warping(
            model,
            frame,
            lateral=lat_res,
            long_wind_kn=lat_res.longitudinal_wind_force_kn,
        )
        s3d_dict = s3d.model_dump()

    return AnalysisResult(
        project_name=model.meta.name,
        code_pack=active_pack_label,
        status="PASS" if overall_pass else "FAIL",
        max_strength_ratio=round(max_str, 4),
        max_serviceability_ratio=round(max_svc, 4),
        governing_combo=gov_station.governing_combo,
        elastic_critical_factor=round(min_alpha_cr, 2) if min_alpha_cr is not None else None,
        p_delta_amplification_est=round(max_p_delta_amp, 3),
        solver_warnings=solver_warnings,
        wind_summary=wind_summary,
        seismic_summary=seismic_summary,
        serviceability=svc,
        nodes=frame.nodes,
        members=frame.members,
        sub_elements=frame.sub_elements,
        station_results=station_results,
        member_summaries=member_summaries,
        load_cases=load_case_results,
        load_arrows=load_arrows,
        secondary_members_3d=frame.secondary_members_3d,
        bom=bom,
        connections=conn_res,
        lateral=lat_res,
        foundation=fdn_res,
        full_bom=full_bom_res,
        solver_3d=s3d_dict,
        accessories=acc_dict,
        frame_z_positions_mm=frame.frame_z_positions_mm,
    )
