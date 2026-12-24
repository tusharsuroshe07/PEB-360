"""Warehouse BIM Accessories: framed openings, canopies, mezzanine, EOT crane & monitor vent."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field

from ..geometry.frame_builder import BuiltFrame
from ..model.schema import ProjectModel


class AccessoriesConfig(BaseModel):
    enable_openings: bool = True
    rolling_shutter_count: int = Field(default=2, ge=0, le=12)
    shutter_width_mm: float = Field(default=4500.0, ge=1500.0, le=9000.0)
    shutter_height_mm: float = Field(default=5000.0, ge=2100.0, le=8000.0)
    shutter_wall: Literal["left", "right"] = "left"
    shutter_bay_indices: list[int] = Field(default_factory=list)

    enable_canopy: bool = False
    canopy_side: Literal["left", "right", "both"] = "left"
    canopy_start_bay: int = Field(default=0, ge=0, le=20)
    canopy_projection_mm: float = Field(default=3000.0, ge=1000.0, le=6000.0)
    canopy_bays: int = Field(default=2, ge=1, le=12)

    enable_mezzanine: bool = False
    mezzanine_start_bay: int | None = Field(default=None, ge=0, le=20)
    mezzanine_bays: int = Field(default=2, ge=1, le=8)
    mezzanine_height_mm: float = Field(default=4000.0, ge=2800.0, le=8000.0)
    mezzanine_live_load_kpa: float = Field(default=4.0, ge=2.0, le=12.0)

    enable_crane: bool = False
    crane_capacity_mt: float = Field(default=10.0, ge=2.0, le=50.0)
    crane_rail_height_mm: float = Field(default=6500.0, ge=3500.0, le=18000.0)

    enable_monitor_vent: bool = True
    monitor_width_mm: float = Field(default=2400.0, ge=1200.0, le=5000.0)
    monitor_height_mm: float = Field(default=1200.0, ge=600.0, le=2400.0)


class AccessoryBox3D(BaseModel):
    kind: Literal["opening", "canopy", "mezzanine", "crane_girder", "monitor_vent"]
    center: list[float]  # [x, y, z] in mm
    size: list[float]    # [sx, sy, sz] in mm
    label: str = ""


class AccessoryLineItem(BaseModel):
    name: str
    spec: str
    steel_kg: float
    area_m2: float = 0.0
    notes: str = ""


class AccessoriesResult(BaseModel):
    total_accessory_steel_kg: float
    cladding_deduction_m2: float
    mezzanine_deck_area_m2: float
    crane_girder_profile: str = "—"
    mezzanine_beam_profile: str = "—"
    items: list[AccessoryLineItem]
    boxes_3d: list[AccessoryBox3D]


def design_warehouse_accessories(
    model: ProjectModel,
    frame: BuiltFrame,
    cfg: AccessoriesConfig | None = None,
) -> AccessoriesResult:
    cfg = cfg or AccessoriesConfig()
    g = model.geometry
    span = g.span_mm
    total_len = g.total_length_mm
    h_l = g.eave_height_left_mm
    h_r = g.eave_height_right_mm
    z_list = frame.frame_z_positions_mm
    ridge_x = frame.ridge_x_mm
    ridge_y = frame.ridge_y_mm
    bay_len = g.bay_spacings_mm[0]

    items: list[AccessoryLineItem] = []
    boxes: list[AccessoryBox3D] = []
    cladding_deduct_m2 = 0.0
    mezz_area_m2 = 0.0
    crane_profile = "—"
    mezz_profile = "—"

    # 1. Framed Openings (Rolling Shutters) — custom wall & bay placement
    n_bays_total = len(g.bay_spacings_mm)
    if cfg.enable_openings and cfg.rolling_shutter_count > 0:
        w = min(cfg.shutter_width_mm, min(g.bay_spacings_mm) - 800.0)
        h = min(cfg.shutter_height_mm, min(h_l, h_r) - 800.0)
        target_bays = [i for i in cfg.shutter_bay_indices if 0 <= i < n_bays_total]
        if not target_bays:
            target_bays = list(range(min(cfg.rolling_shutter_count, n_bays_total)))
        count_eff = len(target_bays)
        per_opening_area = (w * h) * 1e-6
        cladding_deduct_m2 = per_opening_area * count_eff
        steel_kg = count_eff * ((2 * h + w) / 1000.0) * 18.0
        wall_x = 0.0 if cfg.shutter_wall == "left" else span
        items.append(
            AccessoryLineItem(
                name=f"Framed Openings ({count_eff}× Shutters, {cfg.shutter_wall})",
                spec=f"{w/1000:.1f}×{h/1000:.1f} m in bays {', '.join(str(i+1) for i in target_bays)}",
                steel_kg=round(steel_kg, 1),
                area_m2=round(cladding_deduct_m2, 1),
                notes="Cladding area deducted from gross wall area",
            )
        )
        for idx_k, bi in enumerate(target_bays):
            zc = 0.5 * (z_list[bi] + z_list[bi + 1])
            boxes.append(
                AccessoryBox3D(
                    kind="opening",
                    center=[wall_x, h * 0.5, zc],
                    size=[280.0, h, w],
                    label=f"RS-{idx_k+1}",
                )
            )

    # 2. Side Canopies (left, right, or both walls at chosen start bay)
    if cfg.enable_canopy:
        b_start = min(cfg.canopy_start_bay, n_bays_total - 1)
        b_end = min(n_bays_total, b_start + cfg.canopy_bays)
        z0 = z_list[b_start]
        z1 = z_list[b_end]
        c_len = z1 - z0
        zc = 0.5 * (z0 + z1)
        proj = cfg.canopy_projection_mm
        sides = ["left", "right"] if cfg.canopy_side == "both" else [cfg.canopy_side]
        c_area = len(sides) * (proj * c_len) * 1e-6
        steel_kg = c_area * 14.5
        items.append(
            AccessoryLineItem(
                name=f"Side Canopy ({cfg.canopy_side}, bays {b_start+1}–{b_end})",
                spec=f"{proj/1000:.1f} m projection × {c_len/1000:.1f} m long",
                steel_kg=round(steel_kg, 1),
                area_m2=round(c_area, 1),
                notes="Cantilever load fed into main column eave node",
            )
        )
        for sd in sides:
            cx = -proj * 0.5 if sd == "left" else span + proj * 0.5
            eh = h_l if sd == "left" else h_r
            boxes.append(
                AccessoryBox3D(
                    kind="canopy",
                    center=[cx, min(eh, cfg.shutter_height_mm + 400.0), zc],
                    size=[proj, 180.0, c_len],
                    label="CANOPY",
                )
            )

    # 3. Structural Mezzanine Floor (custom start bay & length)
    if cfg.enable_mezzanine:
        n_mb = min(cfg.mezzanine_bays, n_bays_total)
        m_start = cfg.mezzanine_start_bay if cfg.mezzanine_start_bay is not None else max(0, n_bays_total - n_mb)
        m_start = min(m_start, n_bays_total - 1)
        m_end = min(n_bays_total, m_start + n_mb)
        mz0 = z_list[m_start]
        mz1 = z_list[m_end]
        m_len = mz1 - mz0
        m_area = (span * m_len) * 1e-6
        mezz_area_m2 = m_area
        w_u = 1.5 * (3.0 + cfg.mezzanine_live_load_kpa) * 1e-3 * 2.5
        req_z = (w_u * (bay_len ** 2) / 8.0) / (250.0 / 1.1)
        mezz_profile = "ISMB 300" if req_z < 570_000 else ("ISMB 400" if req_z < 1_020_000 else "ISMB 500")
        steel_kg = m_area * (28.0 + 3.2 * cfg.mezzanine_live_load_kpa)
        items.append(
            AccessoryLineItem(
                name=f"Mezzanine Deck (bays {m_start+1}–{m_end})",
                spec=f"{mezz_profile} joists @ LL={cfg.mezzanine_live_load_kpa:.1f} kPa",
                steel_kg=round(steel_kg, 1),
                area_m2=round(m_area, 1),
                notes=f"Elevation +{cfg.mezzanine_height_mm/1000:.2f} m (excl. RCC slab)",
            )
        )
        boxes.append(
            AccessoryBox3D(
                kind="mezzanine",
                center=[span * 0.5, cfg.mezzanine_height_mm, 0.5 * (mz0 + mz1)],
                size=[span - 400.0, 260.0, m_len],
                label="MEZZ",
            )
        )

    # 4. EOT Crane Gantry Girder (both side walls)
    if cfg.enable_crane:
        cap_kn = cfg.crane_capacity_mt * 9.81
        max_wheel_kn = 0.42 * cap_kn * 1.25  # +25% vertical impact per IS 875 Pt 2
        m_gantry_nmm = 1.5 * max_wheel_kn * 1000.0 * (bay_len * 0.25)
        req_z_g = m_gantry_nmm / (250.0 / 1.1)
        if req_z_g < 1_020_000:
            crane_profile = "ISMB 400 + Channel Cap"
            wt_m = 82.0
        elif req_z_g < 1_800_000:
            crane_profile = "ISMB 500 + Channel Cap"
            wt_m = 112.0
        else:
            crane_profile = "Built-up Box/Plate Girder 650"
            wt_m = 155.0
        steel_kg = 2.0 * (total_len / 1000.0) * wt_m + (len(z_list) * 2.0 * 95.0)  # + bracket/corbels
        items.append(
            AccessoryLineItem(
                name=f"EOT Crane Gantry ({cfg.crane_capacity_mt:.0f} MT)",
                spec=crane_profile,
                steel_kg=round(steel_kg, 1),
                notes=f"Rail +{cfg.crane_rail_height_mm/1000:.2f} m; add lateral surge check",
            )
        )
        rail_y = min(cfg.crane_rail_height_mm, min(h_l, h_r) - 1200.0)
        for rx_pos in (550.0, span - 550.0):
            boxes.append(
                AccessoryBox3D(
                    kind="crane_girder",
                    center=[rx_pos, rail_y, total_len * 0.5],
                    size=[380.0, 520.0, total_len],
                    label="CRANE",
                )
            )

    # 5. Monitor Roof / Ridge Ventilator
    if cfg.enable_monitor_vent:
        m_len = total_len * 0.80
        steel_kg = (m_len / 1000.0) * 32.0
        items.append(
            AccessoryLineItem(
                name="Ridge Monitor Ventilator",
                spec=f"{cfg.monitor_width_mm/1000:.1f}×{cfg.monitor_height_mm/1000:.1f} m × {m_len/1000:.1f} m",
                steel_kg=round(steel_kg, 1),
                notes="Continuous gravity ventilation louver framing",
            )
        )
        boxes.append(
            AccessoryBox3D(
                kind="monitor_vent",
                center=[ridge_x, ridge_y + cfg.monitor_height_mm * 0.5, total_len * 0.5],
                size=[cfg.monitor_width_mm, cfg.monitor_height_mm, m_len],
                label="VENT",
            )
        )

    total_kg = sum(it.steel_kg for it in items)

    return AccessoriesResult(
        total_accessory_steel_kg=round(total_kg, 1),
        cladding_deduction_m2=round(cladding_deduct_m2, 1),
        mezzanine_deck_area_m2=round(mezz_area_m2, 1),
        crane_girder_profile=crane_profile,
        mezzanine_beam_profile=mezz_profile,
        items=items,
        boxes_3d=boxes,
    )
