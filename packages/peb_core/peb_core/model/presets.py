"""Ready-to-use PEB warehouse presets for demos, tests, and quick starts."""

from __future__ import annotations

from .schema import (
    BaseCondition,
    EnclosureClass,
    FrameSectionConfig,
    GeometryInput,
    LoadsInput,
    ProjectMeta,
    ProjectModel,
    SeismicInput,
    SoilType,
    SteelGrade,
    TaperedISection,
    WindInput,
)


def get_presets() -> dict[str, ProjectModel]:
    return {
        "warehouse_18x36": ProjectModel(
            meta=ProjectMeta(
                name="Light Industrial Shed 18x36m",
                location="Pune, India",
                steel_grade=SteelGrade(name="E350", fy_mpa=350.0, fu_mpa=490.0),
            ),
            geometry=GeometryInput(
                span_mm=18_000.0,
                bay_spacings_mm=[6_000.0] * 6,
                eave_height_left_mm=7_000.0,
                eave_height_right_mm=7_000.0,
                roof_slope_deg=5.71,
                base_condition=BaseCondition.PINNED,
            ),
            sections=FrameSectionConfig(
                column=TaperedISection(
                    d_start_mm=300, d_end_mm=700, tw_mm=6,
                    bf_top_mm=175, tf_top_mm=8, bf_bot_mm=175, tf_bot_mm=8,
                ),
                rafter_haunch=TaperedISection(
                    d_start_mm=700, d_end_mm=400, tw_mm=6,
                    bf_top_mm=175, tf_top_mm=8, bf_bot_mm=175, tf_bot_mm=8,
                ),
                rafter_mid=TaperedISection(
                    d_start_mm=400, d_end_mm=450, tw_mm=5,
                    bf_top_mm=150, tf_top_mm=8, bf_bot_mm=150, tf_bot_mm=8,
                ),
                haunch_length_ratio=0.25,
            ),
            loads=LoadsInput(
                dead_roof_kn_m2=0.14,
                collateral_kn_m2=0.10,
                live_roof_kn_m2=0.75,
                wind=WindInput(basic_wind_speed_vb_mps=39.0, terrain_category=2, enclosure_class=EnclosureClass.MEDIUM),
                seismic=SeismicInput(zone="III", soil_type=SoilType.MEDIUM),
            ),
        ),
        "warehouse_24x45": ProjectModel(
            meta=ProjectMeta(
                name="Standard PEB Warehouse 24x45m",
                location="Noida, India",
                steel_grade=SteelGrade(name="E350", fy_mpa=350.0, fu_mpa=490.0),
            ),
            geometry=GeometryInput(
                span_mm=24_000.0,
                bay_spacings_mm=[7_500.0] * 6,
                eave_height_left_mm=8_500.0,
                eave_height_right_mm=8_500.0,
                roof_slope_deg=5.71,
                base_condition=BaseCondition.PINNED,
            ),
            sections=FrameSectionConfig(
                column=TaperedISection(
                    d_start_mm=350, d_end_mm=950, tw_mm=6,
                    bf_top_mm=225, tf_top_mm=10, bf_bot_mm=225, tf_bot_mm=10,
                ),
                rafter_haunch=TaperedISection(
                    d_start_mm=950, d_end_mm=500, tw_mm=6,
                    bf_top_mm=225, tf_top_mm=10, bf_bot_mm=225, tf_bot_mm=10,
                ),
                rafter_mid=TaperedISection(
                    d_start_mm=500, d_end_mm=550, tw_mm=5,
                    bf_top_mm=175, tf_top_mm=10, bf_bot_mm=175, tf_bot_mm=10,
                ),
                haunch_length_ratio=0.25,
            ),
            loads=LoadsInput(
                dead_roof_kn_m2=0.15,
                collateral_kn_m2=0.10,
                live_roof_kn_m2=0.75,
                wind=WindInput(basic_wind_speed_vb_mps=47.0, terrain_category=2, enclosure_class=EnclosureClass.MEDIUM),
                seismic=SeismicInput(zone="IV", soil_type=SoilType.MEDIUM),
            ),
        ),
        "logistics_36x60": ProjectModel(
            meta=ProjectMeta(
                name="Logistics Hub 36x60m (Clear Span)",
                location="Chennai, India",
                steel_grade=SteelGrade(name="E350", fy_mpa=350.0, fu_mpa=490.0),
            ),
            geometry=GeometryInput(
                span_mm=36_000.0,
                bay_spacings_mm=[7_500.0] * 8,
                eave_height_left_mm=10_000.0,
                eave_height_right_mm=10_000.0,
                roof_slope_deg=5.71,
                base_condition=BaseCondition.PINNED,
            ),
            sections=FrameSectionConfig(
                column=TaperedISection(
                    d_start_mm=450, d_end_mm=1250, tw_mm=8,
                    bf_top_mm=250, tf_top_mm=14, bf_bot_mm=250, tf_bot_mm=14,
                ),
                rafter_haunch=TaperedISection(
                    d_start_mm=1250, d_end_mm=650, tw_mm=8,
                    bf_top_mm=250, tf_top_mm=12, bf_bot_mm=250, tf_bot_mm=12,
                ),
                rafter_mid=TaperedISection(
                    d_start_mm=650, d_end_mm=700, tw_mm=6,
                    bf_top_mm=225, tf_top_mm=12, bf_bot_mm=225, tf_bot_mm=12,
                ),
                haunch_length_ratio=0.28,
            ),
            loads=LoadsInput(
                dead_roof_kn_m2=0.16,
                collateral_kn_m2=0.15,
                live_roof_kn_m2=0.75,
                wind=WindInput(basic_wind_speed_vb_mps=50.0, terrain_category=2, enclosure_class=EnclosureClass.MEDIUM),
                seismic=SeismicInput(zone="III", soil_type=SoilType.SOFT),
            ),
        ),
        "multispan_36x48": ProjectModel(
            meta=ProjectMeta(
                name="Multi-Span Factory 36x48m (1 Int. Col)",
                location="Ahmedabad, India",
                steel_grade=SteelGrade(name="E350", fy_mpa=350.0, fu_mpa=490.0),
            ),
            geometry=GeometryInput(
                span_mm=36_000.0,
                bay_spacings_mm=[8_000.0] * 6,
                eave_height_left_mm=9_000.0,
                eave_height_right_mm=9_000.0,
                roof_slope_deg=5.71,
                interior_column_positions_mm=[18_000.0],
                base_condition=BaseCondition.PINNED,
            ),
            sections=FrameSectionConfig(
                column=TaperedISection(
                    d_start_mm=300, d_end_mm=750, tw_mm=6,
                    bf_top_mm=200, tf_top_mm=10, bf_bot_mm=200, tf_bot_mm=10,
                ),
                rafter_haunch=TaperedISection(
                    d_start_mm=750, d_end_mm=450, tw_mm=6,
                    bf_top_mm=200, tf_top_mm=10, bf_bot_mm=200, tf_bot_mm=10,
                ),
                rafter_mid=TaperedISection(
                    d_start_mm=450, d_end_mm=500, tw_mm=5,
                    bf_top_mm=175, tf_top_mm=8, bf_bot_mm=175, tf_bot_mm=8,
                ),
                interior_column=TaperedISection(
                    d_start_mm=250, d_end_mm=250, tw_mm=6,
                    bf_top_mm=200, tf_top_mm=10, bf_bot_mm=200, tf_bot_mm=10,
                ),
                haunch_length_ratio=0.22,
            ),
            loads=LoadsInput(
                dead_roof_kn_m2=0.15,
                collateral_kn_m2=0.10,
                live_roof_kn_m2=0.75,
                wind=WindInput(basic_wind_speed_vb_mps=39.0, terrain_category=2, enclosure_class=EnclosureClass.MEDIUM),
                seismic=SeismicInput(zone="III", soil_type=SoilType.MEDIUM),
            ),
        ),
    }


def get_preset_by_id(preset_id: str) -> ProjectModel:
    presets = get_presets()
    if preset_id not in presets:
        raise KeyError(f"Unknown preset '{preset_id}'. Available: {list(presets.keys())}")
    return presets[preset_id]
