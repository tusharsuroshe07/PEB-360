"""STAAD.Pro (.std) exporter for independent commercial FEA cross-checking.

Generates a valid ``STAAD SPACE`` input file in ``UNIT METER KN`` containing:
- Full 3D replicated portal frames matching ``frame_z_positions_mm``
- True ``TAPERED`` I-section member properties for every sub-element
- Optional longitudinal roof/wall X-bracing rods and eave struts (when lateral exists)
- ``ISOTROPIC STEEL`` material constants with project ``E``, ``nu``, density, ``Fy``, ``Fu``
- ``PINNED`` / ``FIXED`` supports matching ``model.geometry.base_condition``
- Primary load cases (local member UDLs + joint loads, 0.5x tributary on end frames)
- Code-specific ``LOAD COMB`` factored ULS/SLS combinations
- ``PERFORM ANALYSIS`` + ``CODE CHECK`` block + ``FINISH``
"""

from __future__ import annotations

from datetime import datetime, timezone

from ..geometry.frame_builder import BuiltFrame, build_frame
from ..loads.multi_code_loads import generate_loads_for_code, get_combinations_for_code
from ..model.schema import AnalysisResult, ProjectModel

MM_TO_M = 0.001
N_TO_KN = 0.001
NMM_TO_KNM = 1e-6


def _staad_code_line(primary_code: str) -> str:
    code = primary_code.upper()
    if code == "AISC":
        return "CODE AISC UNIFIED 2016"
    if code == "EC3":
        return "CODE EN 1993-1-1:2005"
    if code == "3ECP":
        return "CODE AISC"
    if code in ("NSCP", "BNBC"):
        return "CODE AISC UNIFIED 2016"
    return "CODE IS800 LSD"


def _staad_load_type(name: str) -> str:
    up = name.upper()
    if up in ("DL", "CL"):
        return "Dead"
    if up == "LL":
        return "Live"
    if up.startswith("WL"):
        return "Wind"
    if up.startswith("EL"):
        return "Seismic"
    if "CRANE" in up:
        return "Crane Hook"
    return "None"


def _chunk_ids(ids: list[int], per_line: int = 12) -> list[str]:
    return [" ".join(str(x) for x in ids[i : i + per_line]) for i in range(0, len(ids), per_line)]


def export_staad_std(model: ProjectModel, result: AnalysisResult | None = None) -> bytes:
    """Export the PEB project model to a STAAD.Pro ``.std`` text file (UTF-8 bytes)."""
    frame: BuiltFrame = build_frame(model)
    primary_sets, ws, ss, _ = generate_loads_for_code(model, frame)
    combos = get_combinations_for_code(
        model.meta.load_code,
        include_seismic=model.loads.seismic.enabled,
        primary_names=set(primary_sets.keys()),
    )

    g = model.geometry
    grade = model.meta.steel_grade
    z_list = frame.frame_z_positions_mm
    n_frames = len(z_list)

    lines: list[str] = [
        "STAAD SPACE",
        "START JOB INFORMATION",
        f"ENGINEER DATE {datetime.now(timezone.utc).strftime('%d-%b-%y')}",
        f"JOB NAME {model.meta.name}",
        f"JOB CLIENT {model.meta.client or 'PEB 360'}",
        f"ENGINEER NAME {model.meta.engineer or 'PEB 360 Engine'}",
        f"JOB COMMENT Codes: {model.meta.primary_code} / {model.meta.load_code} / {model.meta.cold_formed_code}",
        "END JOB INFORMATION",
        "* NOTE: Preliminary export for independent FEA cross-checking.",
        "* Licensed structural engineer must review & stamp final design.",
        "INPUT WIDTH 79",
        "UNIT METER KN",
        "",
        "JOINT COORDINATES",
    ]

    # Map (frame_idx, node_id) -> staad_joint_id
    joint_map: dict[tuple[int, str], int] = {}
    pinned_joints: list[int] = []
    fixed_joints: list[int] = []
    next_j = 1
    for f_idx, z_mm in enumerate(z_list):
        zm = z_mm * MM_TO_M
        for n in frame.nodes:
            joint_map[(f_idx, n.id)] = next_j
            lines.append(f"{next_j} {n.x_mm * MM_TO_M:.4f} {n.y_mm * MM_TO_M:.4f} {zm:.4f}")
            if n.support == "pinned":
                pinned_joints.append(next_j)
            elif n.support == "fixed":
                fixed_joints.append(next_j)
            next_j += 1

    lines.append("")
    lines.append("MEMBER INCIDENCES")

    # Map (frame_idx, sub_element_id) -> staad_member_id
    member_map: dict[tuple[int, str], int] = {}
    # Group sub-elements by identical tapered section card to keep file compact
    prop_groups: dict[tuple[float, ...], list[int]] = {}
    next_m = 1
    for f_idx in range(n_frames):
        for se in frame.sub_elements:
            j_s = joint_map[(f_idx, se.start_node)]
            j_e = joint_map[(f_idx, se.end_node)]
            member_map[(f_idx, se.id)] = next_m
            lines.append(f"{next_m} {j_s} {j_e}")

            d1_tot = (se.d_start_mm + se.tf_top_mm + se.tf_bot_mm) * MM_TO_M
            d2_tot = (se.d_end_mm + se.tf_top_mm + se.tf_bot_mm) * MM_TO_M
            key = (
                round(d1_tot, 4),
                round(se.tw_mm * MM_TO_M, 5),
                round(d2_tot, 4),
                round(se.bf_top_mm * MM_TO_M, 4),
                round(se.tf_top_mm * MM_TO_M, 5),
                round(se.bf_bot_mm * MM_TO_M, 4),
                round(se.tf_bot_mm * MM_TO_M, 5),
            )
            prop_groups.setdefault(key, []).append(next_m)
            next_m += 1

    # Add longitudinal eave struts connecting frames (left & right eave nodes)
    eave_strut_ids: list[int] = []
    left_eave_node = next((n.id for n in frame.nodes if n.role == "eave_left"), None)
    right_eave_node = next((n.id for n in frame.nodes if n.role == "eave_right"), None)
    if n_frames > 1:
        for f_idx in range(n_frames - 1):
            for e_nid in (left_eave_node, right_eave_node):
                if e_nid and (f_idx, e_nid) in joint_map and (f_idx + 1, e_nid) in joint_map:
                    lines.append(f"{next_m} {joint_map[(f_idx, e_nid)]} {joint_map[(f_idx + 1, e_nid)]}")
                    eave_strut_ids.append(next_m)
                    next_m += 1

    # Add tension-only X-bracing rods in braced bays (from analysis lateral result)
    brace_ids: list[int] = []
    braced_bays = result.lateral.braced_bay_indices if result and result.lateral else [0, max(0, n_frames - 2)]
    braced_bays = sorted({b for b in braced_bays if 0 <= b < n_frames - 1})
    if n_frames > 1 and braced_bays:
        left_base = next((n.id for n in frame.nodes if n.support != "none" and n.x_mm < 100.0), None)
        right_base = next(
            (n.id for n in frame.nodes if n.support != "none" and n.x_mm > g.span_mm - 100.0), None
        )
        ridge_node = next((n.id for n in frame.nodes if n.role == "ridge"), None)
        for b in braced_bays:
            # Wall X-bracing on left & right sidewalls
            for base_n, eave_n in ((left_base, left_eave_node), (right_base, right_eave_node)):
                if base_n and eave_n:
                    lines.append(f"{next_m} {joint_map[(b, base_n)]} {joint_map[(b + 1, eave_n)]}")
                    brace_ids.append(next_m)
                    next_m += 1
                    lines.append(f"{next_m} {joint_map[(b, eave_n)]} {joint_map[(b + 1, base_n)]}")
                    brace_ids.append(next_m)
                    next_m += 1
            # Roof X-bracing from eaves to ridge
            if ridge_node:
                for eave_n in (left_eave_node, right_eave_node):
                    if eave_n:
                        lines.append(f"{next_m} {joint_map[(b, eave_n)]} {joint_map[(b + 1, ridge_node)]}")
                        brace_ids.append(next_m)
                        next_m += 1
                        lines.append(f"{next_m} {joint_map[(b, ridge_node)]} {joint_map[(b + 1, eave_n)]}")
                        brace_ids.append(next_m)
                        next_m += 1

    # Material definition
    e_kn_m2 = grade.e_mpa * 1000.0
    dens_kn_m3 = grade.density_kg_m3 * 9.80665 / 1000.0
    lines.extend(
        [
            "",
            "DEFINE MATERIAL START",
            "ISOTROPIC STEEL",
            f"E {e_kn_m2:.1f}",
            "POISSON 0.3",
            f"DENSITY {dens_kn_m3:.3f}",
            "ALPHA 1.2e-05",
            "DAMP 0.03",
            "TYPE STEEL",
            "STRENGTH RY 1.5 RT 1.2",
            "END DEFINE MATERIAL",
            "",
            "MEMBER PROPERTY",
        ]
    )

    for (d1, tw, d2, bft, tft, bfb, tfb), mids in prop_groups.items():
        for chunk in _chunk_ids(mids, 10):
            lines.append(
                f"{chunk} TAPERED {d1:.4f} {tw:.5f} {d2:.4f} {bft:.4f} {tft:.5f} {bfb:.4f} {tfb:.5f}"
            )

    if eave_strut_ids:
        for chunk in _chunk_ids(eave_strut_ids, 12):
            lines.append(f"{chunk} PRIS YD 0.150 ZD 0.150")
    if brace_ids:
        rod_dia_m = (result.lateral.wall_brace_rod_dia_mm if result and result.lateral else 20.0) * MM_TO_M
        for chunk in _chunk_ids(brace_ids, 12):
            lines.append(f"{chunk} PRIS YD {rod_dia_m:.4f}")

    lines.append("")
    lines.append("CONSTANTS")
    lines.append("MATERIAL STEEL ALL")

    if brace_ids:
        lines.append("")
        lines.append("MEMBER TENSION")
        for chunk in _chunk_ids(brace_ids, 12):
            lines.append(chunk)

    lines.append("")
    lines.append("SUPPORTS")
    if pinned_joints:
        for chunk in _chunk_ids(pinned_joints, 12):
            lines.append(f"{chunk} PINNED")
    if fixed_joints:
        for chunk in _chunk_ids(fixed_joints, 12):
            lines.append(f"{chunk} FIXED")

    # Primary Load Cases
    lines.append("")
    lines.append(f"* Wind Summary: Vb={ws.vb_mps} m/s, Vz={ws.vz_mps} m/s, pd={ws.pd_kpa} kPa")
    if ss.enabled:
        lines.append(f"* Seismic Summary: Zone {ss.zone}, Ah={ss.ah}, Vb={ss.base_shear_kn} kN")

    load_id_map: dict[str, int] = {}
    next_lc = 1
    for name, pset in primary_sets.items():
        load_id_map[name] = next_lc
        lines.append(f"LOAD {next_lc} LOADTYPE {_staad_load_type(name)} TITLE {name}")

        # Member loads (1 N/mm == 1 kN/m numerically)
        ml_lines: list[str] = []
        for se in frame.sub_elements:
            el = pset.element_loads.get(se.id)
            if not el:
                continue
            qx_kn_m = el.qx_n_per_mm
            qy_kn_m = el.qy_n_per_mm
            if abs(qx_kn_m) < 1e-6 and abs(qy_kn_m) < 1e-6:
                continue
            for f_idx in range(n_frames):
                trib_scale = 0.5 if (n_frames > 1 and (f_idx == 0 or f_idx == n_frames - 1)) else 1.0
                mid = member_map[(f_idx, se.id)]
                if abs(qy_kn_m) >= 1e-6:
                    ml_lines.append(f"{mid} UNI LY {qy_kn_m * trib_scale:.4f}")
                if abs(qx_kn_m) >= 1e-6:
                    ml_lines.append(f"{mid} UNI LX {qx_kn_m * trib_scale:.4f}")
        if ml_lines:
            lines.append("MEMBER LOAD")
            lines.extend(ml_lines)

        # Joint loads
        jl_lines: list[str] = []
        for nid, (fx, fy, mz) in pset.nodal_loads.items():
            if abs(fx) < 1e-3 and abs(fy) < 1e-3 and abs(mz) < 1e-3:
                continue
            for f_idx in range(n_frames):
                trib_scale = 0.5 if (n_frames > 1 and (f_idx == 0 or f_idx == n_frames - 1)) else 1.0
                jid = joint_map[(f_idx, nid)]
                parts = []
                if abs(fx) >= 1e-3:
                    parts.append(f"FX {fx * N_TO_KN * trib_scale:.4f}")
                if abs(fy) >= 1e-3:
                    parts.append(f"FY {fy * N_TO_KN * trib_scale:.4f}")
                if abs(mz) >= 1e-3:
                    parts.append(f"MZ {mz * NMM_TO_KNM * trib_scale:.4f}")
                if parts:
                    jl_lines.append(f"{jid} {' '.join(parts)}")
        if jl_lines:
            lines.append("JOINT LOAD")
            lines.extend(jl_lines)

        next_lc += 1

    # Combinations
    comb_num = 101
    for c in combos:
        terms = []
        for p_name, fac in c.factors.items():
            if p_name in load_id_map and abs(fac) > 1e-6:
                terms.append(f"{load_id_map[p_name]} {fac:.2f}")
        if not terms:
            continue
        lines.append(f"LOAD COMB {comb_num} {c.name}")
        lines.append(" ".join(terms))
        comb_num += 1

    lines.extend(
        [
            "",
            "PERFORM ANALYSIS",
            "PARAMETER 1",
            _staad_code_line(model.meta.primary_code),
            f"FYLD {grade.fy_mpa * 1000.0:.1f} ALL",
            f"FU {grade.fu_mpa * 1000.0:.1f} ALL",
            "CHECK CODE ALL",
            "FINISH",
            "",
        ]
    )

    return "\n".join(lines).encode("utf-8")
