"""Canonical Pydantic data models for PEB 360.

All internal calculations inside ``peb_core`` use consistent SI base units:
- Length: ``mm``
- Force: ``N``
- Moment: ``N·mm``
- Stress / Pressure / Modulus: ``MPa (N/mm²)``
- Mass: ``kg``
- Angle: ``deg`` in API schema, converted to ``rad`` inside math routines
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

# Standard Indian structural plate catalog (IS 2062 / PEB fabrication stock)
DEFAULT_PLATE_THICKNESSES_MM: list[float] = [5.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0, 20.0, 25.0]
DEFAULT_FLANGE_WIDTHS_MM: list[float] = [150.0, 175.0, 200.0, 225.0, 250.0, 300.0, 350.0]


class BaseCondition(str, Enum):
    PINNED = "pinned"
    FIXED = "fixed"


class EnclosureClass(str, Enum):
    LOW = "low"           # Cpi = ±0.2 (openings < 5%)
    MEDIUM = "medium"     # Cpi = ±0.5 (openings 5% to 20%)
    HIGH = "high"         # Cpi = ±0.7 (openings > 20%)


class SoilType(str, Enum):
    ROCK_HARD = "I"
    MEDIUM = "II"
    SOFT = "III"


class SteelGrade(BaseModel):
    name: str = "E350"
    fy_mpa: float = Field(default=350.0, gt=0)
    fu_mpa: float = Field(default=490.0, gt=0)
    e_mpa: float = Field(default=200_000.0, gt=0)
    g_mpa: float = Field(default=76_923.0, gt=0)
    density_kg_m3: float = Field(default=7850.0, gt=0)
    gamma_m0: float = Field(default=1.10, gt=0)
    gamma_m1: float = Field(default=1.25, gt=0)


class ProjectMeta(BaseModel):
    name: str = "PEB Warehouse 24x48"
    client: str = ""
    location: str = "Noida, India"
    code_pack: str = "IS_800_2007_IS_875_2015_IS_1893_2016"
    primary_code: Literal["IS800", "AISC", "EC3", "3ECP", "NSCP", "BNBC"] = "IS800"
    load_code: Literal["IS800", "ASCE7", "IBC", "EC3", "3ECP", "NSCP", "BNBC"] = "IS800"
    cold_formed_code: Literal["IS801", "AISI"] = "IS801"
    joist_code: Literal["SJI"] = "SJI"
    ec3_national_annex: Literal["EU", "UK", "DE"] = "EU"
    regional_city: str | None = None
    engineer: str = ""
    steel_grade: SteelGrade = Field(default_factory=SteelGrade)


class TaperedISection(BaseModel):
    """Built-up doubly/singly symmetric I-section with linearly tapered web depth.

    ``d_start_mm`` and ``d_end_mm`` are *clear web depths* (distance between inner
    surfaces of top and bottom flanges).
    """

    d_start_mm: float = Field(gt=50)
    d_end_mm: float = Field(gt=50)
    tw_mm: float = Field(gt=2)
    bf_top_mm: float = Field(gt=40)
    tf_top_mm: float = Field(gt=2)
    bf_bot_mm: float = Field(gt=40)
    tf_bot_mm: float = Field(gt=2)


class FrameSectionConfig(BaseModel):
    """Parametric section definitions assigned to the primary portal frame members."""

    column: TaperedISection = Field(
        default_factory=lambda: TaperedISection(
            d_start_mm=350.0,
            d_end_mm=900.0,
            tw_mm=6.0,
            bf_top_mm=200.0,
            tf_top_mm=10.0,
            bf_bot_mm=200.0,
            tf_bot_mm=10.0,
        )
    )
    rafter_haunch: TaperedISection = Field(
        default_factory=lambda: TaperedISection(
            d_start_mm=900.0,
            d_end_mm=500.0,
            tw_mm=6.0,
            bf_top_mm=200.0,
            tf_top_mm=10.0,
            bf_bot_mm=200.0,
            tf_bot_mm=10.0,
        )
    )
    rafter_mid: TaperedISection = Field(
        default_factory=lambda: TaperedISection(
            d_start_mm=500.0,
            d_end_mm=550.0,
            tw_mm=5.0,
            bf_top_mm=175.0,
            tf_top_mm=8.0,
            bf_bot_mm=175.0,
            tf_bot_mm=8.0,
        )
    )
    interior_column: TaperedISection | None = None
    haunch_length_ratio: float = Field(
        default=0.25,
        ge=0.10,
        le=0.50,
        description="Fraction of half-span assigned to the tapered knee haunch segment",
    )


class GeometryInput(BaseModel):
    building_topology: Literal["gable", "mono_slope", "lean_to", "multi_gable", "saw_tooth", "curved_arch"] = Field(
        default="gable",
        description="Primary portal frame geometry: gable, mono_slope, lean_to, multi_gable, saw_tooth, or curved_arch",
    )
    release_ridge_hinge: bool = Field(
        default=False,
        description="Insert an internal moment release (hinge) at the ridge for 3-hinged portal behavior",
    )
    soil_spring_ky_kn_per_m: float | None = Field(
        default=None,
        ge=100.0,
        le=5_000_000.0,
        description="Optional vertical subgrade soil spring stiffness Ky per support (kN/m)",
    )
    span_mm: float = Field(default=24_000.0, ge=6_000.0, le=90_000.0)
    bay_spacings_mm: list[float] = Field(
        default_factory=lambda: [7500.0] * 6,
        min_length=1,
    )
    eave_height_left_mm: float = Field(default=8_000.0, ge=3_000.0, le=25_000.0)
    eave_height_right_mm: float = Field(default=8_000.0, ge=3_000.0, le=25_000.0)
    roof_slope_deg: float = Field(default=5.71, ge=1.0, le=30.0)
    ridge_offset_ratio: float = Field(
        default=0.5,
        ge=0.25,
        le=0.75,
        description="Horizontal ridge position as a fraction of total span (0.5 = symmetric gable)",
    )
    interior_column_positions_mm: list[float] = Field(
        default_factory=list,
        description="Optional X coordinates of pinned interior support columns along the span",
    )
    base_condition: BaseCondition = BaseCondition.PINNED
    purlin_spacing_mm: float = Field(default=1500.0, ge=600.0, le=3000.0)
    girt_spacing_mm: float = Field(default=1500.0, ge=600.0, le=3000.0)
    fly_brace_every_n_purlins: int = Field(default=2, ge=1, le=6)
    sub_elements_per_member: int = Field(default=8, ge=4, le=24)

    @property
    def total_length_mm(self) -> float:
        return sum(self.bay_spacings_mm)

    @property
    def typical_bay_width_mm(self) -> float:
        if len(self.bay_spacings_mm) == 1:
            return self.bay_spacings_mm[0]
        # Representative interior bay tributary width
        mid_idx = len(self.bay_spacings_mm) // 2
        if 0 < mid_idx < len(self.bay_spacings_mm):
            return 0.5 * (self.bay_spacings_mm[mid_idx - 1] + self.bay_spacings_mm[mid_idx])
        return self.bay_spacings_mm[0]

    @model_validator(mode="after")
    def validate_interior_columns(self) -> "GeometryInput":
        for x in self.interior_column_positions_mm:
            if not (1000.0 < x < self.span_mm - 1000.0):
                raise ValueError(
                    f"Interior column position {x} mm must lie inside (1000, {self.span_mm - 1000}) mm"
                )
        return self


class WindInput(BaseModel):
    basic_wind_speed_vb_mps: float = Field(default=44.0, ge=20.0, le=70.0)
    terrain_category: Literal[1, 2, 3, 4] = 2
    risk_factor_k1: float = Field(default=1.0, ge=0.5, le=1.5)
    topography_factor_k3: float = Field(default=1.0, ge=1.0, le=1.36)
    importance_factor_k4: float = Field(default=1.0, ge=1.0, le=1.3)
    kd_directionality: float = Field(default=0.9, ge=0.7, le=1.0)
    ka_area_averaging: float = Field(default=0.9, ge=0.8, le=1.0)
    kc_combination: float = Field(default=0.9, ge=0.8, le=1.0)
    enclosure_class: EnclosureClass = EnclosureClass.MEDIUM


class SeismicInput(BaseModel):
    enabled: bool = True
    zone: Literal["II", "III", "IV", "V"] = "III"
    importance_factor_i: float = Field(default=1.0, ge=1.0, le=1.5)
    response_reduction_r: float = Field(default=3.0, ge=1.5, le=5.0)
    soil_type: SoilType = SoilType.MEDIUM


class CustomNodalLoad(BaseModel):
    node_id: str = Field(default="N_EL", description="Target node ID (e.g. N_EL, N_ER, N_RIDGE)")
    fx_kn: float = 0.0
    fy_kn: float = 0.0
    mz_knm: float = 0.0


class LoadsInput(BaseModel):
    dead_roof_kn_m2: float = Field(default=0.15, ge=0.0, le=2.0)
    dead_wall_kn_m2: float = Field(default=0.12, ge=0.0, le=2.0)
    collateral_kn_m2: float = Field(default=0.10, ge=0.0, le=5.0)
    live_roof_kn_m2: float = Field(
        default=0.75,
        ge=0.0,
        le=5.0,
        description="Base IS 875 Part 2 roof live load before slope reduction",
    )
    wind: WindInput = Field(default_factory=WindInput)
    seismic: SeismicInput = Field(default_factory=SeismicInput)
    custom_nodal_loads: list[CustomNodalLoad] = Field(
        default_factory=list,
        description="Optional user-defined concentrated nodal loads (applied in LL/service cases)",
    )


class ServiceabilityLimits(BaseModel):
    sway_denominator: float = Field(default=150.0, ge=50.0, le=600.0)
    roof_deflection_denominator: float = Field(default=180.0, ge=100.0, le=600.0)
    target_strength_utilization: float = Field(default=0.95, ge=0.5, le=1.0)


class ConnectionDesignConfig(BaseModel):
    bolt_grade: Literal["8.8", "10.9", "A325", "A490"] = "8.8"
    anchor_grade: Literal["4.6", "5.6", "8.8"] = "5.6"
    concrete_fck_mpa: float = Field(default=25.0, ge=15.0, le=60.0)
    plate_fy_mpa: float = Field(default=250.0, ge=235.0, le=450.0)
    weld_fu_mpa: float = Field(default=410.0, ge=360.0, le=550.0)


class FoundationConfig(BaseModel):
    sbc_kpa: float = Field(default=150.0, ge=50.0, le=500.0)
    concrete_fck_mpa: float = Field(default=25.0, ge=15.0, le=50.0)
    rebar_fy_mpa: float = Field(default=500.0, ge=415.0, le=550.0)
    foundation_depth_mm: float = Field(default=1800.0, ge=900.0, le=4500.0)
    soil_unit_weight_kn_m3: float = Field(default=18.0, ge=14.0, le=22.0)


class BracingConfig(BaseModel):
    num_braced_bays: int = Field(default=2, ge=1, le=6)
    num_wind_columns: int = Field(default=3, ge=1, le=9)
    rod_fy_mpa: float = Field(default=250.0, ge=235.0, le=450.0)


class CostingConfig(BaseModel):
    primary_steel_rate_per_kg: float = Field(default=110.0, ge=0.0)
    secondary_steel_rate_per_kg: float = Field(default=115.0, ge=0.0)
    sheeting_rate_per_m2: float = Field(default=550.0, ge=0.0)
    concrete_rate_per_m3: float = Field(default=6500.0, ge=0.0)
    currency: str = "INR"


class AccessoriesConfigSchema(BaseModel):
    enable_openings: bool = True
    rolling_shutter_count: int = Field(default=2, ge=0, le=12)
    shutter_width_mm: float = Field(default=4500.0, ge=1500.0, le=9000.0)
    shutter_height_mm: float = Field(default=5000.0, ge=2100.0, le=8000.0)
    shutter_wall: Literal["left", "right"] = "left"
    shutter_bay_indices: list[int] = Field(default_factory=list, description="Optional 0-based bay indices for shutters")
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


class ProjectModel(BaseModel):
    schema_version: str = "1.0.0"
    meta: ProjectMeta = Field(default_factory=ProjectMeta)
    geometry: GeometryInput = Field(default_factory=GeometryInput)
    sections: FrameSectionConfig = Field(default_factory=FrameSectionConfig)
    loads: LoadsInput = Field(default_factory=LoadsInput)
    serviceability: ServiceabilityLimits = Field(default_factory=ServiceabilityLimits)
    connection_config: ConnectionDesignConfig = Field(default_factory=ConnectionDesignConfig)
    foundation_config: FoundationConfig = Field(default_factory=FoundationConfig)
    bracing_config: BracingConfig = Field(default_factory=BracingConfig)
    costing_config: CostingConfig = Field(default_factory=CostingConfig)
    accessories_config: AccessoriesConfigSchema = Field(default_factory=AccessoriesConfigSchema)
    enable_p_delta: bool = True


# ---------------------------------------------------------------------------
# Analysis & Output Schemas
# ---------------------------------------------------------------------------

class Node2D(BaseModel):
    id: str
    x_mm: float
    y_mm: float
    support: Literal["none", "pinned", "fixed"] = "none"
    role: str = "interior"


class MemberDefinition(BaseModel):
    id: str
    role: str
    start_node: str
    end_node: str
    section: TaperedISection
    length_mm: float
    angle_deg: float
    unbraced_outer_mm: float
    unbraced_inner_mm: float
    effective_length_factor_major: float = 1.0
    effective_length_factor_minor: float = 1.0
    is_pinned_both_ends: bool = False


class SubElement(BaseModel):
    id: str
    member_id: str
    role: str
    index: int
    start_node: str
    end_node: str
    length_mm: float
    angle_rad: float
    d_start_mm: float
    d_end_mm: float
    d_mid_mm: float
    tw_mm: float
    bf_top_mm: float
    tf_top_mm: float
    bf_bot_mm: float
    tf_bot_mm: float
    area_mm2: float
    iz_mm4: float
    iy_mm4: float
    av_mm2: float
    zez_top_mm3: float
    zez_bot_mm3: float
    zpz_mm3: float
    j_mm4: float
    iw_mm6: float
    ry_mm: float
    rz_mm: float
    y_na_mm: float
    total_depth_mid_mm: float
    self_weight_n_per_mm: float


class CodeCheckItem(BaseModel):
    check_name: str
    clause: str
    demand: float
    capacity: float
    unit: str
    ratio: float
    status: Literal["PASS", "FAIL", "WARN"]
    notes: str = ""


class StationResult(BaseModel):
    sub_element_id: str
    member_id: str
    role: str
    x_start_mm: float
    y_start_mm: float
    x_end_mm: float
    y_end_mm: float
    d_mid_mm: float
    total_depth_mid_mm: float
    section_class: Literal["plastic", "compact", "semi_compact", "slender"]
    governing_combo: str
    axial_n: float
    shear_n: float
    moment_nmm: float
    max_ratio: float
    status: Literal["PASS", "FAIL"]
    requires_web_stiffener: bool = False
    checks: list[CodeCheckItem] = Field(default_factory=list)


class MemberSummary(BaseModel):
    member_id: str
    role: str
    max_ratio: float
    governing_combo: str
    governing_check: str
    status: Literal["PASS", "FAIL"]
    mass_kg: float
    requires_web_stiffener: bool = False


class ServiceabilityResult(BaseModel):
    eave_sway_mm: float
    allowable_sway_mm: float
    sway_ratio: float
    sway_governing_combo: str
    sway_status: Literal["PASS", "FAIL"]
    apex_deflection_mm: float
    allowable_roof_deflection_mm: float
    roof_deflection_ratio: float
    roof_governing_combo: str
    roof_status: Literal["PASS", "FAIL"]


class PurlinGirtInfo(BaseModel):
    kind: Literal["purlin", "girt", "eave_strut"]
    start: list[float]  # [x, y, z] in mm
    end: list[float]    # [x, y, z] in mm


class LoadArrow3D(BaseModel):
    case_name: str
    start: list[float]  # [x, y, z] in mm
    direction: list[float]  # unit vector [dx, dy, dz]
    magnitude_kn_m: float


class LoadCaseResult(BaseModel):
    name: str
    category: Literal["primary", "uls_combo", "sls_combo"]
    description: str
    nodal_displacements: dict[str, list[float]]  # node_id -> [ux_mm, uy_mm, rz_rad]
    reactions: dict[str, list[float]]            # node_id -> [fx_n, fy_n, mz_nmm]
    element_forces: dict[str, dict[str, float]]  # sub_elem_id -> N/V/M start, mid, end
    p_delta_iterations: int = 1
    p_delta_converged: bool = True


class BOMItem(BaseModel):
    mark: str
    member_role: str
    plate_type: Literal["web", "outer_flange", "inner_flange", "stiffener_est"]
    grade: str
    thickness_mm: float
    width_start_mm: float
    width_end_mm: float
    length_mm: float
    qty_per_frame: int
    num_frames: int
    total_qty: int
    unit_weight_kg: float
    total_weight_kg: float
    surface_area_m2: float


class BOMSummary(BaseModel):
    num_frames: int
    frame_weight_kg: float
    total_primary_weight_kg: float
    total_surface_area_m2: float
    kg_per_m2_plan: float
    weight_by_thickness_kg: dict[str, float]
    items: list[BOMItem]


class WindSummary(BaseModel):
    vb_mps: float
    vz_mps: float
    k1: float
    k2: float
    k3: float
    k4: float
    pz_kpa: float
    pd_kpa: float
    cpi_values: list[float]
    cpe_by_zone: dict[str, dict[str, float]]


class SeismicSummary(BaseModel):
    enabled: bool
    zone: str
    zone_factor_z: float
    period_sec: float
    sa_by_g: float
    ah: float
    seismic_weight_kn: float
    base_shear_kn: float


class ConnectionJointResult(BaseModel):
    joint_id: str
    joint_type: Literal["knee_end_plate", "splice_end_plate", "ridge_end_plate", "base_plate", "gusset_bracing", "crane_bracket"]
    label: str
    node_id: str
    governing_combo: str
    status: Literal["PASS", "FAIL"]
    max_ratio: float
    moment_knm: float
    shear_kn: float
    axial_kn: float
    uplift_kn: float = 0.0
    plate_width_mm: float
    plate_height_mm: float
    plate_thickness_mm: float
    bolt_diameter_mm: int
    bolt_grade: str
    bolt_count: int
    bolt_rows: int = 0
    bolt_cols: int = 2
    gauge_mm: float = 100.0
    pitch_mm: float = 80.0
    flange_weld_mm: float = 0.0
    web_weld_mm: float = 0.0
    embedment_mm: float = 0.0
    requires_stiffener: bool = False
    requires_shear_key: bool = False
    est_steel_weight_kg: float = 0.0
    checks: list[CodeCheckItem] = Field(default_factory=list)


class ConnectionDesignResult(BaseModel):
    status: Literal["PASS", "FAIL"]
    code_basis: str
    bolt_grade: str
    anchor_grade: str
    concrete_fck_mpa: float
    total_connection_steel_per_frame_kg: float
    total_bolts_per_frame: int
    total_anchors_per_frame: int
    joints: list[ConnectionJointResult]


class BracingMember3D(BaseModel):
    kind: Literal["roof_x_brace", "wall_x_brace", "wind_column", "end_rafter", "eave_strut"]
    start: list[float]  # [x, y, z] in mm
    end: list[float]    # [x, y, z] in mm
    tension_only: bool = False
    state: Literal["active", "slack", "compression", "info"] = "info"
    state_neg_z: Literal["active", "slack", "compression", "info"] = "info"
    axial_kn: float = 0.0
    axial_neg_z_kn: float = 0.0
    dc_ratio: float = 0.0
    bay_index: int | None = None
    label: str = ""


class LateralSystemResult(BaseModel):
    status: Literal["PASS", "FAIL"]
    longitudinal_wind_force_kn: float
    braced_bay_indices: list[int]
    roof_brace_rod_dia_mm: int
    roof_brace_demand_kn: float
    roof_brace_capacity_kn: float
    roof_brace_ratio: float
    wall_brace_rod_dia_mm: int
    wall_brace_demand_kn: float
    wall_brace_capacity_kn: float
    wall_brace_ratio: float
    eave_strut_profile: str
    eave_strut_ratio: float
    wind_column_count_per_end: int
    wind_column_profile: str
    wind_column_ratio: float
    total_lateral_steel_kg: float
    tension_only_solver: bool = False
    iterations_pos_z: int = 0
    iterations_neg_z: int = 0
    converged: bool = True
    active_rod_count: int = 0
    slack_rod_count: int = 0
    max_bracing_drift_z_mm: float = 0.0
    base_shear_equilibrium_err_kn: float = 0.0
    solver_notes: list[str] = Field(default_factory=list)
    members_3d: list[BracingMember3D] = Field(default_factory=list)
    checks: list[CodeCheckItem] = Field(default_factory=list)


class FoundationDesignResult(BaseModel):
    status: Literal["PASS", "FAIL"]
    footing_length_mm: float
    footing_width_mm: float
    footing_thickness_mm: float
    pedestal_length_mm: float
    pedestal_width_mm: float
    pedestal_height_mm: float
    foundation_depth_mm: float
    governing_compression_kn: float
    governing_uplift_kn: float
    governing_shear_kn: float
    bearing_pressure_kpa: float
    allowable_sbc_kpa: float
    uplift_fos: float
    sliding_fos: float
    concrete_volume_per_footing_m3: float
    total_concrete_m3: float
    est_rebar_per_footing_kg: float
    total_rebar_kg: float
    main_rebar_spec: str
    num_main_footings: int
    checks: list[CodeCheckItem] = Field(default_factory=list)


class FullBOMLineItem(BaseModel):
    category: Literal["primary", "connections", "secondary", "lateral", "envelope", "civil"]
    item: str
    spec: str
    unit: str
    qty: float
    unit_rate: float
    est_cost: float


class FullBuildingBOM(BaseModel):
    currency: str
    total_primary_steel_kg: float
    total_connection_steel_kg: float
    total_secondary_steel_kg: float
    total_lateral_steel_kg: float
    total_steel_kg: float
    overall_steel_rate_kg_m2: float
    roof_sheeting_area_m2: float
    wall_sheeting_area_m2: float
    total_concrete_m3: float
    total_rebar_kg: float
    est_total_cost: float
    items: list[FullBOMLineItem]


class AnalysisResult(BaseModel):
    project_name: str
    code_pack: str
    status: Literal["PASS", "FAIL"]
    max_strength_ratio: float
    max_serviceability_ratio: float
    governing_combo: str
    elastic_critical_factor: float | None = None
    p_delta_amplification_est: float = 1.0
    solver_warnings: list[str] = Field(default_factory=list)
    wind_summary: WindSummary
    seismic_summary: SeismicSummary
    serviceability: ServiceabilityResult
    nodes: list[Node2D]
    members: list[MemberDefinition]
    sub_elements: list[SubElement]
    station_results: list[StationResult]
    member_summaries: list[MemberSummary]
    load_cases: list[LoadCaseResult]
    load_arrows: list[LoadArrow3D] = Field(default_factory=list)
    secondary_members_3d: list[PurlinGirtInfo] = Field(default_factory=list)
    bom: BOMSummary
    connections: ConnectionDesignResult | None = None
    lateral: LateralSystemResult | None = None
    foundation: FoundationDesignResult | None = None
    full_bom: FullBuildingBOM | None = None
    solver_3d: dict[str, Any] | None = None
    accessories: dict[str, Any] | None = None
    frame_z_positions_mm: list[float]


class OptimizationIteration(BaseModel):
    iteration: int
    frame_weight_kg: float
    max_strength_ratio: float
    max_serviceability_ratio: float
    status: Literal["PASS", "FAIL"]
    action: str


class OptimizationResult(BaseModel):
    initial_frame_weight_kg: float
    optimized_frame_weight_kg: float
    savings_kg: float
    savings_percent: float
    iterations_run: int
    converged: bool
    optimized_model: ProjectModel
    analysis: AnalysisResult
    history: list[OptimizationIteration]
