"""2D Direct Stiffness FEA solver with consistent P-Delta geometric stiffness.

Sign conventions
----------------
- Global: +X right, +Y up, +rz counter-clockwise (right-hand rule).
- Local element axis +x runs from ``start_node`` -> ``end_node``; +y is 90° CCW.
- Internal forces:
  - ``N``: Axial force (positive = tension, negative = compression)
  - ``V``: Shear force (positive upward on left cut face)
  - ``M``: Bending moment (positive = sagging / tension on local -y face)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import linalg

from ..geometry.frame_builder import BuiltFrame
from ..model.schema import SubElement


@dataclass
class ElementLoad:
    """Uniform distributed load on a sub-element in *local* coordinates (N/mm)."""

    qx_n_per_mm: float = 0.0
    qy_n_per_mm: float = 0.0


@dataclass
class Frame2DSolveOutput:
    nodal_displacements: dict[str, list[float]]  # node_id -> [ux, uy, rz]
    reactions: dict[str, list[float]]            # node_id -> [fx, fy, mz]
    element_forces: dict[str, dict[str, float]]  # sub_id -> N/V/M start, mid, end
    p_delta_iterations: int = 1
    p_delta_converged: bool = True
    elastic_critical_factor: float | None = None
    warnings: list[str] = field(default_factory=list)


def _local_elastic_stiffness(e_mpa: float, area: float, iz: float, length: float) -> np.ndarray:
    ea_l = e_mpa * area / length
    ei = e_mpa * iz
    l2 = length * length
    l3 = l2 * length
    return np.array(
        [
            [ea_l, 0.0, 0.0, -ea_l, 0.0, 0.0],
            [0.0, 12.0 * ei / l3, 6.0 * ei / l2, 0.0, -12.0 * ei / l3, 6.0 * ei / l2],
            [0.0, 6.0 * ei / l2, 4.0 * ei / length, 0.0, -6.0 * ei / l2, 2.0 * ei / length],
            [-ea_l, 0.0, 0.0, ea_l, 0.0, 0.0],
            [0.0, -12.0 * ei / l3, -6.0 * ei / l2, 0.0, 12.0 * ei / l3, -6.0 * ei / l2],
            [0.0, 6.0 * ei / l2, 2.0 * ei / length, 0.0, -6.0 * ei / l2, 4.0 * ei / length],
        ],
        dtype=float,
    )


def _local_geometric_stiffness(axial_n: float, length: float) -> np.ndarray:
    """Consistent Euler-Bernoulli geometric stiffness matrix (``axial_n`` > 0 = tension)."""
    if abs(axial_n) < 1e-9:
        return np.zeros((6, 6), dtype=float)
    c = axial_n / length
    return c * np.array(
        [
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            [0.0, 6.0 / 5.0, length / 10.0, 0.0, -6.0 / 5.0, length / 10.0],
            [0.0, length / 10.0, 2.0 * length * length / 15.0, 0.0, -length / 10.0, -length * length / 30.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            [0.0, -6.0 / 5.0, -length / 10.0, 0.0, 6.0 / 5.0, -length / 10.0],
            [0.0, length / 10.0, -length * length / 30.0, 0.0, -length / 10.0, 2.0 * length * length / 15.0],
        ],
        dtype=float,
    )


def _transform_matrix(angle_rad: float) -> np.ndarray:
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    return np.array(
        [
            [c, s, 0.0, 0.0, 0.0, 0.0],
            [-s, c, 0.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, c, s, 0.0],
            [0.0, 0.0, 0.0, -s, c, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 1.0],
        ],
        dtype=float,
    )


def _equivalent_nodal_load_local(qx: float, qy: float, length: float) -> np.ndarray:
    l2 = length * length
    return np.array(
        [
            0.5 * qx * length,
            0.5 * qy * length,
            qy * l2 / 12.0,
            0.5 * qx * length,
            0.5 * qy * length,
            -qy * l2 / 12.0,
        ],
        dtype=float,
    )


def _static_condense_pinned(k_loc: np.ndarray, f_eq: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Static condensation for a pin-ended beam-column (moments = 0 at both ends)."""
    free = [0, 1, 3, 4]
    rot = [2, 5]
    k_ff = k_loc[np.ix_(free, free)]
    k_fr = k_loc[np.ix_(free, rot)]
    k_rf = k_loc[np.ix_(rot, free)]
    k_rr = k_loc[np.ix_(rot, rot)]
    k_rr_inv = np.linalg.inv(k_rr)

    k_cond_sub = k_ff - k_fr @ k_rr_inv @ k_rf
    f_cond_sub = f_eq[free] - k_fr @ k_rr_inv @ f_eq[rot]

    k_out = np.zeros((6, 6), dtype=float)
    f_out = np.zeros(6, dtype=float)
    k_out[np.ix_(free, free)] = k_cond_sub
    f_out[free] = f_cond_sub
    return k_out, f_out


def solve_frame_2d(
    frame: BuiltFrame,
    e_mpa: float,
    element_loads: dict[str, ElementLoad] | None = None,
    nodal_loads: dict[str, tuple[float, float, float]] | None = None,
    pinned_member_ids: set[str] | None = None,
    enable_p_delta: bool = True,
    max_p_delta_iter: int = 12,
    p_delta_tol: float = 1e-4,
    compute_buckling_factor: bool = False,
    soil_spring_ky_n_per_mm: float | None = None,
) -> Frame2DSolveOutput:
    """Solve a 2D elastic frame with optional iterative P-Delta, buckling & vertical soil springs."""
    element_loads = element_loads or {}
    nodal_loads = nodal_loads or {}
    pinned_member_ids = pinned_member_ids or set()
    ky = float(soil_spring_ky_n_per_mm) if (soil_spring_ky_n_per_mm is not None and soil_spring_ky_n_per_mm > 0.0) else None

    # For multi-element pinned columns/members, release moment only at member start/end nodes
    # by tracking member-end releases cleanly via internal hinge condensation on end sub-elements.
    member_sub_indices: dict[str, list[int]] = {}
    for idx, se in enumerate(frame.sub_elements):
        member_sub_indices.setdefault(se.member_id, []).append(idx)

    # Identify local end releases: (sub_elem_id -> (rel_start, rel_end))
    releases: dict[str, tuple[bool, bool]] = {}
    for mid in pinned_member_ids:
        idxs = member_sub_indices.get(mid, [])
        if not idxs:
            continue
        if len(idxs) == 1:
            releases[frame.sub_elements[idxs[0]].id] = (True, True)
        else:
            releases[frame.sub_elements[idxs[0]].id] = (True, False)
            releases[frame.sub_elements[idxs[-1]].id] = (False, True)

    def condense_element(k_loc: np.ndarray, f_eq: np.ndarray, rel_s: bool, rel_e: bool):
        if rel_s and rel_e:
            return _static_condense_pinned(k_loc, f_eq), [2, 5]
        if rel_s:
            rot = [2]
        elif rel_e:
            rot = [5]
        else:
            return (k_loc, f_eq), []
        free = [i for i in range(6) if i not in rot]
        k_ff = k_loc[np.ix_(free, free)]
        k_fr = k_loc[np.ix_(free, rot)]
        k_rf = k_loc[np.ix_(rot, free)]
        k_rr = k_loc[np.ix_(rot, rot)]
        inv_rr = np.linalg.inv(k_rr)
        k_out = np.zeros((6, 6), dtype=float)
        f_out = np.zeros(6, dtype=float)
        k_out[np.ix_(free, free)] = k_ff - k_fr @ inv_rr @ k_rf
        f_out[free] = f_eq[free] - k_fr @ inv_rr @ f_eq[rot]
        return (k_out, f_out), rot

    node_idx = {n.id: i for i, n in enumerate(frame.nodes)}
    ndof = 3 * len(frame.nodes)

    fixed_dofs: list[int] = []
    spring_y_dofs: list[int] = []
    for n in frame.nodes:
        i = node_idx[n.id] * 3
        if n.support == "pinned":
            fixed_dofs.append(i)
            if ky is not None:
                spring_y_dofs.append(i + 1)
            else:
                fixed_dofs.append(i + 1)
        elif n.support == "fixed":
            fixed_dofs.extend([i, i + 2])
            if ky is not None:
                spring_y_dofs.append(i + 1)
            else:
                fixed_dofs.append(i + 1)
    free_dofs = [d for d in range(ndof) if d not in fixed_dofs]

    # Precompute elastic element matrices & equivalent loads
    elem_cache: list[tuple[SubElement, list[int], np.ndarray, np.ndarray, np.ndarray, ElementLoad, tuple[bool, bool]]] = []
    f_global = np.zeros(ndof, dtype=float)
    for nid, (fx, fy, mz) in nodal_loads.items():
        i = node_idx[nid] * 3
        f_global[i] += fx
        f_global[i + 1] += fy
        f_global[i + 2] += mz

    for se in frame.sub_elements:
        i0 = node_idx[se.start_node] * 3
        i1 = node_idx[se.end_node] * 3
        dofs = [i0, i0 + 1, i0 + 2, i1, i1 + 1, i1 + 2]
        t = _transform_matrix(se.angle_rad)
        k_el = _local_elastic_stiffness(e_mpa, se.area_mm2, se.iz_mm4, se.length_mm)
        el_load = element_loads.get(se.id, ElementLoad())
        f_eq = _equivalent_nodal_load_local(el_load.qx_n_per_mm, el_load.qy_n_per_mm, se.length_mm)
        rel = releases.get(se.id, (False, False))
        elem_cache.append((se, dofs, t, k_el, f_eq, el_load, rel))

        (_, f_cond), _ = condense_element(k_el, f_eq, rel[0], rel[1])
        f_global[dofs] += t.T @ f_cond

    # Also exclude any rotational DOF that has zero stiffness after end-release condensation
    # (e.g., pinned base node of a pin-ended interior column with no other attached member).
    def assemble_and_solve(axial_map: dict[str, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        k_g_total = np.zeros((ndof, ndof), dtype=float)
        k_e_total = np.zeros((ndof, ndof), dtype=float)
        for se, dofs, t, k_el, f_eq, _, rel in elem_cache:
            kg_loc = _local_geometric_stiffness(axial_map.get(se.id, 0.0), se.length_mm)
            (k_e_c, _), _ = condense_element(k_el, f_eq, rel[0], rel[1])
            (k_tot_c, _), _ = condense_element(k_el + kg_loc, f_eq, rel[0], rel[1])
            k_e_total[np.ix_(dofs, dofs)] += t.T @ k_e_c @ t
            k_g_total[np.ix_(dofs, dofs)] += t.T @ (k_tot_c - k_e_c) @ t

        if ky is not None:
            for d_y in spring_y_dofs:
                k_e_total[d_y, d_y] += ky

        k_sys = k_e_total + k_g_total
        active_free = [d for d in free_dofs if abs(k_sys[d, d]) > 1e-12]
        u = np.zeros(ndof, dtype=float)
        u[active_free] = np.linalg.solve(k_sys[np.ix_(active_free, active_free)], f_global[active_free])
        return u, k_e_total, k_g_total

    def recover_forces(u: np.ndarray, axial_map: dict[str, float] | None = None) -> dict[str, dict[str, float]]:
        forces: dict[str, dict[str, float]] = {}
        for se, dofs, t, k_el, f_eq, el_load, rel in elem_cache:
            kg_loc = _local_geometric_stiffness((axial_map or {}).get(se.id, 0.0), se.length_mm)
            k_tot = k_el + kg_loc
            u_loc = t @ u[dofs]
            if rel[0] or rel[1]:
                rot = ([2] if rel[0] else []) + ([5] if rel[1] else [])
                free = [i for i in range(6) if i not in rot]
                u_loc_full = u_loc.copy()
                u_loc_full[rot] = np.linalg.solve(
                    k_tot[np.ix_(rot, rot)], f_eq[rot] - k_tot[np.ix_(rot, free)] @ u_loc[free]
                )
                f_end = k_tot @ u_loc_full - f_eq
            else:
                f_end = k_tot @ u_loc - f_eq

            qx = el_load.qx_n_per_mm
            qy = el_load.qy_n_per_mm
            L = se.length_mm
            half = 0.5 * L

            n_start = -f_end[0]
            n_end = f_end[3]
            n_mid = 0.5 * (n_start + n_end)

            v_start = f_end[1]
            v_end = -f_end[4]
            v_mid = v_start + qy * half

            m_start = -f_end[2]
            m_end = f_end[5]
            m_mid = m_start + v_start * half + 0.5 * qy * half * half

            forces[se.id] = {
                "n_start": float(n_start),
                "n_mid": float(n_mid),
                "n_end": float(n_end),
                "v_start": float(v_start),
                "v_mid": float(v_mid),
                "v_end": float(v_end),
                "m_start": float(m_start),
                "m_mid": float(m_mid),
                "m_end": float(m_end),
            }
        return forces

    # Iteration 1: linear elastic
    axial_map: dict[str, float] = {}
    u, k_e_total, _ = assemble_and_solve(axial_map)
    forces = recover_forces(u)
    iterations = 1
    converged = True
    warnings: list[str] = []

    if enable_p_delta:
        for it in range(2, max_p_delta_iter + 1):
            new_axial = {sid: f["n_mid"] for sid, f in forces.items()}
            try:
                u_new, k_e_total, k_g_total = assemble_and_solve(new_axial)
            except np.linalg.LinAlgError:
                converged = False
                warnings.append("P-Delta stiffness matrix became singular (frame buckling instability).")
                break

            denom = max(float(np.max(np.abs(u_new[free_dofs]))), 1e-9)
            rel_diff = float(np.max(np.abs(u_new[free_dofs] - u[free_dofs]))) / denom
            u = u_new
            axial_map = new_axial
            forces = recover_forces(u, axial_map)
            iterations = it
            if rel_diff < p_delta_tol:
                converged = True
                break
        else:
            converged = False
            warnings.append(f"P-Delta did not converge within {max_p_delta_iter} iterations.")

    # Optional elastic critical buckling factor (alpha_cr) from generalized eigenvalue:
    # (K_E + lambda * K_G) phi = 0  =>  K_E phi = lambda * (-K_G) phi
    alpha_cr: float | None = None
    if compute_buckling_factor:
        use_axial = {sid: f["n_mid"] for sid, f in forces.items()}
        _, k_e_ff, k_g_ff = assemble_and_solve(use_axial)
        active_free = [d for d in free_dofs if abs(k_e_ff[d, d]) > 1e-12]
        k_e_red = k_e_ff[np.ix_(active_free, active_free)]
        k_g_red = k_g_ff[np.ix_(active_free, active_free)]
        if float(np.max(np.abs(k_g_red))) > 1e-9:
            eigvals = linalg.eigvals(k_e_red, -k_g_red)
            pos_real = [float(ev.real) for ev in eigvals if np.isfinite(ev) and abs(ev.imag) < 1e-5 * max(1.0, abs(ev.real)) and ev.real > 0.05]
            if pos_real:
                alpha_cr = min(pos_real)

    # Reactions: R = K_sys * u - f_global (exact equilibrium)
    if enable_p_delta and axial_map:
        k_g_sum = np.zeros((ndof, ndof), dtype=float)
        for se, dofs, t, k_el, f_eq, _, rel in elem_cache:
            kg_loc = _local_geometric_stiffness(axial_map.get(se.id, 0.0), se.length_mm)
            (k_e_c, _), _ = condense_element(k_el, f_eq, rel[0], rel[1])
            (k_tot_c, _), _ = condense_element(k_el + kg_loc, f_eq, rel[0], rel[1])
            k_g_sum[np.ix_(dofs, dofs)] += t.T @ (k_tot_c - k_e_c) @ t
        r_vec = (k_e_total + k_g_sum) @ u - f_global
    else:
        r_vec = k_e_total @ u - f_global

    # Recover elastic soil-spring vertical reactions (R_y = -k_y * u_y; upward positive for settlement u_y < 0).
    if ky is not None:
        for d_y in spring_y_dofs:
            r_vec[d_y] = -ky * u[d_y]

    nodal_displacements = {
        n.id: [float(u[node_idx[n.id] * 3]), float(u[node_idx[n.id] * 3 + 1]), float(u[node_idx[n.id] * 3 + 2])]
        for n in frame.nodes
    }
    reactions = {
        n.id: [float(r_vec[node_idx[n.id] * 3]), float(r_vec[node_idx[n.id] * 3 + 1]), float(r_vec[node_idx[n.id] * 3 + 2])]
        for n in frame.nodes
        if n.support != "none"
    }

    return Frame2DSolveOutput(
        nodal_displacements=nodal_displacements,
        reactions=reactions,
        element_forces=forces,
        p_delta_iterations=iterations,
        p_delta_converged=converged,
        elastic_critical_factor=alpha_cr,
        warnings=warnings,
    )
