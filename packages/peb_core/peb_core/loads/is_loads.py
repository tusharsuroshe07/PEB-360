"""Indian Standards load generator (IS 875 Parts 1–3:2015, IS 1893:2016, IS 800 Table 4).

Notes on transparency
---------------------
External pressure coefficients ``Cpe`` and terrain factor ``k2`` follow standard
tabular values from ``IS 875 (Part 3):2015`` (Tables 2, 5, 6) using linear
interpolation between bracketed ratios/angles. Engineers should verify final
project-specific coefficients (local zones, openings, topography) before stamping.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..geometry.frame_builder import BuiltFrame
from ..model.schema import (
    EnclosureClass,
    LoadArrow3D,
    ProjectModel,
    SeismicSummary,
    SoilType,
    WindSummary,
)
from ..solver.frame2d import ElementLoad


@dataclass
class PrimaryLoadSet:
    name: str
    description: str
    element_loads: dict[str, ElementLoad] = field(default_factory=dict)
    nodal_loads: dict[str, tuple[float, float, float]] = field(default_factory=dict)


@dataclass
class LoadCombinationDef:
    name: str
    category: str  # "uls_combo" | "sls_combo"
    factors: dict[str, float]


def _interp(x: float, xs: list[float], ys: list[float]) -> float:
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = (x - xs[i]) / (xs[i + 1] - xs[i])
            return ys[i] + t * (ys[i + 1] - ys[i])
    return ys[-1]


def compute_k2(height_m: float, terrain_category: int) -> float:
    """Terrain & height factor k2 per IS 875 (Part 3):2015 Table 2."""
    heights = [10.0, 15.0, 20.0, 30.0, 50.0]
    table = {
        1: [1.05, 1.09, 1.12, 1.15, 1.20],
        2: [1.00, 1.05, 1.07, 1.12, 1.17],
        3: [0.91, 0.97, 1.01, 1.06, 1.12],
        4: [0.80, 0.80, 0.80, 0.97, 1.02],
    }
    return _interp(height_m, heights, table[terrain_category])


def compute_cpi(enclosure: EnclosureClass) -> list[float]:
    if enclosure == EnclosureClass.LOW:
        return [0.2, -0.2]
    if enclosure == EnclosureClass.MEDIUM:
        return [0.5, -0.5]
    return [0.7, -0.7]


def compute_cpe_walls(h_over_w: float, l_over_w: float) -> dict[str, float]:
    """External wall pressure coefficients (global frame wind) per IS 875 Pt 3 Table 5."""
    if h_over_w <= 0.5:
        if l_over_w <= 1.5:
            return {"windward_0": 0.7, "leeward_0": -0.25, "side_90": -0.6}
        return {"windward_0": 0.7, "leeward_0": -0.3, "side_90": -0.7}
    if h_over_w <= 1.5:
        if l_over_w <= 1.5:
            return {"windward_0": 0.7, "leeward_0": -0.25, "side_90": -0.6}
        return {"windward_0": 0.7, "leeward_0": -0.3, "side_90": -0.7}
    return {"windward_0": 0.8, "leeward_0": -0.25, "side_90": -0.8}


def compute_cpe_roof(h_over_w: float, roof_slope_deg: float) -> dict[str, float]:
    """Pitched roof external pressure coefficients (IS 875 Pt 3 Table 6, interpolated)."""
    angles = [0.0, 5.0, 10.0, 20.0, 30.0]
    if h_over_w <= 0.5:
        ef_0 = [-0.8, -0.9, -1.2, -0.4, 0.0]
        gh_0 = [-0.4, -0.4, -0.4, -0.4, -0.4]
        roof_90 = -0.8
    elif h_over_w <= 1.5:
        ef_0 = [-0.9, -0.9, -1.1, -0.7, -0.2]
        gh_0 = [-0.6, -0.6, -0.6, -0.5, -0.5]
        roof_90 = -0.8
    else:
        ef_0 = [-1.3, -1.3, -1.3, -0.7, -0.2]
        gh_0 = [-0.6, -0.6, -0.6, -0.6, -0.5]
        roof_90 = -0.8

    return {
        "windward_0": _interp(roof_slope_deg, angles, ef_0),
        "leeward_0": _interp(roof_slope_deg, angles, gh_0),
        "both_90": roof_90,
    }


def _global_udl_to_local(gx: float, gy: float, angle_rad: float) -> ElementLoad:
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    qx = gx * c + gy * s
    qy = -gx * s + gy * c
    return ElementLoad(qx_n_per_mm=qx, qy_n_per_mm=qy)


def _add_elem_load(target: dict[str, ElementLoad], sid: str, add: ElementLoad) -> None:
    if sid in target:
        target[sid].qx_n_per_mm += add.qx_n_per_mm
        target[sid].qy_n_per_mm += add.qy_n_per_mm
    else:
        target[sid] = ElementLoad(qx_n_per_mm=add.qx_n_per_mm, qy_n_per_mm=add.qy_n_per_mm)


def _roof_live_load_kn_m2(base_ll: float, roof_slope_deg: float) -> float:
    """IS 875 (Part 2):1987 Table 2 slope reduction for inaccessible pitched roofs."""
    if base_ll <= 0.0:
        return 0.0
    if roof_slope_deg <= 10.0:
        return base_ll
    return max(0.40, base_ll - 0.02 * (roof_slope_deg - 10.0))


def _seismic_zone_factor(zone: str) -> float:
    return {"II": 0.10, "III": 0.16, "IV": 0.24, "V": 0.36}[zone]


def _sa_by_g(period_sec: float, soil: SoilType) -> float:
    """IS 1893 (Part 1):2016 Fig. 2 response spectrum (5% damping, equivalent static)."""
    if period_sec <= 0.10:
        return 1.0 + 15.0 * period_sec
    if soil == SoilType.ROCK_HARD:
        if period_sec <= 0.40:
            return 2.50
        if period_sec <= 4.00:
            return 1.00 / period_sec
        return 0.25
    if soil == SoilType.MEDIUM:
        if period_sec <= 0.55:
            return 2.50
        if period_sec <= 4.00:
            return 1.36 / period_sec
        return 0.34
    # Soil III (Soft)
    if period_sec <= 0.67:
        return 2.50
    if period_sec <= 4.00:
        return 1.67 / period_sec
    return 0.4175


def generate_is_loads(
    model: ProjectModel,
    frame: BuiltFrame,
) -> tuple[dict[str, PrimaryLoadSet], WindSummary, SeismicSummary, list[LoadArrow3D]]:
    """Generate primary IS 875 / IS 1893 load sets, summaries, and 3D visualization arrows."""
    g = model.geometry
    ld = model.loads
    trib_mm = g.typical_bay_width_mm
    z_mid = 0.5 * g.total_length_mm

    primary: dict[str, PrimaryLoadSet] = {}
    arrows: list[LoadArrow3D] = []

    def is_rafter(role: str) -> bool:
        return role.startswith("rafter_")

    def is_left_col(role: str) -> bool:
        return role == "column_left"

    def is_right_col(role: str) -> bool:
        return role == "column_right"

    def is_left_rafter(role: str) -> bool:
        return role.startswith("rafter_left")

    def is_right_rafter(role: str) -> bool:
        return role.startswith("rafter_right")

    # 1. Dead Load (DL): member self-weight + roof sheeting/purlin + wall sheeting/girt
    dl = PrimaryLoadSet(name="DL", description="Dead load (self-weight + sheeting/purlins/girts)")
    roof_dl_n_mm2 = ld.dead_roof_kn_m2 * 1e-3  # 1 kN/m^2 = 1e-3 N/mm^2
    wall_dl_n_mm2 = ld.dead_wall_kn_m2 * 1e-3
    for se in frame.sub_elements:
        gy = -se.self_weight_n_per_mm
        if is_rafter(se.role):
            # Roof dead load applied along sloped roof surface
            gy -= roof_dl_n_mm2 * trib_mm
        elif is_left_col(se.role) or is_right_col(se.role):
            gy -= wall_dl_n_mm2 * trib_mm
        _add_elem_load(dl.element_loads, se.id, _global_udl_to_local(0.0, gy, se.angle_rad))
    primary["DL"] = dl

    # 2. Collateral Load (CL): superimposed dead load on horizontal roof projection
    cl = PrimaryLoadSet(name="CL", description="Collateral / superimposed roof dead load")
    cl_n_mm2 = ld.collateral_kn_m2 * 1e-3
    for se in frame.sub_elements:
        if is_rafter(se.role) and cl_n_mm2 > 0:
            cos_a = abs(math.cos(se.angle_rad))
            gy = -cl_n_mm2 * trib_mm * cos_a
            _add_elem_load(cl.element_loads, se.id, _global_udl_to_local(0.0, gy, se.angle_rad))
    primary["CL"] = cl

    # 3. Roof Live Load (LL): IS 875 Part 2 on horizontal plan projection
    eff_ll = _roof_live_load_kn_m2(ld.live_roof_kn_m2, g.roof_slope_deg)
    ll = PrimaryLoadSet(name="LL", description=f"Roof live load (IS 875 Pt 2: {eff_ll:.2f} kN/m2)")
    ll_n_mm2 = eff_ll * 1e-3
    for se in frame.sub_elements:
        if is_rafter(se.role) and ll_n_mm2 > 0:
            cos_a = abs(math.cos(se.angle_rad))
            gy = -ll_n_mm2 * trib_mm * cos_a
            _add_elem_load(ll.element_loads, se.id, _global_udl_to_local(0.0, gy, se.angle_rad))
            if se.index % 3 == 0:
                n0 = frame.node_map[se.start_node]
                n1 = frame.node_map[se.end_node]
                arrows.append(
                    LoadArrow3D(
                        case_name="LL",
                        start=[0.5 * (n0.x_mm + n1.x_mm), 0.5 * (n0.y_mm + n1.y_mm), z_mid],
                        direction=[0.0, -1.0, 0.0],
                        magnitude_kn_m=round(abs(gy), 2),
                    )
                )
    # Apply user-defined concentrated nodal loads (e.g., equipment, monorail, imported STAAD joint loads)
    for cl_pt in getattr(ld, "custom_nodal_loads", []) or []:
        if cl_pt.node_id in frame.node_map:
            prev_fx, prev_fy, prev_mz = ll.nodal_loads.get(cl_pt.node_id, (0.0, 0.0, 0.0))
            ll.nodal_loads[cl_pt.node_id] = (
                prev_fx + cl_pt.fx_kn * 1000.0,
                prev_fy + cl_pt.fy_kn * 1000.0,
                prev_mz + cl_pt.mz_knm * 1e6,
            )
    primary["LL"] = ll

    # 4. Wind Loads (IS 875 Part 3:2015)
    w_in = ld.wind
    mean_h_m = 0.5 * (max(g.eave_height_left_mm, g.eave_height_right_mm) + frame.ridge_y_mm) / 1000.0
    k2 = compute_k2(mean_h_m, w_in.terrain_category)
    vz = w_in.basic_wind_speed_vb_mps * w_in.risk_factor_k1 * k2 * w_in.topography_factor_k3 * w_in.importance_factor_k4
    pz_pa = 0.6 * vz * vz
    pd_pa = max(0.70 * pz_pa, w_in.kd_directionality * w_in.ka_area_averaging * w_in.kc_combination * pz_pa)
    pz_kpa = pz_pa / 1000.0
    pd_kpa = pd_pa / 1000.0
    pd_n_mm2 = pd_kpa * 1e-3

    h_over_w = (max(g.eave_height_left_mm, g.eave_height_right_mm)) / g.span_mm
    l_over_w = g.total_length_mm / g.span_mm
    cpe_wall = compute_cpe_walls(h_over_w, l_over_w)
    cpe_roof = compute_cpe_roof(h_over_w, g.roof_slope_deg)
    cpis = compute_cpi(w_in.enclosure_class)

    def build_wind_case(name: str, desc: str, dir_mode: str, cpi: float) -> PrimaryLoadSet:
        """Apply net pressure p_net = (Cpe - Cpi) * pd perpendicular to external faces (+ = inward)."""
        ws = PrimaryLoadSet(name=name, description=desc)
        for se in frame.sub_elements:
            cp_net = 0.0
            # Outward unit normal for each building face:
            # Left col outward = (-1, 0), Right col outward = (+1, 0)
            # Roof outward = upward perpendicular to slope
            nx, ny = 0.0, 0.0
            if is_left_col(se.role):
                nx, ny = -1.0, 0.0
                if dir_mode == "0":
                    cp_net = cpe_wall["windward_0"] - cpi
                elif dir_mode == "180":
                    cp_net = cpe_wall["leeward_0"] - cpi
                else:
                    cp_net = cpe_wall["side_90"] - cpi
            elif is_right_col(se.role):
                nx, ny = 1.0, 0.0
                if dir_mode == "0":
                    cp_net = cpe_wall["leeward_0"] - cpi
                elif dir_mode == "180":
                    cp_net = cpe_wall["windward_0"] - cpi
                else:
                    cp_net = cpe_wall["side_90"] - cpi
            elif is_left_rafter(se.role):
                # Left rafter goes left->right (+dx, +dy); outward normal is (-sin, cos)
                nx, ny = -math.sin(se.angle_rad), math.cos(se.angle_rad)
                if dir_mode == "0":
                    cp_net = cpe_roof["windward_0"] - cpi
                elif dir_mode == "180":
                    cp_net = cpe_roof["leeward_0"] - cpi
                else:
                    cp_net = cpe_roof["both_90"] - cpi
            elif is_right_rafter(se.role):
                # Right rafter goes right->left (-dx, +dy); outward normal is (sin, -cos)
                nx, ny = math.sin(se.angle_rad), -math.cos(se.angle_rad)
                if ny < 0:
                    nx, ny = -nx, -ny
                if dir_mode == "0":
                    cp_net = cpe_roof["leeward_0"] - cpi
                elif dir_mode == "180":
                    cp_net = cpe_roof["windward_0"] - cpi
                else:
                    cp_net = cpe_roof["both_90"] - cpi
            else:
                continue

            # Positive cp_net pushes INWARD (-outward normal)
            q_mag = cp_net * pd_n_mm2 * trib_mm  # N/mm (+ = inward)
            gx = -nx * q_mag
            gy = -ny * q_mag
            _add_elem_load(ws.element_loads, se.id, _global_udl_to_local(gx, gy, se.angle_rad))

            if name == "WL_0_CPI_POS" and se.index % 3 == 0:
                n0 = frame.node_map[se.start_node]
                n1 = frame.node_map[se.end_node]
                sign_dir = -1.0 if q_mag >= 0 else 1.0
                arrows.append(
                    LoadArrow3D(
                        case_name=name,
                        start=[0.5 * (n0.x_mm + n1.x_mm), 0.5 * (n0.y_mm + n1.y_mm), z_mid],
                        direction=[round(sign_dir * nx, 4), round(sign_dir * ny, 4), 0.0],
                        magnitude_kn_m=round(abs(q_mag), 2),
                    )
                )
        return ws

    primary["WL_0_CPI_POS"] = build_wind_case("WL_0_CPI_POS", f"Wind 0 deg (+Cpi={cpis[0]})", "0", cpis[0])
    primary["WL_0_CPI_NEG"] = build_wind_case("WL_0_CPI_NEG", f"Wind 0 deg (-Cpi={cpis[1]})", "0", cpis[1])
    primary["WL_180_CPI_POS"] = build_wind_case("WL_180_CPI_POS", f"Wind 180 deg (+Cpi={cpis[0]})", "180", cpis[0])
    primary["WL_180_CPI_NEG"] = build_wind_case("WL_180_CPI_NEG", f"Wind 180 deg (-Cpi={cpis[1]})", "180", cpis[1])
    primary["WL_90_CPI_POS"] = build_wind_case("WL_90_CPI_POS", f"Wind 90 deg (+Cpi={cpis[0]})", "90", cpis[0])
    primary["WL_90_CPI_NEG"] = build_wind_case("WL_90_CPI_NEG", f"Wind 90 deg (-Cpi={cpis[1]})", "90", cpis[1])

    wind_summary = WindSummary(
        vb_mps=w_in.basic_wind_speed_vb_mps,
        vz_mps=round(vz, 3),
        k1=w_in.risk_factor_k1,
        k2=round(k2, 3),
        k3=w_in.topography_factor_k3,
        k4=w_in.importance_factor_k4,
        pz_kpa=round(pz_kpa, 3),
        pd_kpa=round(pd_kpa, 3),
        cpi_values=cpis,
        cpe_by_zone={"wall": cpe_wall, "roof": cpe_roof},
    )

    # 5. Seismic Load (IS 1893 Part 1:2016 — Equivalent Static)
    s_in = ld.seismic
    z_fac = _seismic_zone_factor(s_in.zone)
    h_m = frame.ridge_y_mm / 1000.0
    t_sec = 0.085 * (h_m ** 0.75)  # Steel moment frame empirical period
    sa_g = _sa_by_g(t_sec, s_in.soil_type)
    ah = (z_fac / 2.0) * (s_in.importance_factor_i / s_in.response_reduction_r) * sa_g

    # Seismic weight per frame (DL + CL + 0% roof LL per IS 1893 Cl. 7.3.1 for inaccessible roofs)
    frame_dl_n = sum(
        (se.self_weight_n_per_mm + (roof_dl_n_mm2 * trib_mm if is_rafter(se.role) else 0.0) + (cl_n_mm2 * trib_mm * abs(math.cos(se.angle_rad)) if is_rafter(se.role) else 0.0))
        * se.length_mm
        for se in frame.sub_elements
    )
    vb_n = ah * frame_dl_n if s_in.enabled else 0.0

    el_pos = PrimaryLoadSet(name="EL_X_POS", description="Seismic +X (IS 1893 Eq. Static)")
    el_neg = PrimaryLoadSet(name="EL_X_NEG", description="Seismic -X (IS 1893 Eq. Static)")
    if s_in.enabled and vb_n > 0:
        # Distribute base shear to left eave, ridge (if gable), and right eave
        if "N_RIDGE" in frame.node_map:
            dist = [("N_EL", 0.25), ("N_RIDGE", 0.50), ("N_ER", 0.25)]
        else:
            dist = [("N_EL", 0.50), ("N_ER", 0.50)]
        for nid, frac in dist:
            el_pos.nodal_loads[nid] = (vb_n * frac, 0.0, 0.0)
            el_neg.nodal_loads[nid] = (-vb_n * frac, 0.0, 0.0)
    primary["EL_X_POS"] = el_pos
    primary["EL_X_NEG"] = el_neg

    seismic_summary = SeismicSummary(
        enabled=s_in.enabled,
        zone=s_in.zone,
        zone_factor_z=z_fac,
        period_sec=round(t_sec, 3),
        sa_by_g=round(sa_g, 3),
        ah=round(ah, 4),
        seismic_weight_kn=round(frame_dl_n / 1000.0, 2),
        base_shear_kn=round(vb_n / 1000.0, 2),
    )

    # 6. Accessory Loads fed directly into the 2D portal frame FEA (Crane, Canopy, Mezzanine)
    acc = model.accessories_config
    if acc.enable_crane:
        cr_set = PrimaryLoadSet(name="CRANE", description=f"EOT Crane {acc.crane_capacity_mt:.0f} MT wheel + surge")
        cap_n = acc.crane_capacity_mt * 9806.65
        p_max_v = 0.85 * cap_n * 1.25  # governing factored-equiv wheel reaction (+25% impact)
        p_min_v = 0.30 * cap_n
        ecc_mm = 450.0
        h_surge = 0.10 * cap_n  # transverse lateral surge
        # Apply on nearest column sub-node to rail height
        rail_y = min(acc.crane_rail_height_mm, min(g.eave_height_left_mm, g.eave_height_right_mm) - 1000.0)
        for col_role, sign_e, v_load in (("column_left", 1.0, p_max_v), ("column_right", -1.0, p_min_v)):
            col_nodes = [
                frame.node_map[se.start_node]
                for se in frame.sub_elements
                if se.role == col_role and frame.node_map[se.start_node].support == "none"
            ]
            if not col_nodes:
                col_nodes = [frame.node_map["N_EL" if col_role == "column_left" else "N_ER"]]
            target = min(col_nodes, key=lambda n: abs(n.y_mm - rail_y))
            # Downward vertical wheel load, horizontal surge (+X), eccentric moment M = P * e
            # Left col bracket faces +X -> downward load causes clockwise (-rz) moment; right col counter-clockwise (+rz)
            cr_set.nodal_loads[target.id] = (h_surge * 0.5, -v_load, -sign_e * v_load * ecc_mm)
        primary["CRANE"] = cr_set

    if acc.enable_canopy:
        cn_set = PrimaryLoadSet(name="CANOPY", description=f"Eave canopy ({acc.canopy_side}, {acc.canopy_projection_mm/1000:.1f}m proj)")
        proj_mm = acc.canopy_projection_mm
        w_cn = (0.20 + 0.75) * 1e-3 * trib_mm  # DL+LL kN/m^2 -> N/mm
        v_cn = w_cn * proj_mm
        m_cn = v_cn * (0.5 * proj_mm)
        if acc.canopy_side in ("left", "both"):
            cn_set.nodal_loads["N_EL"] = (0.0, -v_cn, m_cn)
        if acc.canopy_side in ("right", "both"):
            cn_set.nodal_loads["N_ER"] = (0.0, -v_cn, -m_cn)
        primary["CANOPY"] = cn_set

    if acc.enable_mezzanine:
        mz_set = PrimaryLoadSet(name="MEZZ", description=f"Mezzanine girder reactions (LL={acc.mezzanine_live_load_kpa:.1f} kPa)")
        w_mz = (3.0 + acc.mezzanine_live_load_kpa) * 1e-3 * trib_mm
        # Assume 1/4 span tributary carried by main exterior columns (remaining by internal mezzanine cols)
        v_mz = w_mz * (0.25 * g.span_mm)
        target_y = min(acc.mezzanine_height_mm, min(g.eave_height_left_mm, g.eave_height_right_mm) - 1000.0)
        for col_role, sign_e in (("column_left", 1.0), ("column_right", -1.0)):
            col_nodes = [
                frame.node_map[se.start_node]
                for se in frame.sub_elements
                if se.role == col_role and frame.node_map[se.start_node].support == "none"
            ]
            if not col_nodes:
                continue
            target = min(col_nodes, key=lambda n: abs(n.y_mm - target_y))
            mz_set.nodal_loads[target.id] = (0.0, -v_mz, -sign_e * v_mz * 250.0)
        primary["MEZZ"] = mz_set

    return primary, wind_summary, seismic_summary, arrows


def get_is800_combinations(include_seismic: bool = True) -> list[LoadCombinationDef]:
    """Standard ULS and SLS combinations per IS 800:2007 Table 4."""
    combos = [
        # Gravity ULS
        LoadCombinationDef("1.5(DL+CL+LL)", "uls_combo", {"DL": 1.5, "CL": 1.5, "LL": 1.5}),
        # Wind ULS (with LL)
        LoadCombinationDef("1.2(DL+CL+LL+WL0+)", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 1.2, "WL_0_CPI_POS": 1.2}),
        LoadCombinationDef("1.2(DL+CL+LL+WL0-)", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 1.2, "WL_0_CPI_NEG": 1.2}),
        LoadCombinationDef("1.2(DL+CL+LL+WL90+)", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 1.2, "WL_90_CPI_POS": 1.2}),
        LoadCombinationDef("1.2(DL+CL+LL+WL90-)", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 1.2, "WL_90_CPI_NEG": 1.2}),
        # Wind ULS (no LL)
        LoadCombinationDef("1.5(DL+CL+WL0+)", "uls_combo", {"DL": 1.5, "CL": 1.5, "WL_0_CPI_POS": 1.5}),
        LoadCombinationDef("1.5(DL+CL+WL0-)", "uls_combo", {"DL": 1.5, "CL": 1.5, "WL_0_CPI_NEG": 1.5}),
        LoadCombinationDef("1.5(DL+CL+WL180+)", "uls_combo", {"DL": 1.5, "CL": 1.5, "WL_180_CPI_POS": 1.5}),
        LoadCombinationDef("1.5(DL+CL+WL180-)", "uls_combo", {"DL": 1.5, "CL": 1.5, "WL_180_CPI_NEG": 1.5}),
        LoadCombinationDef("1.5(DL+CL+WL90+)", "uls_combo", {"DL": 1.5, "CL": 1.5, "WL_90_CPI_POS": 1.5}),
        # Uplift / overturning reversal (0.9 DL + 1.5 WL)
        LoadCombinationDef("0.9DL+1.5WL0+", "uls_combo", {"DL": 0.9, "WL_0_CPI_POS": 1.5}),
        LoadCombinationDef("0.9DL+1.5WL90+", "uls_combo", {"DL": 0.9, "WL_90_CPI_POS": 1.5}),
        # Serviceability (SLS)
        LoadCombinationDef("SLS: DL+CL+LL", "sls_combo", {"DL": 1.0, "CL": 1.0, "LL": 1.0}),
        LoadCombinationDef("SLS: DL+CL+WL0+", "sls_combo", {"DL": 1.0, "CL": 1.0, "WL_0_CPI_POS": 1.0}),
        LoadCombinationDef("SLS: DL+CL+WL0-", "sls_combo", {"DL": 1.0, "CL": 1.0, "WL_0_CPI_NEG": 1.0}),
        LoadCombinationDef("SLS: DL+CL+0.8LL+0.8WL0+", "sls_combo", {"DL": 1.0, "CL": 1.0, "LL": 0.8, "WL_0_CPI_POS": 0.8}),
    ]
    if include_seismic:
        combos.extend(
            [
                LoadCombinationDef("1.5(DL+CL+EL+)", "uls_combo", {"DL": 1.5, "CL": 1.5, "EL_X_POS": 1.5}),
                LoadCombinationDef("1.5(DL+CL+EL-)", "uls_combo", {"DL": 1.5, "CL": 1.5, "EL_X_NEG": 1.5}),
                LoadCombinationDef("1.2(DL+CL+LL+EL+)", "uls_combo", {"DL": 1.2, "CL": 1.2, "LL": 1.2, "EL_X_POS": 1.2}),
                LoadCombinationDef("0.9DL+1.5EL+", "uls_combo", {"DL": 0.9, "EL_X_POS": 1.5}),
                LoadCombinationDef("SLS: DL+CL+EL+", "sls_combo", {"DL": 1.0, "CL": 1.0, "EL_X_POS": 1.0}),
            ]
        )
    return combos
