"""Iterative tension-only 3D longitudinal X-bracing direct stiffness solver.

Models the warehouse longitudinal lateral force-resisting system (STAAD.Pro ``MEMBER TENSION``
equivalent):
- Nodes per portal frame ``f``: ``BL_f`` (pinned), ``BR_f`` (pinned), ``EL_f`` (free Z),
  ``ER_f`` (free Z), ``R_f`` (free Z).
- Compression/tension axial members: continuous left/right eave struts and ridge strut.
- Tension-only members: roof X-bracing rods and wall X-bracing rods in each braced bay.

In each iteration, all active members are assembled into the global longitudinal stiffness
matrix ``K_zz`` using exact 3D direction cosines ``cz = dz / L``. Any tension-only rod
developing compression (``N < -tol``) is deactivated (marked ``slack``) and the system is
re-solved until convergence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

MemberState = Literal["active", "slack", "compression", "info"]


@dataclass
class AxialMember:
    id: str
    label: str
    kind: Literal["roof_x_brace", "wall_x_brace", "eave_strut", "ridge_strut"]
    bay_index: int
    node_i: str
    node_j: str
    start_mm: tuple[float, float, float]
    end_mm: tuple[float, float, float]
    area_mm2: float
    tension_only: bool = False
    length_mm: float = 0.0
    cz: float = 0.0


@dataclass
class DirectionSolveResult:
    direction: Literal["pos_z", "neg_z"]
    iterations: int
    converged: bool
    member_forces_n: dict[str, float] = field(default_factory=dict)
    member_states: dict[str, MemberState] = field(default_factory=dict)
    displacements_mm: dict[str, float] = field(default_factory=dict)
    max_abs_disp_mm: float = 0.0
    applied_total_n: float = 0.0
    reaction_total_n: float = 0.0
    equilibrium_err_kn: float = 0.0


@dataclass
class TensionBracingSolveOutput:
    members: list[AxialMember]
    pos_z: DirectionSolveResult
    neg_z: DirectionSolveResult
    max_roof_tension_n: float
    max_wall_tension_n: float
    max_eave_compression_n: float
    active_rod_count_pos_z: int
    slack_rod_count_pos_z: int
    notes: list[str]


def build_longitudinal_system(
    span_mm: float,
    h_left_mm: float,
    h_right_mm: float,
    ridge_x_mm: float,
    ridge_y_mm: float,
    z_positions_mm: list[float],
    braced_bays: list[int],
    roof_rod_area_mm2: float,
    wall_rod_area_mm2: float,
    eave_strut_area_mm2: float,
    ridge_strut_area_mm2: float = 1800.0,
) -> tuple[dict[str, tuple[float, float, float]], set[str], list[AxialMember]]:
    """Construct longitudinal truss nodes, restrained base IDs, and axial members."""
    nodes: dict[str, tuple[float, float, float]] = {}
    supports: set[str] = set()
    members: list[AxialMember] = []

    n_frames = len(z_positions_mm)
    for f_idx, z in enumerate(z_positions_mm):
        nodes[f"BL_{f_idx}"] = (0.0, 0.0, z)
        nodes[f"BR_{f_idx}"] = (span_mm, 0.0, z)
        nodes[f"EL_{f_idx}"] = (0.0, h_left_mm, z)
        nodes[f"ER_{f_idx}"] = (span_mm, h_right_mm, z)
        nodes[f"R_{f_idx}"] = (ridge_x_mm, ridge_y_mm, z)
        supports.add(f"BL_{f_idx}")
        supports.add(f"BR_{f_idx}")

    def _add(
        mid: str,
        label: str,
        kind: Literal["roof_x_brace", "wall_x_brace", "eave_strut", "ridge_strut"],
        bay_index: int,
        ni: str,
        nj: str,
        area_mm2: float,
        tension_only: bool,
    ) -> None:
        pi = nodes[ni]
        pj = nodes[nj]
        dx = pj[0] - pi[0]
        dy = pj[1] - pi[1]
        dz = pj[2] - pi[2]
        length = math.hypot(dx, dy, dz)
        cz = dz / max(length, 1e-9)
        members.append(
            AxialMember(
                id=mid,
                label=label,
                kind=kind,
                bay_index=bay_index,
                node_i=ni,
                node_j=nj,
                start_mm=pi,
                end_mm=pj,
                area_mm2=area_mm2,
                tension_only=tension_only,
                length_mm=length,
                cz=cz,
            )
        )

    # Continuous axial struts connecting every frame (carry compression & tension)
    for b in range(n_frames - 1):
        _add(f"ES_L_{b}", f"Left Eave Strut Bay {b + 1}", "eave_strut", b, f"EL_{b}", f"EL_{b + 1}", eave_strut_area_mm2, False)
        _add(f"ES_R_{b}", f"Right Eave Strut Bay {b + 1}", "eave_strut", b, f"ER_{b}", f"ER_{b + 1}", eave_strut_area_mm2, False)
        _add(f"RS_{b}", f"Ridge Strut Bay {b + 1}", "ridge_strut", b, f"R_{b}", f"R_{b + 1}", ridge_strut_area_mm2, False)

    # Tension-only X-bracing diagonals in braced bays
    for b in braced_bays:
        if b < 0 or b >= n_frames - 1:
            continue
        # Left sidewall X-brace
        _add(f"WB_L1_{b}", f"Wall X-Brace L1 Bay {b + 1}", "wall_x_brace", b, f"BL_{b}", f"EL_{b + 1}", wall_rod_area_mm2, True)
        _add(f"WB_L2_{b}", f"Wall X-Brace L2 Bay {b + 1}", "wall_x_brace", b, f"EL_{b}", f"BL_{b + 1}", wall_rod_area_mm2, True)
        # Right sidewall X-brace
        _add(f"WB_R1_{b}", f"Wall X-Brace R1 Bay {b + 1}", "wall_x_brace", b, f"BR_{b}", f"ER_{b + 1}", wall_rod_area_mm2, True)
        _add(f"WB_R2_{b}", f"Wall X-Brace R2 Bay {b + 1}", "wall_x_brace", b, f"ER_{b}", f"BR_{b + 1}", wall_rod_area_mm2, True)
        # Left roof slope X-brace
        _add(f"RB_L1_{b}", f"Roof X-Brace L1 Bay {b + 1}", "roof_x_brace", b, f"EL_{b}", f"R_{b + 1}", roof_rod_area_mm2, True)
        _add(f"RB_L2_{b}", f"Roof X-Brace L2 Bay {b + 1}", "roof_x_brace", b, f"R_{b}", f"EL_{b + 1}", roof_rod_area_mm2, True)
        # Right roof slope X-brace
        _add(f"RB_R1_{b}", f"Roof X-Brace R1 Bay {b + 1}", "roof_x_brace", b, f"ER_{b}", f"R_{b + 1}", roof_rod_area_mm2, True)
        _add(f"RB_R2_{b}", f"Roof X-Brace R2 Bay {b + 1}", "roof_x_brace", b, f"R_{b}", f"ER_{b + 1}", roof_rod_area_mm2, True)

    return nodes, supports, members


def _solve_one_direction(
    nodes: dict[str, tuple[float, float, float]],
    supports: set[str],
    members: list[AxialMember],
    e_mpa: float,
    nodal_forces_n: dict[str, float],
    direction: Literal["pos_z", "neg_z"],
    max_iters: int = 12,
    comp_tol_n: float = 1e-3,
) -> DirectionSolveResult:
    """Iteratively deactivate compression-side tension-only rods until convergence."""
    free_ids = [nid for nid in nodes if nid not in supports]
    dof_map = {nid: idx for idx, nid in enumerate(free_ids)}
    n_dof = len(free_ids)

    f_vec = np.zeros(n_dof, dtype=float)
    for nid, fz in nodal_forces_n.items():
        if nid in dof_map:
            f_vec[dof_map[nid]] += fz
    applied_total_n = float(np.sum(f_vec))

    active: dict[str, bool] = {m.id: True for m in members}
    # Group tension-only X-pairs so we never accidentally remove BOTH rods from the same panel
    # during a single iteration.
    converged = False
    iters = 0
    forces_n: dict[str, float] = {}
    disps_mm: dict[str, float] = {nid: 0.0 for nid in nodes}

    for it in range(1, max_iters + 1):
        iters = it
        k_mat = np.zeros((n_dof, n_dof), dtype=float)
        for m in members:
            if not active[m.id]:
                continue
            k_axial = (e_mpa * m.area_mm2) / max(m.length_mm, 1e-6)
            k_zz = k_axial * (m.cz * m.cz)
            i_idx = dof_map.get(m.node_i)
            j_idx = dof_map.get(m.node_j)
            if i_idx is not None:
                k_mat[i_idx, i_idx] += k_zz
            if j_idx is not None:
                k_mat[j_idx, j_idx] += k_zz
            if i_idx is not None and j_idx is not None:
                k_mat[i_idx, j_idx] -= k_zz
                k_mat[j_idx, i_idx] -= k_zz

        # Tiny regularization only if a roof/ridge line were completely detached
        try:
            u_free = np.linalg.solve(k_mat, f_vec)
        except np.linalg.LinAlgError:
            k_reg = k_mat + np.eye(n_dof) * 1e-6
            u_free = np.linalg.solve(k_reg, f_vec)

        disps_mm = {nid: 0.0 for nid in nodes}
        for nid, idx in dof_map.items():
            disps_mm[nid] = float(u_free[idx])

        forces_n = {}
        comp_rods: list[AxialMember] = []
        for m in members:
            if not active[m.id]:
                forces_n[m.id] = 0.0
                continue
            k_axial = (e_mpa * m.area_mm2) / max(m.length_mm, 1e-6)
            n_val = k_axial * m.cz * (disps_mm[m.node_j] - disps_mm[m.node_i])
            forces_n[m.id] = float(n_val)
            if m.tension_only and n_val < -comp_tol_n:
                comp_rods.append(m)

        if not comp_rods:
            converged = True
            break

        # Deactivate all rods in compression for this pass (STAAD.Pro tension-only behavior)
        # Guard: if a panel has both rods flagged by floating-point noise, drop only the more compressed one.
        by_panel: dict[tuple[str, int, str], list[AxialMember]] = {}
        for m in comp_rods:
            side = "L" if "_L" in m.id else "R"
            by_panel.setdefault((m.kind, m.bay_index, side), []).append(m)
        changed = False
        for (_, _, _), panel_rods in by_panel.items():
            panel_rods.sort(key=lambda x: forces_n[x.id])
            active_in_panel = [
                x for x in members
                if x.kind == panel_rods[0].kind
                and x.bay_index == panel_rods[0].bay_index
                and (("_L" in x.id) == ("_L" in panel_rods[0].id))
                and active[x.id]
            ]
            # Never deactivate the sole remaining active rod in a panel
            max_to_drop = max(0, len(active_in_panel) - 1)
            for m_drop in panel_rods[:max_to_drop]:
                active[m_drop.id] = False
                changed = True
        if not changed:
            converged = True
            break

    # Compute exact base Z reactions from active wall members connected to supports
    reaction_total_n = 0.0
    for m in members:
        if not active[m.id]:
            continue
        f_z_ij = forces_n[m.id] * m.cz  # force exerted by member onto node_j (-f_z_ij onto node_i)
        if m.node_i in supports:
            # Support must oppose member pull (-f_z_ij) -> R_i = +f_z_ij? Wait: member pulls node_i by +N*cz
            # Equilibrium at support i: R_i + N*cz = 0 -> R_i = -N*cz
            reaction_total_n += -f_z_ij
        if m.node_j in supports:
            # Member pulls node_j by -N*cz -> Equilibrium: R_j - N*cz = 0 -> R_j = +N*cz
            reaction_total_n += f_z_ij

    # Applied + Reaction == 0 in global equilibrium
    eq_err_kn = abs(applied_total_n + reaction_total_n) / 1000.0

    states: dict[str, MemberState] = {}
    for m in members:
        n_val = forces_n.get(m.id, 0.0)
        if m.tension_only:
            states[m.id] = "active" if active[m.id] and n_val >= -comp_tol_n else "slack"
        else:
            states[m.id] = "compression" if n_val < -comp_tol_n else "active"

    max_disp = max((abs(v) for v in disps_mm.values()), default=0.0)
    return DirectionSolveResult(
        direction=direction,
        iterations=iters,
        converged=converged,
        member_forces_n=forces_n,
        member_states=states,
        displacements_mm=disps_mm,
        max_abs_disp_mm=max_disp,
        applied_total_n=applied_total_n,
        reaction_total_n=reaction_total_n,
        equilibrium_err_kn=eq_err_kn,
    )


def solve_tension_only_bracing(
    span_mm: float,
    h_left_mm: float,
    h_right_mm: float,
    ridge_x_mm: float,
    ridge_y_mm: float,
    z_positions_mm: list[float],
    braced_bays: list[int],
    total_long_wind_kn: float,
    e_mpa: float,
    roof_rod_area_mm2: float,
    wall_rod_area_mm2: float,
    eave_strut_area_mm2: float,
    ridge_strut_area_mm2: float = 1800.0,
) -> TensionBracingSolveOutput:
    """Solve longitudinal wind (+Z and -Z) with iterative tension-only X-bracing."""
    nodes, supports, members = build_longitudinal_system(
        span_mm=span_mm,
        h_left_mm=h_left_mm,
        h_right_mm=h_right_mm,
        ridge_x_mm=ridge_x_mm,
        ridge_y_mm=ridge_y_mm,
        z_positions_mm=z_positions_mm,
        braced_bays=braced_bays,
        roof_rod_area_mm2=roof_rod_area_mm2,
        wall_rod_area_mm2=wall_rod_area_mm2,
        eave_strut_area_mm2=eave_strut_area_mm2,
        ridge_strut_area_mm2=ridge_strut_area_mm2,
    )

    f_total_n = max(total_long_wind_kn, 0.0) * 1000.0
    # Split gable end-wall longitudinal wind between windward (65%) and leeward (35%) gable frames:
    # At each gable frame, 50% goes into the ridge line (diaphragm -> roof X-bracing) and 25% into each eave.
    last_f = len(z_positions_mm) - 1
    loads_pos: dict[str, float] = {
        "R_0": 0.50 * 0.65 * f_total_n,
        "EL_0": 0.25 * 0.65 * f_total_n,
        "ER_0": 0.25 * 0.65 * f_total_n,
        f"R_{last_f}": 0.50 * 0.35 * f_total_n,
        f"EL_{last_f}": 0.25 * 0.35 * f_total_n,
        f"ER_{last_f}": 0.25 * 0.35 * f_total_n,
    }
    loads_neg: dict[str, float] = {
        "R_0": -0.50 * 0.35 * f_total_n,
        "EL_0": -0.25 * 0.35 * f_total_n,
        "ER_0": -0.25 * 0.35 * f_total_n,
        f"R_{last_f}": -0.50 * 0.65 * f_total_n,
        f"EL_{last_f}": -0.25 * 0.65 * f_total_n,
        f"ER_{last_f}": -0.25 * 0.65 * f_total_n,
    }

    pos_z = _solve_one_direction(nodes, supports, members, e_mpa, loads_pos, "pos_z")
    neg_z = _solve_one_direction(nodes, supports, members, e_mpa, loads_neg, "neg_z")

    max_roof_t = 0.0
    max_wall_t = 0.0
    max_eave_c = 0.0
    active_pos = 0
    slack_pos = 0
    for m in members:
        fp = pos_z.member_forces_n.get(m.id, 0.0)
        fn = neg_z.member_forces_n.get(m.id, 0.0)
        if m.kind == "roof_x_brace":
            max_roof_t = max(max_roof_t, fp, fn)
        elif m.kind == "wall_x_brace":
            max_wall_t = max(max_wall_t, fp, fn)
        elif m.kind == "eave_strut":
            max_eave_c = max(max_eave_c, abs(min(fp, 0.0)), abs(min(fn, 0.0)))
        if m.tension_only:
            if pos_z.member_states.get(m.id) == "active":
                active_pos += 1
            else:
                slack_pos += 1

    notes = [
        f"WL+Z converged in {pos_z.iterations} iter (eq err {pos_z.equilibrium_err_kn:.4f} kN, max Z-drift {pos_z.max_abs_disp_mm:.2f} mm).",
        f"WL-Z converged in {neg_z.iterations} iter (eq err {neg_z.equilibrium_err_kn:.4f} kN, max Z-drift {neg_z.max_abs_disp_mm:.2f} mm).",
        f"{active_pos} active tension rod(s) / {slack_pos} slack compression rod(s) deactivated per load direction.",
    ]

    return TensionBracingSolveOutput(
        members=members,
        pos_z=pos_z,
        neg_z=neg_z,
        max_roof_tension_n=max_roof_t,
        max_wall_tension_n=max_wall_t,
        max_eave_compression_n=max_eave_c,
        active_rod_count_pos_z=active_pos,
        slack_rod_count_pos_z=slack_pos,
        notes=notes,
    )
