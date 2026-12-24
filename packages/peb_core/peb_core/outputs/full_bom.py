"""Full-building warehouse BOM & preliminary costing aggregator."""

from __future__ import annotations

import math

from ..geometry.frame_builder import BuiltFrame
from ..model.schema import (
    BOMSummary,
    ConnectionDesignResult,
    FoundationDesignResult,
    FullBOMLineItem,
    FullBuildingBOM,
    LateralSystemResult,
    ProjectModel,
)
from ..modules.cold_formed import ColdFormedInput, design_cold_formed_member


def compute_full_building_bom(
    model: ProjectModel,
    frame: BuiltFrame,
    primary_bom: BOMSummary,
    connections: ConnectionDesignResult | None,
    lateral: LateralSystemResult | None,
    foundation: FoundationDesignResult | None,
    accessories: dict | None = None,
) -> FullBuildingBOM:
    """Aggregate primary steel, connections, secondary purlins/girts, bracing, sheeting & civil."""
    g = model.geometry
    cost_cfg = model.costing_config
    num_frames = primary_bom.num_frames
    span_m = g.span_mm / 1000.0
    len_m = g.total_length_mm / 1000.0
    plan_area_m2 = max(span_m * len_m, 1.0)
    slope_rad = math.radians(g.roof_slope_deg)
    avg_eave_m = 0.5 * (g.eave_height_left_mm + g.eave_height_right_mm) / 1000.0
    ridge_m = frame.ridge_y_mm / 1000.0

    # Secondary cold-formed purlins & girts using active code (IS801 or AISI)
    purlin_res = design_cold_formed_member(
        ColdFormedInput(
            code=model.meta.cold_formed_code,
            profile="Z",
            span_mm=g.bay_spacings_mm[0],
            spacing_mm=g.purlin_spacing_mm,
            continuous_spans=2,
            depth_mm=200.0,
            flange_width_mm=75.0,
            lip_depth_mm=20.0,
            thickness_mm=2.0,
            dead_load_kpa=model.loads.dead_roof_kn_m2,
            live_load_kpa=model.loads.live_roof_kn_m2,
        )
    )
    girt_res = design_cold_formed_member(
        ColdFormedInput(
            code=model.meta.cold_formed_code,
            profile="C",
            span_mm=g.bay_spacings_mm[0],
            spacing_mm=g.girt_spacing_mm,
            continuous_spans=2,
            depth_mm=175.0,
            flange_width_mm=65.0,
            lip_depth_mm=20.0,
            thickness_mm=1.8,
            dead_load_kpa=model.loads.dead_wall_kn_m2,
            live_load_kpa=0.6,
        )
    )

    n_purlin_lines = max(4, int(math.ceil((span_m / max(math.cos(slope_rad), 0.5)) / (g.purlin_spacing_mm / 1000.0))))
    n_girt_lines = max(4, int(math.ceil((2.0 * avg_eave_m) / (g.girt_spacing_mm / 1000.0))))
    # Include 8% overlap allowance for continuous Z-purlin sleeves
    purlin_len_m = n_purlin_lines * len_m * 1.08
    girt_len_m = n_girt_lines * len_m * 1.03
    purlin_kg = purlin_len_m * purlin_res.weight_kg_per_m
    girt_kg = girt_len_m * girt_res.weight_kg_per_m
    sag_rod_kg = (purlin_kg + girt_kg) * 0.04
    total_secondary_kg = purlin_kg + girt_kg + sag_rod_kg

    # Connections
    conn_kg = (connections.total_connection_steel_per_frame_kg * num_frames) if connections else 0.0
    total_bolts = (connections.total_bolts_per_frame * num_frames) if connections else 0
    total_anchors = (connections.total_anchors_per_frame * num_frames) if connections else 0

    # Lateral (bracing + eave struts + end-wall wind columns)
    lat_kg = lateral.total_lateral_steel_kg if lateral else 0.0

    # Envelope (sheeting, ridge cap, gutters) — deduct rolling shutter framed openings
    roof_area_m2 = (span_m / max(math.cos(slope_rad), 0.5)) * len_m * 1.03  # 3% eave overhang
    side_wall_area_m2 = 2.0 * avg_eave_m * len_m
    gable_end_area_m2 = 2.0 * (span_m * avg_eave_m + 0.5 * span_m * max(0.0, ridge_m - avg_eave_m))
    cladding_deduct = float((accessories or {}).get("cladding_deduction_m2", 0.0))
    wall_area_m2 = max(0.0, side_wall_area_m2 + gable_end_area_m2 - cladding_deduct)
    acc_steel_kg = float((accessories or {}).get("total_accessory_steel_kg", 0.0))

    # Civil
    conc_m3 = foundation.total_concrete_m3 if foundation else 0.0
    rebar_kg = foundation.total_rebar_kg if foundation else 0.0

    def _line(category: str, item: str, spec: str, unit: str, qty: float, unit_rate: float, decimals: int = 1) -> FullBOMLineItem:
        q = round(qty, decimals)
        return FullBOMLineItem(
            category=category,  # type: ignore[arg-type]
            item=item,
            spec=spec,
            unit=unit,
            qty=q,
            unit_rate=unit_rate,
            est_cost=round(q * unit_rate, 0),
        )

    items: list[FullBOMLineItem] = [
        _line(
            "primary",
            "Tapered Portal Frame Plates",
            f"{model.meta.steel_grade.name} ({num_frames} frames)",
            "kg",
            primary_bom.total_primary_weight_kg,
            cost_cfg.primary_steel_rate_per_kg,
        ),
        _line(
            "connections",
            "End-Plates, Base Plates & Stiffeners",
            f"Fy=250 MPa ({total_bolts} bolts, {total_anchors} anchors)",
            "kg",
            conn_kg,
            cost_cfg.primary_steel_rate_per_kg,
        ),
        _line(
            "secondary",
            "Cold-Formed Z-Purlins (incl. 8% lap)",
            f"{purlin_res.designation} ({model.meta.cold_formed_code})",
            "kg",
            purlin_kg,
            cost_cfg.secondary_steel_rate_per_kg,
        ),
        _line(
            "secondary",
            "Cold-Formed C-Girts & Sag Rods",
            f"{girt_res.designation} + Ø12 sag rods",
            "kg",
            girt_kg + sag_rod_kg,
            cost_cfg.secondary_steel_rate_per_kg,
        ),
        _line(
            "lateral",
            "X-Bracing Rods, Eave Struts & Wind Cols",
            (
                f"Roof Ø{lateral.roof_brace_rod_dia_mm}, Wall Ø{lateral.wall_brace_rod_dia_mm}, "
                f"{lateral.eave_strut_profile}, {lateral.wind_column_profile}"
                if lateral
                else "N/A"
            ),
            "kg",
            lat_kg,
            cost_cfg.primary_steel_rate_per_kg,
        ),
        _line(
            "envelope",
            "Roof Profile Sheeting (0.50 mm PPGI)",
            "Incl. ridge cap, screws & 3% overhang",
            "m²",
            roof_area_m2,
            cost_cfg.sheeting_rate_per_m2,
        ),
        _line(
            "envelope",
            "Wall Cladding Sheeting (0.50 mm PPGI)",
            f"Net after {cladding_deduct:.1f} m² openings deducted",
            "m²",
            wall_area_m2,
            cost_cfg.sheeting_rate_per_m2,
        ),
        _line(
            "secondary",
            "Warehouse Accessories (Shutters, Vent, Canopy, Mezz, Crane)",
            f"{len((accessories or {}).get('items', []))} active accessory package(s)",
            "kg",
            acc_steel_kg,
            cost_cfg.primary_steel_rate_per_kg,
        ),
        _line(
            "civil",
            "Isolated Footing & Pedestal Concrete",
            f"M{model.foundation_config.concrete_fck_mpa:.0f} ({foundation.num_main_footings if foundation else 0} main footings)",
            "m³",
            conc_m3,
            cost_cfg.concrete_rate_per_m3,
            decimals=2,
        ),
        _line(
            "civil",
            "Foundation Rebar Estimate",
            f"Fe{model.foundation_config.rebar_fy_mpa:.0f} ({foundation.main_rebar_spec if foundation else '—'})",
            "kg",
            rebar_kg,
            72.0,
        ),
    ]

    total_steel_kg = primary_bom.total_primary_weight_kg + conn_kg + total_secondary_kg + lat_kg + acc_steel_kg
    est_total_cost = sum(it.est_cost for it in items)

    return FullBuildingBOM(
        currency=cost_cfg.currency,
        total_primary_steel_kg=round(primary_bom.total_primary_weight_kg, 1),
        total_connection_steel_kg=round(conn_kg, 1),
        total_secondary_steel_kg=round(total_secondary_kg, 1),
        total_lateral_steel_kg=round(lat_kg, 1),
        total_steel_kg=round(total_steel_kg, 1),
        overall_steel_rate_kg_m2=round(total_steel_kg / plan_area_m2, 2),
        roof_sheeting_area_m2=round(roof_area_m2, 1),
        wall_sheeting_area_m2=round(wall_area_m2, 1),
        total_concrete_m3=round(conc_m3, 2),
        total_rebar_kg=round(rebar_kg, 1),
        est_total_cost=round(est_total_cost, 0),
        items=items,
    )
