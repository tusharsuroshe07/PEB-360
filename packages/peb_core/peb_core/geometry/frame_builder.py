"""Parametric PEB portal frame builder and tapered I-section discretization."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..model.schema import (
    MemberDefinition,
    Node2D,
    ProjectModel,
    PurlinGirtInfo,
    SubElement,
    TaperedISection,
)


def compute_i_section_properties(
    dw: float,
    tw: float,
    bf_top: float,
    tf_top: float,
    bf_bot: float,
    tf_bot: float,
    density_kg_m3: float = 7850.0,
) -> dict[str, float]:
    """Exact cross-section properties for a doubly or singly symmetric built-up I-section.

    Coordinates measured from bottom outer face (``y = 0``).
    Strong axis is ``Z`` (bending in the 2D frame plane), weak axis is ``Y``.
    """
    a_bot = bf_bot * tf_bot
    a_web = dw * tw
    a_top = bf_top * tf_top
    area = a_bot + a_web + a_top

    y_bot = tf_bot / 2.0
    y_web = tf_bot + dw / 2.0
    y_top = tf_bot + dw + tf_top / 2.0
    total_depth = tf_bot + dw + tf_top

    y_na = (a_bot * y_bot + a_web * y_web + a_top * y_top) / area

    # Strong-axis moment of inertia Iz (mm^4)
    iz_bot = (bf_bot * tf_bot**3) / 12.0 + a_bot * (y_bot - y_na) ** 2
    iz_web = (tw * dw**3) / 12.0 + a_web * (y_web - y_na) ** 2
    iz_top = (bf_top * tf_top**3) / 12.0 + a_top * (y_top - y_na) ** 2
    iz = iz_bot + iz_web + iz_top

    # Weak-axis moment of inertia Iy (mm^4)
    iy = (tf_bot * bf_bot**3) / 12.0 + (dw * tw**3) / 12.0 + (tf_top * bf_top**3) / 12.0

    # Elastic section moduli (mm^3)
    zez_bot = iz / y_na
    zez_top = iz / (total_depth - y_na)

    # Plastic neutral axis (exact area bisection)
    half_a = area / 2.0
    if a_bot >= half_a:
        y_pna = half_a / bf_bot
    elif a_bot + a_web >= half_a:
        y_pna = tf_bot + (half_a - a_bot) / tw
    else:
        y_pna = tf_bot + dw + (half_a - a_bot - a_web) / bf_top

    # Plastic section modulus Zpz about PNA
    def _first_moment_region(y0: float, y1: float, width: float) -> float:
        if y1 <= y0:
            return 0.0
        if y1 <= y_pna:
            return width * (y1 - y0) * (y_pna - 0.5 * (y0 + y1))
        if y0 >= y_pna:
            return width * (y1 - y0) * (0.5 * (y0 + y1) - y_pna)
        return _first_moment_region(y0, y_pna, width) + _first_moment_region(y_pna, y1, width)

    zpz = (
        _first_moment_region(0.0, tf_bot, bf_bot)
        + _first_moment_region(tf_bot, tf_bot + dw, tw)
        + _first_moment_region(tf_bot + dw, total_depth, bf_top)
    )

    # St. Venant torsion constant J (mm^4)
    j = (bf_bot * tf_bot**3 + bf_top * tf_top**3 + dw * tw**3) / 3.0

    # Warping constant Iw (mm^6)
    h_f = dw + 0.5 * (tf_top + tf_bot)
    iy_top = (tf_top * bf_top**3) / 12.0
    iy_bot = (tf_bot * bf_bot**3) / 12.0
    iw = (h_f**2) * (iy_top * iy_bot) / (iy_top + iy_bot)

    # Shear area of web per IS 800 Cl. 8.4.1 (welded section: d * tw)
    av = dw * tw

    ry = math.sqrt(iy / area)
    rz = math.sqrt(iz / area)

    # Self-weight: N/mm = (mm^2 * 1e-6 m^2) * kg/m^3 * 9.81e-3 N/mm? Wait:
    # A [mm^2] * 1 [mm] = A * 1e-9 m^3; mass = A * 1e-9 * density [kg/mm]; weight = mass * 9.81 [N/mm]
    sw_n_per_mm = area * 1e-9 * density_kg_m3 * 9.80665

    return {
        "area_mm2": area,
        "iz_mm4": iz,
        "iy_mm4": iy,
        "av_mm2": av,
        "zez_top_mm3": zez_top,
        "zez_bot_mm3": zez_bot,
        "zpz_mm3": zpz,
        "j_mm4": j,
        "iw_mm6": iw,
        "ry_mm": ry,
        "rz_mm": rz,
        "y_na_mm": y_na,
        "total_depth_mid_mm": total_depth,
        "self_weight_n_per_mm": sw_n_per_mm,
    }


@dataclass
class BuiltFrame:
    nodes: list[Node2D]
    node_map: dict[str, Node2D]
    members: list[MemberDefinition]
    sub_elements: list[SubElement]
    frame_z_positions_mm: list[float]
    secondary_members_3d: list[PurlinGirtInfo]
    ridge_x_mm: float
    ridge_y_mm: float


def build_frame(model: ProjectModel) -> BuiltFrame:
    """Build analytical 2D frame nodes, logical members, tapered sub-elements, and 3D context."""
    g = model.geometry
    sec = model.sections
    grade = model.meta.steel_grade

    span = g.span_mm
    topology = getattr(g, "building_topology", "gable")
    h_l = g.eave_height_left_mm
    h_r = g.eave_height_right_mm
    slope_rad = math.radians(g.roof_slope_deg)

    if topology == "mono_slope":
        h_r = h_l + span * math.tan(slope_rad)
        ridge_x = span
        ridge_y = h_r
    elif topology == "lean_to":
        h_l = h_r + span * math.tan(slope_rad)
        ridge_x = 0.0
        ridge_y = h_l
    elif topology == "multi_gable":
        h_valley = min(h_l, h_r)
        h_l = h_valley
        h_r = h_valley
        ridge_x = span * 0.25
        ridge_y = h_valley + (span * 0.25) * math.tan(slope_rad)
    elif topology == "saw_tooth":
        h_valley = min(h_l, h_r)
        h_l = h_valley
        h_r = h_valley
        ridge_x = span * 0.3333
        ridge_y = h_valley + max(1200.0, (span / 3.0) * math.tan(max(slope_rad, math.radians(10.0))))
    elif topology == "curved_arch":
        h_val = min(h_l, h_r)
        h_l = h_val
        h_r = h_val
        ridge_x = span * 0.5
        ridge_y = h_val + max(1500.0, span * 0.14)
    else:
        ridge_x = span * g.ridge_offset_ratio
        # Ridge height satisfies the specified roof slope from the taller eave or left eave
        ridge_y = max(h_l + ridge_x * math.tan(slope_rad), h_r + (span - ridge_x) * math.tan(slope_rad))

    def roof_y_at(x: float) -> float:
        if topology in ("mono_slope", "lean_to"):
            return h_l + (h_r - h_l) * (x / span)
        if topology == "multi_gable":
            half = span * 0.5
            local_x = x if x <= half else x - half
            qtr = half * 0.5
            if local_x <= qtr:
                return h_l + (ridge_y - h_l) * (local_x / qtr)
            return h_l + (ridge_y - h_l) * ((half - local_x) / qtr)
        if topology == "saw_tooth":
            bay_w = span / 3.0
            local_x = min(bay_w, x % bay_w if x < span else bay_w)
            return h_l + (ridge_y - h_l) * (local_x / max(bay_w * 0.85, 1.0)) if local_x <= bay_w * 0.85 else ridge_y - (ridge_y - h_l) * ((local_x - bay_w * 0.85) / max(bay_w * 0.15, 1.0))
        if topology == "curved_arch":
            t = (x / span) * 2.0 - 1.0
            return h_l + (ridge_y - h_l) * max(0.0, 1.0 - t * t)
        if x <= ridge_x:
            return h_l + (ridge_y - h_l) * (x / ridge_x)
        return h_r + (ridge_y - h_r) * ((span - x) / (span - ridge_x))

    if topology == "gable":
        haunch_len_l = ridge_x * sec.haunch_length_ratio
        haunch_len_r = (span - ridge_x) * sec.haunch_length_ratio
    else:
        haunch_len_l = span * min(0.25, sec.haunch_length_ratio)
        haunch_len_r = span * min(0.25, sec.haunch_length_ratio)

    nodes: list[Node2D] = []
    node_map: dict[str, Node2D] = {}

    def add_node(nid: str, x: float, y: float, support: str = "none", role: str = "interior") -> Node2D:
        if nid in node_map:
            return node_map[nid]
        n = Node2D(id=nid, x_mm=round(x, 4), y_mm=round(y, 4), support=support, role=role)  # type: ignore[arg-type]
        nodes.append(n)
        node_map[nid] = n
        return n

    base_sup = g.base_condition.value

    n_bl = add_node("N_BL", 0.0, 0.0, support=base_sup, role="base_left")
    n_el = add_node("N_EL", 0.0, h_l, role="eave_left")
    n_er = add_node("N_ER", span, h_r, role="eave_right")
    n_br = add_node("N_BR", span, 0.0, support=base_sup, role="base_right")
    if topology == "gable":
        n_hl = add_node("N_HL", haunch_len_l, roof_y_at(haunch_len_l), role="haunch_left")
        n_rd = add_node("N_RIDGE", ridge_x, ridge_y, role="ridge")
        n_hr = add_node("N_HR", span - haunch_len_r, roof_y_at(span - haunch_len_r), role="haunch_right")
    elif topology == "multi_gable":
        n_rd1 = add_node("N_RIDGE", span * 0.25, ridge_y, role="ridge")
        n_val = add_node("N_VALLEY", span * 0.50, h_l, role="interior_top")
        n_vbot = add_node("N_IB_1", span * 0.50, 0.0, support="pinned", role="interior_base")
        n_rd2 = add_node("N_RIDGE_2", span * 0.75, ridge_y, role="ridge_2")
        n_hl = n_rd1
        n_hr = n_rd2
        n_rd = n_rd1
    elif topology == "saw_tooth":
        b1 = span / 3.0
        b2 = 2.0 * span / 3.0
        st_p1 = add_node("N_ST_P1", b1 * 0.82, ridge_y, role="ridge")
        st_v1 = add_node("N_ST_V1", b1, h_l, role="interior_top")
        st_b1 = add_node("N_IB_1", b1, 0.0, support="pinned", role="interior_base")
        st_p2 = add_node("N_ST_P2", b1 + b1 * 0.82, ridge_y, role="ridge_2")
        st_v2 = add_node("N_ST_V2", b2, h_l, role="interior_top")
        st_b2 = add_node("N_IB_2", b2, 0.0, support="pinned", role="interior_base")
        st_p3 = add_node("N_ST_P3", b2 + b1 * 0.82, ridge_y, role="ridge_3")
        n_hl = st_p1
        n_hr = st_p3
        n_rd = st_p1
    elif topology == "curved_arch":
        n_a1 = add_node("N_ARCH_1", span * 0.20, roof_y_at(span * 0.20), role="haunch_left")
        n_a2 = add_node("N_ARCH_2", span * 0.35, roof_y_at(span * 0.35), role="arch_seg")
        n_rd = add_node("N_RIDGE", span * 0.50, ridge_y, role="ridge")
        n_a3 = add_node("N_ARCH_3", span * 0.65, roof_y_at(span * 0.65), role="arch_seg")
        n_a4 = add_node("N_ARCH_4", span * 0.80, roof_y_at(span * 0.80), role="haunch_right")
        n_hl = n_a1
        n_hr = n_a4
    else:
        n_hl = add_node("N_HL", haunch_len_l, roof_y_at(haunch_len_l), role="haunch_left")
        n_hr = add_node("N_HR", span - haunch_len_r, roof_y_at(span - haunch_len_r), role="haunch_right")
        n_rd = n_er if topology == "mono_slope" else n_el

    members: list[MemberDefinition] = []

    def add_member(
        mid: str,
        role: str,
        n_start: Node2D,
        n_end: Node2D,
        section: TaperedISection,
        unbraced_outer: float,
        unbraced_inner: float,
        k_major: float = 1.0,
        k_minor: float = 1.0,
        pinned_ends: bool = False,
    ) -> None:
        dx = n_end.x_mm - n_start.x_mm
        dy = n_end.y_mm - n_start.y_mm
        length = math.hypot(dx, dy)
        ang = math.degrees(math.atan2(dy, dx))
        members.append(
            MemberDefinition(
                id=mid,
                role=role,
                start_node=n_start.id,
                end_node=n_end.id,
                section=section,
                length_mm=length,
                angle_deg=ang,
                unbraced_outer_mm=min(unbraced_outer, length),
                unbraced_inner_mm=min(unbraced_inner, length),
                effective_length_factor_major=k_major,
                effective_length_factor_minor=k_minor,
                is_pinned_both_ends=pinned_ends,
            )
        )

    fly_spacing = g.purlin_spacing_mm * g.fly_brace_every_n_purlins
    k_col = 2.0 if g.base_condition.value == "pinned" else 1.2

    add_member("C_L", "column_left", n_bl, n_el, sec.column, g.girt_spacing_mm, fly_spacing, k_major=k_col)
    add_member("C_R", "column_right", n_br, n_er, sec.column, g.girt_spacing_mm, fly_spacing, k_major=k_col)

    if topology == "multi_gable":
        # Twin gable portal frame with central pinned valley column
        ic_sec = sec.interior_column or TaperedISection(
            d_start_mm=300.0, d_end_mm=300.0, tw_mm=6.0,
            bf_top_mm=200.0, tf_top_mm=10.0, bf_bot_mm=200.0, tf_bot_mm=10.0,
        )
        add_member("R_LH", "rafter_left_haunch", n_el, n_rd1, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing, k_major=1.0)
        add_member("R_LM", "rafter_left_mid", n_rd1, n_val, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing, k_major=1.0)
        add_member("R_RM", "rafter_right_mid", n_val, n_rd2, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing, k_major=1.0)
        add_member("R_RH", "rafter_right_haunch", n_er, n_rd2, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing, k_major=1.0)
        add_member("C_I1", "interior_column", n_vbot, n_val, ic_sec, g.girt_spacing_mm, g.girt_spacing_mm, k_major=1.0, pinned_ends=True)
    elif topology == "saw_tooth":
        ic_sec = sec.interior_column or TaperedISection(
            d_start_mm=280.0, d_end_mm=280.0, tw_mm=6.0,
            bf_top_mm=200.0, tf_top_mm=10.0, bf_bot_mm=200.0, tf_bot_mm=10.0,
        )
        add_member("R_LH", "rafter_left_haunch", n_el, st_p1, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing)
        add_member("R_ST1", "rafter_left_mid", st_p1, st_v1, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
        add_member("C_I1", "interior_column", st_b1, st_v1, ic_sec, g.girt_spacing_mm, g.girt_spacing_mm, pinned_ends=True)
        add_member("R_LM", "rafter_left_mid", st_v1, st_p2, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
        add_member("R_ST2", "rafter_right_mid", st_p2, st_v2, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
        add_member("C_I2", "interior_column", st_b2, st_v2, ic_sec, g.girt_spacing_mm, g.girt_spacing_mm, pinned_ends=True)
        add_member("R_RM", "rafter_right_mid", st_v2, st_p3, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
        add_member("R_RH", "rafter_right_haunch", n_er, st_p3, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing)
    elif topology == "curved_arch":
        add_member("R_LH", "rafter_left_haunch", n_el, n_a1, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing)
        add_member("R_A1", "rafter_left_mid", n_a1, n_a2, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
        add_member("R_LM", "rafter_left_mid", n_a2, n_rd, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
        add_member("R_RM", "rafter_right_mid", n_a3, n_rd, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
        add_member("R_A2", "rafter_right_mid", n_a4, n_a3, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
        add_member("R_RH", "rafter_right_haunch", n_er, n_a4, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing)
    elif topology in ("mono_slope", "lean_to"):
        # Single continuous sloped rafter from left eave -> left haunch -> [interior cols] -> right haunch -> right eave
        add_member("R_LH", "rafter_left_haunch", n_el, n_hl, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing, k_major=1.0)
        int_xs = sorted([x for x in g.interior_column_positions_mm if n_hl.x_mm + 50.0 < x < n_hr.x_mm - 50.0])
        curr = n_hl
        seg_idx = 0
        for idx, ix in enumerate(int_xs):
            top_n = add_node(f"N_IT_{idx+1}", ix, roof_y_at(ix), role="interior_top")
            bot_n = add_node(f"N_IB_{idx+1}", ix, 0.0, support="pinned", role="interior_base")
            add_member(f"R_LM_{seg_idx+1}", "rafter_left_mid", curr, top_n, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
            seg_idx += 1
            ic_sec = sec.interior_column or TaperedISection(
                d_start_mm=250.0, d_end_mm=250.0, tw_mm=6.0,
                bf_top_mm=200.0, tf_top_mm=10.0, bf_bot_mm=200.0, tf_bot_mm=10.0,
            )
            add_member(f"C_I{idx+1}", "interior_column", bot_n, top_n, ic_sec, g.girt_spacing_mm, g.girt_spacing_mm, k_major=1.0, pinned_ends=True)
            curr = top_n
        add_member("R_LM" if seg_idx == 0 else f"R_LM_{seg_idx+1}", "rafter_left_mid", curr, n_hr, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
        add_member("R_RH", "rafter_right_haunch", n_er, n_hr, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing, k_major=1.0)
    else:
        add_member("R_LH", "rafter_left_haunch", n_el, n_hl, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing, k_major=1.0)

        # Split left/right mid-rafters if interior columns land inside them
        left_int_xs = sorted([x for x in g.interior_column_positions_mm if x < ridge_x])
        right_int_xs = sorted([x for x in g.interior_column_positions_mm if x >= ridge_x])

        # Build left rafter chain from N_HL to N_RIDGE
        curr = n_hl
        seg_idx = 0
        for idx, ix in enumerate(left_int_xs):
            top_n = add_node(f"N_IT_{idx+1}", ix, roof_y_at(ix), role="interior_top")
            bot_n = add_node(f"N_IB_{idx+1}", ix, 0.0, support="pinned", role="interior_base")
            if abs(ix - curr.x_mm) > 50.0:
                add_member(f"R_LM_{seg_idx+1}", "rafter_left_mid", curr, top_n, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
                seg_idx += 1
            ic_sec = sec.interior_column or TaperedISection(
                d_start_mm=250.0, d_end_mm=250.0, tw_mm=6.0,
                bf_top_mm=200.0, tf_top_mm=10.0, bf_bot_mm=200.0, tf_bot_mm=10.0,
            )
            add_member(f"C_I{idx+1}", "interior_column", bot_n, top_n, ic_sec, g.girt_spacing_mm, g.girt_spacing_mm, k_major=1.0, pinned_ends=True)
            curr = top_n
        if abs(n_rd.x_mm - curr.x_mm) > 50.0:
            add_member("R_LM" if seg_idx == 0 else f"R_LM_{seg_idx+1}", "rafter_left_mid", curr, n_rd, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)

        # Note: for right rafters we orient from right eave inward so `d_start` is at knee (deep) and `d_end` at ridge
        add_member("R_RH", "rafter_right_haunch", n_er, n_hr, sec.rafter_haunch, g.purlin_spacing_mm, fly_spacing, k_major=1.0)

        curr = n_hr
        seg_idx = 0
        for idx, ix in enumerate(reversed(right_int_xs)):
            global_idx = len(left_int_xs) + (len(right_int_xs) - idx)
            if abs(ix - ridge_x) <= 50.0:
                top_n = n_rd
            else:
                top_n = add_node(f"N_IT_{global_idx}", ix, roof_y_at(ix), role="interior_top")
            bot_n = add_node(f"N_IB_{global_idx}", ix, 0.0, support="pinned", role="interior_base")
            if abs(ix - curr.x_mm) > 50.0:
                add_member(f"R_RM_{seg_idx+1}", "rafter_right_mid", curr, top_n, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)
                seg_idx += 1
            ic_sec = sec.interior_column or TaperedISection(
                d_start_mm=250.0, d_end_mm=250.0, tw_mm=6.0,
                bf_top_mm=200.0, tf_top_mm=10.0, bf_bot_mm=200.0, tf_bot_mm=10.0,
            )
            add_member(f"C_I{global_idx}", "interior_column", bot_n, top_n, ic_sec, g.girt_spacing_mm, g.girt_spacing_mm, k_major=1.0, pinned_ends=True)
            curr = top_n
        if abs(n_rd.x_mm - curr.x_mm) > 50.0:
            add_member("R_RM" if seg_idx == 0 else f"R_RM_{seg_idx+1}", "rafter_right_mid", curr, n_rd, sec.rafter_mid, g.purlin_spacing_mm, fly_spacing)

    # Discretize each member into sub-elements
    sub_elements: list[SubElement] = []
    n_sub_base = g.sub_elements_per_member

    for m in members:
        ns = node_map[m.start_node]
        ne = node_map[m.end_node]
        sec_m = m.section
        # Shorter haunch / interior columns still get at least 4 sub-elements
        n_sub = max(4, min(n_sub_base, int(round(n_sub_base * max(0.5, m.length_mm / 6000.0)))))
        if abs(sec_m.d_end_mm - sec_m.d_start_mm) < 1.0 and m.is_pinned_both_ends:
            n_sub = 4

        prev_n = ns
        ang_rad = math.atan2(ne.y_mm - ns.y_mm, ne.x_mm - ns.x_mm)
        sub_len = m.length_mm / n_sub

        for i in range(n_sub):
            t0 = i / n_sub
            t1 = (i + 1) / n_sub
            tm = 0.5 * (t0 + t1)

            if i == n_sub - 1:
                next_n = ne
            else:
                nx = ns.x_mm + (ne.x_mm - ns.x_mm) * t1
                ny = ns.y_mm + (ne.y_mm - ns.y_mm) * t1
                next_n = add_node(f"{m.id}_N{i+1}", nx, ny, role="sub_node")

            d0 = sec_m.d_start_mm + (sec_m.d_end_mm - sec_m.d_start_mm) * t0
            d1 = sec_m.d_start_mm + (sec_m.d_end_mm - sec_m.d_start_mm) * t1
            dm = 0.5 * (d0 + d1)

            props = compute_i_section_properties(
                dw=dm,
                tw=sec_m.tw_mm,
                bf_top=sec_m.bf_top_mm,
                tf_top=sec_m.tf_top_mm,
                bf_bot=sec_m.bf_bot_mm,
                tf_bot=sec_m.tf_bot_mm,
                density_kg_m3=grade.density_kg_m3,
            )

            sub_elements.append(
                SubElement(
                    id=f"{m.id}_S{i+1}",
                    member_id=m.id,
                    role=m.role,
                    index=i,
                    start_node=prev_n.id,
                    end_node=next_n.id,
                    length_mm=sub_len,
                    angle_rad=ang_rad,
                    d_start_mm=d0,
                    d_end_mm=d1,
                    d_mid_mm=dm,
                    tw_mm=sec_m.tw_mm,
                    bf_top_mm=sec_m.bf_top_mm,
                    tf_top_mm=sec_m.tf_top_mm,
                    bf_bot_mm=sec_m.bf_bot_mm,
                    tf_bot_mm=sec_m.tf_bot_mm,
                    **props,
                )
            )
            prev_n = next_n

    # Frame Z positions along building length
    frame_zs = [0.0]
    acc = 0.0
    for b in g.bay_spacings_mm:
        acc += b
        frame_zs.append(acc)
    z_max = frame_zs[-1]

    # Visual secondary members (purlins, girts, eave struts) for 3D viewer context
    secondary: list[PurlinGirtInfo] = []
    # Eave struts
    secondary.append(PurlinGirtInfo(kind="eave_strut", start=[0.0, h_l, 0.0], end=[0.0, h_l, z_max]))
    secondary.append(PurlinGirtInfo(kind="eave_strut", start=[span, h_r, 0.0], end=[span, h_r, z_max]))
    if topology == "gable":
        secondary.append(PurlinGirtInfo(kind="eave_strut", start=[ridge_x, ridge_y, 0.0], end=[ridge_x, ridge_y, z_max]))

    # Roof purlins along left slope (or full single slope for mono_slope / lean_to, or 4 planes for multi_gable)
    if topology == "multi_gable":
        secondary.append(PurlinGirtInfo(kind="eave_strut", start=[span * 0.25, ridge_y, 0.0], end=[span * 0.25, ridge_y, z_max]))
        secondary.append(PurlinGirtInfo(kind="eave_strut", start=[span * 0.50, h_l, 0.0], end=[span * 0.50, h_l, z_max]))
        secondary.append(PurlinGirtInfo(kind="eave_strut", start=[span * 0.75, ridge_y, 0.0], end=[span * 0.75, ridge_y, z_max]))
        segs = [
            (0.0, h_l, span * 0.25, ridge_y),
            (span * 0.25, ridge_y, span * 0.50, h_l),
            (span * 0.50, h_l, span * 0.75, ridge_y),
            (span * 0.75, ridge_y, span, h_r),
        ]
        for x0, y0, x1, y1 in segs:
            slen = math.hypot(x1 - x0, y1 - y0)
            np_s = max(2, int(slen // g.purlin_spacing_mm))
            for i in range(1, np_s):
                t = i / np_s
                secondary.append(
                    PurlinGirtInfo(
                        kind="purlin",
                        start=[x0 + (x1 - x0) * t, y0 + (y1 - y0) * t + 120.0, 0.0],
                        end=[x0 + (x1 - x0) * t, y0 + (y1 - y0) * t + 120.0, z_max],
                    )
                )
    elif topology == "saw_tooth":
        b1 = span / 3.0
        b2 = 2.0 * span / 3.0
        for px, py in [(b1 * 0.82, ridge_y), (b1, h_l), (b1 + b1 * 0.82, ridge_y), (b2, h_l), (b2 + b1 * 0.82, ridge_y)]:
            secondary.append(PurlinGirtInfo(kind="eave_strut", start=[px, py, 0.0], end=[px, py, z_max]))
        for x0, x1 in [(0.0, b1 * 0.82), (b1, b1 + b1 * 0.82), (b2, b2 + b1 * 0.82)]:
            for t in (0.33, 0.67):
                px = x0 + (x1 - x0) * t
                py = h_l + (ridge_y - h_l) * t + 120.0
                secondary.append(PurlinGirtInfo(kind="purlin", start=[px, py, 0.0], end=[px, py, z_max]))
    elif topology == "curved_arch":
        n_ap = max(6, int(span // g.purlin_spacing_mm))
        for i in range(1, n_ap):
            px = span * (i / n_ap)
            py = roof_y_at(px) + 120.0
            secondary.append(PurlinGirtInfo(kind="purlin", start=[px, py, 0.0], end=[px, py, z_max]))
    elif topology in ("mono_slope", "lean_to"):
        full_len = math.hypot(span, h_r - h_l)
        n_p = max(2, int(full_len // g.purlin_spacing_mm))
        for i in range(1, n_p):
            t = i / n_p
            px = span * t
            py = h_l + (h_r - h_l) * t + 120.0
            secondary.append(PurlinGirtInfo(kind="purlin", start=[px, py, 0.0], end=[px, py, z_max]))
    else:
        left_len = math.hypot(ridge_x, ridge_y - h_l)
        n_pl = max(2, int(left_len // g.purlin_spacing_mm))
        for i in range(1, n_pl):
            t = i / n_pl
            px = ridge_x * t
            py = h_l + (ridge_y - h_l) * t + 120.0
            secondary.append(PurlinGirtInfo(kind="purlin", start=[px, py, 0.0], end=[px, py, z_max]))

        # Roof purlins along right slope
        right_len = math.hypot(span - ridge_x, ridge_y - h_r)
        n_pr = max(2, int(right_len // g.purlin_spacing_mm))
        for i in range(1, n_pr):
            t = i / n_pr
            px = span - (span - ridge_x) * t
            py = h_r + (ridge_y - h_r) * t + 120.0
            secondary.append(PurlinGirtInfo(kind="purlin", start=[px, py, 0.0], end=[px, py, z_max]))

    # Wall girts on both sides
    n_gl = max(2, int(h_l // g.girt_spacing_mm))
    for i in range(1, n_gl):
        gy = h_l * (i / n_gl)
        secondary.append(PurlinGirtInfo(kind="girt", start=[-120.0, gy, 0.0], end=[-120.0, gy, z_max]))
    n_gr = max(2, int(h_r // g.girt_spacing_mm))
    for i in range(1, n_gr):
        gy = h_r * (i / n_gr)
        secondary.append(PurlinGirtInfo(kind="girt", start=[span + 120.0, gy, 0.0], end=[span + 120.0, gy, z_max]))

    return BuiltFrame(
        nodes=nodes,
        node_map=node_map,
        members=members,
        sub_elements=sub_elements,
        frame_z_positions_mm=frame_zs,
        secondary_members_3d=secondary,
        ridge_x_mm=ridge_x,
        ridge_y_mm=ridge_y,
    )
