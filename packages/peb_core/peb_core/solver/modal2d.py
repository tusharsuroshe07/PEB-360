"""2D Modal Eigenvalue & Response Spectrum (SRSS) dynamic solver for PEB frames.

Consistent SI-mm units:
- Stiffness ``K_E``: ``N/mm`` (rotational ``N·mm/rad``)
- Lumped mass ``M``: ``N·s²/mm`` (= weight [N] / ``9806.65 mm/s²``)
- Eigenvalue ``λ = ω²``: ``(rad/s)²`` → period ``T = 2π / ω`` [s]
"""

from __future__ import annotations

import math
from typing import Literal

import numpy as np
from pydantic import BaseModel
from scipy import linalg

from ..geometry.frame_builder import BuiltFrame, build_frame
from ..loads.is_loads import _sa_by_g, _seismic_zone_factor
from ..model.schema import ProjectModel, SoilType
from .frame2d import _local_elastic_stiffness, _static_condense_pinned, _transform_matrix

G_MM_S2 = 9806.65


class ModalModeResult(BaseModel):
    mode_number: int
    period_sec: float
    frequency_hz: float
    omega_rad_s: float
    sa_by_g: float
    mass_participation_x_pct: float
    mass_participation_y_pct: float
    dominant_direction: Literal["Lateral Sway (X)", "Vertical Bounce (Y)", "Coupled"]
    mode_shape: dict[str, list[float]]  # node_id -> [dx_norm, dy_norm]


class ModalAnalysisResult(BaseModel):
    total_seismic_mass_kg: float
    total_weight_kn: float
    fundamental_period_sec: float
    num_modes: int
    cumulative_mass_x_pct: float
    cumulative_mass_y_pct: float
    srss_dynamic_base_shear_kn: float
    static_base_shear_kn: float
    scale_factor_applied: float
    modes: list[ModalModeResult]
    notes: list[str]


def _assemble_k_m_2d(
    model: ProjectModel,
    frame: BuiltFrame,
) -> tuple[np.ndarray, np.ndarray, list[int], dict[str, int]]:
    n_nodes = len(frame.nodes)
    ndof = n_nodes * 3
    node_idx = {n.id: i for i, n in enumerate(frame.nodes)}
    e_mpa = model.meta.steel_grade.e_mpa
    trib_mm = model.geometry.typical_bay_width_mm

    # Member pin-end release map
    pinned_ids = {m.id for m in frame.members if m.is_pinned_both_ends}
    sub_by_member: dict[str, list[int]] = {}
    for idx, se in enumerate(frame.sub_elements):
        sub_by_member.setdefault(se.member_id, []).append(idx)
    releases: dict[str, tuple[bool, bool]] = {}
    for mid in pinned_ids:
        idxs = sub_by_member.get(mid, [])
        if len(idxs) == 1:
            releases[frame.sub_elements[idxs[0]].id] = (True, True)
        elif len(idxs) > 1:
            releases[frame.sub_elements[idxs[0]].id] = (True, False)
            releases[frame.sub_elements[idxs[-1]].id] = (False, True)

    k_sys = np.zeros((ndof, ndof), dtype=float)
    m_diag = np.zeros(ndof, dtype=float)

    roof_dl_n_mm2 = (model.loads.dead_roof_kn_m2 + model.loads.collateral_kn_m2 + 0.25 * model.loads.live_roof_kn_m2) * 1e-3
    wall_dl_n_mm2 = model.loads.dead_wall_kn_m2 * 1e-3

    for se in frame.sub_elements:
        k_loc = _local_elastic_stiffness(e_mpa, se.area_mm2, se.iz_mm4, se.length_mm)
        rel_s, rel_e = releases.get(se.id, (False, False))
        if rel_s and rel_e:
            k_loc, _ = _static_condense_pinned(k_loc, np.zeros(6))
        elif rel_s or rel_e:
            rot = [2] if rel_s else [5]
            free_l = [i for i in range(6) if i not in rot]
            k_ff = k_loc[np.ix_(free_l, free_l)]
            k_fr = k_loc[np.ix_(free_l, rot)]
            k_rf = k_loc[np.ix_(rot, free_l)]
            k_rr = k_loc[np.ix_(rot, rot)]
            k_out = np.zeros((6, 6))
            k_out[np.ix_(free_l, free_l)] = k_ff - k_fr @ np.linalg.inv(k_rr) @ k_rf
            k_loc = k_out

        t = _transform_matrix(se.angle_rad)
        k_gl = t.T @ k_loc @ t
        i0 = node_idx[se.start_node]
        i1 = node_idx[se.end_node]
        dofs = [i0 * 3, i0 * 3 + 1, i0 * 3 + 2, i1 * 3, i1 * 3 + 1, i1 * 3 + 2]
        k_sys[np.ix_(dofs, dofs)] += k_gl

        # Lumped nodal seismic weight (N) -> mass (N·s²/mm)
        w_per_mm = se.self_weight_n_per_mm
        if se.role.startswith("rafter_"):
            w_per_mm += roof_dl_n_mm2 * trib_mm
        elif se.role in ("column_left", "column_right"):
            w_per_mm += wall_dl_n_mm2 * trib_mm
        half_mass = 0.5 * (w_per_mm * se.length_mm) / G_MM_S2
        for ni in (i0, i1):
            m_diag[ni * 3] += half_mass
            m_diag[ni * 3 + 1] += half_mass

    # Small rotational inertia regularization so matrix pencil is clean
    constrained: set[int] = set()
    for n in frame.nodes:
        ni = node_idx[n.id]
        if n.support == "pinned":
            constrained.update([ni * 3, ni * 3 + 1])
        elif n.support == "fixed":
            constrained.update([ni * 3, ni * 3 + 1, ni * 3 + 2])

    free_dofs = [d for d in range(ndof) if d not in constrained and abs(k_sys[d, d]) > 1e-12]
    return k_sys, m_diag, free_dofs, node_idx


def run_modal_analysis(model: ProjectModel, max_modes: int = 6) -> ModalAnalysisResult:
    """Compute natural frequencies, mode shapes, mass participation, and IS 1893 SRSS base shear."""
    frame = build_frame(model)
    k_sys, m_diag, free_dofs, node_idx = _assemble_k_m_2d(model, frame)

    # Condense massless rotational DOFs (static condensation) for exact translational eigenproblem
    trans_dofs = [d for d in free_dofs if (d % 3) in (0, 1) and m_diag[d] > 1e-12]
    rot_dofs = [d for d in free_dofs if d not in trans_dofs]

    k_tt = k_sys[np.ix_(trans_dofs, trans_dofs)]
    if rot_dofs:
        k_tr = k_sys[np.ix_(trans_dofs, rot_dofs)]
        k_rr = k_sys[np.ix_(rot_dofs, rot_dofs)]
        k_cond = k_tt - k_tr @ linalg.solve(k_rr, k_tr.T)
    else:
        k_cond = k_tt
    # Symmetrize numerically
    k_cond = 0.5 * (k_cond + k_cond.T)

    m_vec = m_diag[trans_dofs]
    m_mat = np.diag(m_vec)

    eigvals, eigvecs = linalg.eigh(k_cond, m_mat)

    # Influence vectors for X and Y ground motion
    rx = np.array([1.0 if (d % 3) == 0 else 0.0 for d in trans_dofs])
    ry = np.array([1.0 if (d % 3) == 1 else 0.0 for d in trans_dofs])
    total_mx = float(np.sum(m_vec * rx))
    total_my = float(np.sum(m_vec * ry))

    # Seismic response spectrum parameters (IS 1893:2016)
    seis = model.loads.seismic
    z_fac = _seismic_zone_factor(seis.zone)
    i_fac = seis.importance_factor_i
    r_fac = max(seis.response_reduction_r, 1.0)
    soil_enum = seis.soil_type if isinstance(seis.soil_type, SoilType) else SoilType(str(seis.soil_type))
    soil = soil_enum.value

    modes: list[ModalModeResult] = []
    cum_x = 0.0
    cum_y = 0.0
    srss_sq = 0.0

    for idx in range(len(eigvals)):
        lam = float(eigvals[idx])
        if not np.isfinite(lam) or lam <= 1e-6:
            continue
        omega = math.sqrt(lam)
        freq = omega / (2.0 * math.pi)
        period = 1.0 / max(freq, 1e-6)

        phi = eigvecs[:, idx]
        # Generalized mass (eigh normalizes phi^T M phi = 1)
        m_gen = float(phi @ (m_vec * phi))
        lx = float(phi @ (m_vec * rx))
        ly = float(phi @ (m_vec * ry))
        part_x = (lx * lx) / max(m_gen * total_mx, 1e-12) * 100.0
        part_y = (ly * ly) / max(m_gen * total_my, 1e-12) * 100.0

        sa_g = _sa_by_g(period, soil_enum)
        ah_mode = (z_fac / 2.0) * (i_fac / r_fac) * sa_g
        # Modal effective base shear in X (kN)
        v_mode_kn = ah_mode * ((lx * lx) / max(m_gen, 1e-12)) * G_MM_S2 / 1000.0
        srss_sq += v_mode_kn * v_mode_kn

        # Normalize mode shape to max displacement = 1.0
        shape_map: dict[str, list[float]] = {n.id: [0.0, 0.0] for n in frame.nodes}
        peak = max(float(np.max(np.abs(phi))), 1e-9)
        for loc_i, dof in enumerate(trans_dofs):
            ni = dof // 3
            comp = dof % 3
            nid = frame.nodes[ni].id
            shape_map[nid][comp] = round(float(phi[loc_i] / peak), 4)

        if part_x > 2.0 * part_y:
            dom = "Lateral Sway (X)"
        elif part_y > 2.0 * part_x:
            dom = "Vertical Bounce (Y)"
        else:
            dom = "Coupled"

        if len(modes) < max_modes:
            cum_x += part_x
            cum_y += part_y
            modes.append(
                ModalModeResult(
                    mode_number=len(modes) + 1,
                    period_sec=round(period, 4),
                    frequency_hz=round(freq, 3),
                    omega_rad_s=round(omega, 3),
                    sa_by_g=round(sa_g, 3),
                    mass_participation_x_pct=round(part_x, 2),
                    mass_participation_y_pct=round(part_y, 2),
                    dominant_direction=dom,  # type: ignore[arg-type]
                    mode_shape=shape_map,
                )
            )
        if len(modes) >= max_modes:
            break

    total_mass_kg = total_mx * 1000.0  # (N·s²/mm) * 1000 mm/m = kg
    total_wt_kn = total_mx * G_MM_S2 / 1000.0
    t1 = modes[0].period_sec if modes else 0.0
    ah_static = (z_fac / 2.0) * (i_fac / r_fac) * _sa_by_g(max(t1, 0.1), soil_enum)
    static_vb = ah_static * total_wt_kn
    srss_vb = math.sqrt(srss_sq)
    scale_factor = max(1.0, static_vb / max(srss_vb, 1e-6))

    notes = [
        f"Static condensation removed {len(rot_dofs)} massless rotational DOFs before eigensolve.",
        f"IS 1893:2016 Zone {seis.zone} (I={i_fac}, R={r_fac}, Soil {soil}) SRSS spectrum over {len(modes)} modes.",
    ]
    if scale_factor > 1.01:
        notes.append(f"Dynamic Vb ({srss_vb:.1f} kN) < Static Vb ({static_vb:.1f} kN) — IS 1893 Cl. 7.7.3 scale factor = {scale_factor:.2f}.")

    return ModalAnalysisResult(
        total_seismic_mass_kg=round(total_mass_kg, 1),
        total_weight_kn=round(total_wt_kn, 2),
        fundamental_period_sec=round(t1, 4),
        num_modes=len(modes),
        cumulative_mass_x_pct=round(min(100.0, cum_x), 2),
        cumulative_mass_y_pct=round(min(100.0, cum_y), 2),
        srss_dynamic_base_shear_kn=round(srss_vb, 2),
        static_base_shear_kn=round(static_vb, 2),
        scale_factor_applied=round(scale_factor, 3),
        modes=modes,
        notes=notes,
    )
