export type BaseCondition = 'pinned' | 'fixed';
export type EnclosureClass = 'low' | 'medium' | 'high';
export type SoilType = 'I' | 'II' | 'III';

export interface SteelGrade {
  name: string;
  fy_mpa: number;
  fu_mpa: number;
  e_mpa: number;
  g_mpa: number;
  density_kg_m3: number;
  gamma_m0: number;
  gamma_m1: number;
}

export type PrimaryCodeId = 'IS800' | 'AISC' | 'EC3' | '3ECP' | 'NSCP' | 'BNBC';
export type LoadCodeId = 'IS800' | 'ASCE7' | 'IBC' | 'EC3' | '3ECP' | 'NSCP' | 'BNBC';
export type ColdFormedCodeId = 'IS801' | 'AISI';

export interface CodeMetadata {
  id: string;
  short_name: string;
  full_name: string;
  edition: string;
  region: string;
  roles: Array<'primary_steel' | 'loading' | 'cold_formed' | 'open_web_joist'>;
  philosophy: string;
  material_factor_note: string;
  default_sway_denom: number;
  default_roof_defl_denom: number;
  implementation_tier: 'full_mvp' | 'engineering_baseline';
  notes: string;
}

export interface ColdFormedInput {
  code: ColdFormedCodeId;
  profile: 'Z' | 'C';
  span_mm: number;
  spacing_mm: number;
  continuous_spans: 1 | 2;
  depth_mm: number;
  flange_width_mm: number;
  lip_depth_mm: number;
  thickness_mm: number;
  fy_mpa: number;
  dead_load_kpa: number;
  live_load_kpa: number;
  wind_uplift_kpa: number;
}

export interface ColdFormedResult {
  code: string;
  designation: string;
  status: 'PASS' | 'FAIL';
  gross_area_mm2: number;
  weight_kg_per_m: number;
  max_ratio: number;
  moment_demand_knm: number;
  moment_capacity_knm: number;
  shear_demand_kn: number;
  shear_capacity_kn: number;
  deflection_mm: number;
  allowable_deflection_mm: number;
  checks: CodeCheckItem[];
}

export interface JoistInput {
  span_mm: number;
  spacing_mm: number;
  depth_mm: number | null;
  dead_load_kpa: number;
  live_load_kpa: number;
  fy_mpa: number;
}

export interface JoistResult {
  code: string;
  series: 'K-Series' | 'LH-Series';
  suggested_designation: string;
  status: 'PASS' | 'FAIL';
  depth_mm: number;
  depth_to_span_ratio: number;
  factored_load_kn_per_m: number;
  moment_demand_knm: number;
  chord_force_kn: number;
  end_shear_kn: number;
  est_self_weight_kg_per_m: number;
  ll_deflection_mm: number;
  allow_ll_deflection_mm: number;
  max_ratio: number;
  checks: CodeCheckItem[];
}

export interface ProjectMeta {
  name: string;
  client: string;
  location: string;
  code_pack: string;
  primary_code: PrimaryCodeId;
  load_code: LoadCodeId;
  cold_formed_code: ColdFormedCodeId;
  joist_code: 'SJI';
  ec3_national_annex?: 'EU' | 'UK' | 'DE';
  regional_city?: string | null;
  engineer: string;
  steel_grade: SteelGrade;
}

export interface TaperedISection {
  d_start_mm: number;
  d_end_mm: number;
  tw_mm: number;
  bf_top_mm: number;
  tf_top_mm: number;
  bf_bot_mm: number;
  tf_bot_mm: number;
}

export interface FrameSectionConfig {
  column: TaperedISection;
  rafter_haunch: TaperedISection;
  rafter_mid: TaperedISection;
  interior_column: TaperedISection | null;
  haunch_length_ratio: number;
}

export interface GeometryInput {
  building_topology?: 'gable' | 'mono_slope' | 'lean_to' | 'multi_gable' | 'saw_tooth' | 'curved_arch';
  release_ridge_hinge?: boolean;
  soil_spring_ky_kn_per_m?: number | null;
  span_mm: number;
  bay_spacings_mm: number[];
  eave_height_left_mm: number;
  eave_height_right_mm: number;
  roof_slope_deg: number;
  ridge_offset_ratio: number;
  interior_column_positions_mm: number[];
  base_condition: BaseCondition;
  purlin_spacing_mm: number;
  girt_spacing_mm: number;
  fly_brace_every_n_purlins: number;
  sub_elements_per_member: number;
}

export interface WindInput {
  basic_wind_speed_vb_mps: number;
  terrain_category: 1 | 2 | 3 | 4;
  risk_factor_k1: number;
  topography_factor_k3: number;
  importance_factor_k4: number;
  kd_directionality: number;
  ka_area_averaging: number;
  kc_combination: number;
  enclosure_class: EnclosureClass;
}

export interface SeismicInput {
  enabled: boolean;
  zone: 'II' | 'III' | 'IV' | 'V';
  importance_factor_i: number;
  response_reduction_r: number;
  soil_type: SoilType;
}

export interface CustomNodalLoad {
  node_id: string;
  fx_kn: number;
  fy_kn: number;
  mz_knm: number;
}

export interface LoadsInput {
  dead_roof_kn_m2: number;
  dead_wall_kn_m2: number;
  collateral_kn_m2: number;
  live_roof_kn_m2: number;
  wind: WindInput;
  seismic: SeismicInput;
  custom_nodal_loads?: CustomNodalLoad[];
}

export interface ServiceabilityLimits {
  sway_denominator: number;
  roof_deflection_denominator: number;
  target_strength_utilization: number;
}

export interface ConnectionDesignConfig {
  bolt_grade: '8.8' | '10.9' | 'A325' | 'A490';
  anchor_grade: '4.6' | '5.6' | '8.8';
  concrete_fck_mpa: number;
  plate_fy_mpa: number;
  weld_fu_mpa: number;
}

export interface ConnectionJointResult {
  joint_id: string;
  joint_type: 'knee_end_plate' | 'splice_end_plate' | 'ridge_end_plate' | 'base_plate' | 'gusset_bracing' | 'crane_bracket';
  label: string;
  node_id: string;
  governing_combo: string;
  status: 'PASS' | 'FAIL';
  max_ratio: number;
  moment_knm: number;
  shear_kn: number;
  axial_kn: number;
  uplift_kn: number;
  plate_width_mm: number;
  plate_height_mm: number;
  plate_thickness_mm: number;
  bolt_diameter_mm: number;
  bolt_grade: string;
  bolt_count: number;
  bolt_rows: number;
  bolt_cols: number;
  gauge_mm: number;
  pitch_mm: number;
  flange_weld_mm: number;
  web_weld_mm: number;
  embedment_mm: number;
  requires_stiffener: boolean;
  requires_shear_key: boolean;
  est_steel_weight_kg: number;
  checks: CodeCheckItem[];
}

export interface ConnectionDesignResult {
  status: 'PASS' | 'FAIL';
  code_basis: string;
  bolt_grade: string;
  anchor_grade: string;
  concrete_fck_mpa: number;
  total_connection_steel_per_frame_kg: number;
  total_bolts_per_frame: number;
  total_anchors_per_frame: number;
  joints: ConnectionJointResult[];
}

export interface FoundationConfig {
  sbc_kpa: number;
  concrete_fck_mpa: number;
  rebar_fy_mpa: number;
  foundation_depth_mm: number;
  soil_unit_weight_kn_m3: number;
}

export interface BracingConfig {
  num_braced_bays: number;
  num_wind_columns: number;
  rod_fy_mpa: number;
}

export interface CostingConfig {
  primary_steel_rate_per_kg: number;
  secondary_steel_rate_per_kg: number;
  sheeting_rate_per_m2: number;
  concrete_rate_per_m3: number;
  currency: string;
}

export interface BracingMember3D {
  kind: 'roof_x_brace' | 'wall_x_brace' | 'wind_column' | 'end_rafter' | 'eave_strut';
  start: [number, number, number];
  end: [number, number, number];
  tension_only?: boolean;
  state?: 'active' | 'slack' | 'compression' | 'info';
  state_neg_z?: 'active' | 'slack' | 'compression' | 'info';
  axial_kn?: number;
  axial_neg_z_kn?: number;
  dc_ratio?: number;
  bay_index?: number | null;
  label?: string;
}

export interface LateralSystemResult {
  status: 'PASS' | 'FAIL';
  longitudinal_wind_force_kn: number;
  braced_bay_indices: number[];
  roof_brace_rod_dia_mm: number;
  roof_brace_demand_kn: number;
  roof_brace_capacity_kn: number;
  roof_brace_ratio: number;
  wall_brace_rod_dia_mm: number;
  wall_brace_demand_kn: number;
  wall_brace_capacity_kn: number;
  wall_brace_ratio: number;
  eave_strut_profile: string;
  eave_strut_ratio: number;
  wind_column_count_per_end: number;
  wind_column_profile: string;
  wind_column_ratio: number;
  total_lateral_steel_kg: number;
  tension_only_solver?: boolean;
  iterations_pos_z?: number;
  iterations_neg_z?: number;
  converged?: boolean;
  active_rod_count?: number;
  slack_rod_count?: number;
  max_bracing_drift_z_mm?: number;
  base_shear_equilibrium_err_kn?: number;
  solver_notes?: string[];
  members_3d: BracingMember3D[];
  checks: CodeCheckItem[];
}

export interface FoundationDesignResult {
  status: 'PASS' | 'FAIL';
  footing_length_mm: number;
  footing_width_mm: number;
  footing_thickness_mm: number;
  pedestal_length_mm: number;
  pedestal_width_mm: number;
  pedestal_height_mm: number;
  foundation_depth_mm: number;
  governing_compression_kn: number;
  governing_uplift_kn: number;
  governing_shear_kn: number;
  bearing_pressure_kpa: number;
  allowable_sbc_kpa: number;
  uplift_fos: number;
  sliding_fos: number;
  concrete_volume_per_footing_m3: number;
  total_concrete_m3: number;
  est_rebar_per_footing_kg: number;
  total_rebar_kg: number;
  main_rebar_spec: string;
  num_main_footings: number;
  checks: CodeCheckItem[];
}

export interface FullBOMLineItem {
  category: string;
  item: string;
  spec: string;
  unit: string;
  qty: number;
  unit_rate: number;
  est_cost: number;
}

export interface FullBuildingBOM {
  currency: string;
  total_primary_steel_kg: number;
  total_connection_steel_kg: number;
  total_secondary_steel_kg: number;
  total_lateral_steel_kg: number;
  total_steel_kg: number;
  overall_steel_rate_kg_m2: number;
  roof_sheeting_area_m2: number;
  wall_sheeting_area_m2: number;
  total_concrete_m3: number;
  total_rebar_kg: number;
  est_total_cost: number;
  items: FullBOMLineItem[];
}

export interface AccessoriesConfig {
  enable_openings: boolean;
  rolling_shutter_count: number;
  shutter_width_mm: number;
  shutter_height_mm: number;
  shutter_wall?: 'left' | 'right';
  shutter_bay_indices?: number[];
  enable_canopy: boolean;
  canopy_side?: 'left' | 'right' | 'both';
  canopy_start_bay?: number;
  canopy_projection_mm: number;
  canopy_bays: number;
  enable_mezzanine: boolean;
  mezzanine_start_bay?: number | null;
  mezzanine_bays: number;
  mezzanine_height_mm: number;
  mezzanine_live_load_kpa: number;
  enable_crane: boolean;
  crane_capacity_mt: number;
  crane_rail_height_mm: number;
  enable_monitor_vent: boolean;
  monitor_width_mm: number;
  monitor_height_mm: number;
}

export interface Solver3DWarpingResult {
  num_nodes_3d: number;
  num_elements_3d: number;
  total_dofs_7dof: number;
  active_brace_members: number;
  slack_brace_members: number;
  max_lateral_drift_mm: number;
  max_longitudinal_drift_mm: number;
  max_vertical_deflection_mm: number;
  max_torsion_knm: number;
  max_bimoment_knm2: number;
  max_warping_stress_mpa: number;
  max_p_delta_b1_factor: number;
  p_delta_iterations: number;
  converged: boolean;
  notes: string[];
}

export interface AccessoryBox3D {
  kind: 'opening' | 'canopy' | 'mezzanine' | 'crane_girder' | 'monitor_vent';
  center: [number, number, number];
  size: [number, number, number];
  label: string;
}

export interface AccessoriesResult {
  total_accessory_steel_kg: number;
  cladding_deduction_m2: number;
  mezzanine_deck_area_m2: number;
  crane_girder_profile: string;
  mezzanine_beam_profile: string;
  items: Array<{ name: string; spec: string; steel_kg: number; area_m2: number; notes: string }>;
  boxes_3d: AccessoryBox3D[];
}

export interface ProjectModel {
  schema_version: string;
  meta: ProjectMeta;
  geometry: GeometryInput;
  sections: FrameSectionConfig;
  loads: LoadsInput;
  serviceability: ServiceabilityLimits;
  connection_config?: ConnectionDesignConfig;
  foundation_config?: FoundationConfig;
  bracing_config?: BracingConfig;
  costing_config?: CostingConfig;
  accessories_config?: AccessoriesConfig;
  enable_p_delta: boolean;
}

export interface Node2D {
  id: string;
  x_mm: number;
  y_mm: number;
  support: 'none' | 'pinned' | 'fixed';
  role: string;
}

export interface MemberDefinition {
  id: string;
  role: string;
  start_node: string;
  end_node: string;
  section: TaperedISection;
  length_mm: number;
  angle_deg: number;
  unbraced_outer_mm: number;
  unbraced_inner_mm: number;
}

export interface SubElement {
  id: string;
  member_id: string;
  role: string;
  index: number;
  start_node: string;
  end_node: string;
  length_mm: number;
  angle_rad: number;
  d_start_mm: number;
  d_end_mm: number;
  d_mid_mm: number;
  tw_mm: number;
  bf_top_mm: number;
  tf_top_mm: number;
  bf_bot_mm: number;
  tf_bot_mm: number;
  total_depth_mid_mm: number;
}

export interface CodeCheckItem {
  check_name: string;
  clause: string;
  demand: number;
  capacity: number;
  unit: string;
  ratio: number;
  status: 'PASS' | 'FAIL' | 'WARN';
  notes: string;
}

export interface StationResult {
  sub_element_id: string;
  member_id: string;
  role: string;
  x_start_mm: number;
  y_start_mm: number;
  x_end_mm: number;
  y_end_mm: number;
  d_mid_mm: number;
  total_depth_mid_mm: number;
  section_class: 'plastic' | 'compact' | 'semi_compact' | 'slender';
  governing_combo: string;
  axial_n: number;
  shear_n: number;
  moment_nmm: number;
  max_ratio: number;
  status: 'PASS' | 'FAIL';
  requires_web_stiffener: boolean;
  checks: CodeCheckItem[];
}

export interface MemberSummary {
  member_id: string;
  role: string;
  max_ratio: number;
  governing_combo: string;
  governing_check: string;
  status: 'PASS' | 'FAIL';
  mass_kg: number;
  requires_web_stiffener: boolean;
}

export interface ServiceabilityResult {
  eave_sway_mm: number;
  allowable_sway_mm: number;
  sway_ratio: number;
  sway_governing_combo: string;
  sway_status: 'PASS' | 'FAIL';
  apex_deflection_mm: number;
  allowable_roof_deflection_mm: number;
  roof_deflection_ratio: number;
  roof_governing_combo: string;
  roof_status: 'PASS' | 'FAIL';
}

export interface PurlinGirtInfo {
  kind: 'purlin' | 'girt' | 'eave_strut';
  start: [number, number, number];
  end: [number, number, number];
}

export interface LoadArrow3D {
  case_name: string;
  start: [number, number, number];
  direction: [number, number, number];
  magnitude_kn_m: number;
}

export interface LoadCaseResult {
  name: string;
  category: 'primary' | 'uls_combo' | 'sls_combo';
  description: string;
  nodal_displacements: Record<string, [number, number, number]>;
  reactions: Record<string, [number, number, number]>;
  element_forces: Record<string, Record<string, number>>;
  p_delta_iterations: number;
  p_delta_converged: boolean;
}

export interface BOMItem {
  mark: string;
  member_role: string;
  plate_type: string;
  grade: string;
  thickness_mm: number;
  width_start_mm: number;
  width_end_mm: number;
  length_mm: number;
  qty_per_frame: number;
  num_frames: number;
  total_qty: number;
  unit_weight_kg: number;
  total_weight_kg: number;
  surface_area_m2: number;
}

export interface BOMSummary {
  num_frames: number;
  frame_weight_kg: number;
  total_primary_weight_kg: number;
  total_surface_area_m2: number;
  kg_per_m2_plan: number;
  weight_by_thickness_kg: Record<string, number>;
  items: BOMItem[];
}

export interface WindSummary {
  vb_mps: number;
  vz_mps: number;
  k1: number;
  k2: number;
  k3: number;
  k4: number;
  pz_kpa: number;
  pd_kpa: number;
  cpi_values: number[];
  cpe_by_zone: Record<string, Record<string, number>>;
}

export interface SeismicSummary {
  enabled: boolean;
  zone: string;
  zone_factor_z: number;
  period_sec: number;
  sa_by_g: number;
  ah: number;
  seismic_weight_kn: number;
  base_shear_kn: number;
}

export interface AnalysisResult {
  project_name: string;
  code_pack: string;
  status: 'PASS' | 'FAIL';
  max_strength_ratio: number;
  max_serviceability_ratio: number;
  governing_combo: string;
  elastic_critical_factor: number | null;
  p_delta_amplification_est: number;
  solver_warnings: string[];
  wind_summary: WindSummary;
  seismic_summary: SeismicSummary;
  serviceability: ServiceabilityResult;
  nodes: Node2D[];
  members: MemberDefinition[];
  sub_elements: SubElement[];
  station_results: StationResult[];
  member_summaries: MemberSummary[];
  load_cases: LoadCaseResult[];
  load_arrows: LoadArrow3D[];
  secondary_members_3d: PurlinGirtInfo[];
  bom: BOMSummary;
  connections?: ConnectionDesignResult | null;
  lateral?: LateralSystemResult | null;
  foundation?: FoundationDesignResult | null;
  full_bom?: FullBuildingBOM | null;
  solver_3d?: Solver3DWarpingResult | null;
  accessories?: AccessoriesResult | null;
  frame_z_positions_mm: number[];
}

export interface OptimizationIteration {
  iteration: number;
  frame_weight_kg: number;
  max_strength_ratio: number;
  max_serviceability_ratio: number;
  status: 'PASS' | 'FAIL';
  action: string;
}

export interface OptimizationResult {
  initial_frame_weight_kg: number;
  optimized_frame_weight_kg: number;
  savings_kg: number;
  savings_percent: number;
  iterations_run: number;
  converged: boolean;
  optimized_model: ProjectModel;
  analysis: AnalysisResult;
  history: OptimizationIteration[];
}

export type AppScreen = 'hub' | 'workbench';
export type WorkMode = 'build' | 'check';

export interface SavedProjectSummary {
  id: number;
  owner_user_id?: number | null;
  owner_name?: string;
  owner_email?: string;
  name: string;
  mode: WorkMode;
  primary_code: string;
  load_code: string;
  status: string;
  max_dc: number;
  total_steel_mt: number;
  created_at: string;
  updated_at: string;
}

export interface AdminUserSummary {
  id: number;
  email: string;
  full_name: string;
  role: 'admin' | 'engineer' | string;
  created_at: string;
  last_login_at: string | null;
  project_count: number;
}

export interface ReviewLogItem {
  id: number;
  reviewer_name: string;
  action: 'APPROVED' | 'REVISE';
  note: string;
  created_at: string;
}

export interface SavedProjectDetail extends SavedProjectSummary {
  model: ProjectModel;
  review_logs: ReviewLogItem[];
}

export interface SelectedObjectInfo {
  id: string;
  name: string;
  category: string;
  status?: 'PASS' | 'FAIL' | 'INFO';
  dc?: number;
  props: Array<{ label: string; value: string }>;
  jumpTab?: 'trace' | 'connections' | 'warehouse' | 'bom' | 'pro';
  stationId?: string;
}

export interface BenchmarkCheckItem {
  id: string;
  category: 'analytical_fea' | 'buckling' | 'code_formula' | 'model_equilibrium';
  name: string;
  reference_source: string;
  metric: string;
  computed: number;
  expected: number;
  unit: string;
  error_pct: number;
  tolerance_pct: number;
  status: 'PASS' | 'FAIL';
  notes: string;
}

export interface ValidationReport {
  overall_status: 'PASS' | 'FAIL';
  passed_count: number;
  total_count: number;
  max_error_pct: number;
  checks: BenchmarkCheckItem[];
  disclaimer: string;
}

export interface NestingPlacement {
  mark: string;
  plate_type: string;
  x_mm: number;
  y_mm: number;
  length_mm: number;
  width_mm: number;
  paired_taper: boolean;
  rotated: boolean;
}

export interface NestingSheetPreview {
  sheet_index: number;
  stock_width_mm: number;
  stock_length_mm: number;
  used_area_pct: number;
  placements: NestingPlacement[];
}

export interface PlateThicknessNesting {
  thickness_mm: number;
  grade: string;
  pieces_count: number;
  paired_web_groups: number;
  sheets_required: number;
  net_weight_kg: number;
  gross_stock_weight_kg: number;
  scrap_weight_kg: number;
  scrap_pct: number;
  utilization_pct: number;
  preview_sheet: NestingSheetPreview | null;
  sheets: NestingSheetPreview[];
}

export interface PlateNestingResult {
  stock_width_mm: number;
  stock_length_mm: number;
  kerf_mm: number;
  total_sheets: number;
  total_net_kg: number;
  total_gross_kg: number;
  total_scrap_kg: number;
  overall_scrap_pct: number;
  overall_utilization_pct: number;
  naive_scrap_pct_est: number;
  pairing_savings_kg: number;
  by_thickness: PlateThicknessNesting[];
}

export interface ModalModeResult {
  mode_number: number;
  period_sec: number;
  frequency_hz: number;
  omega_rad_s: number;
  sa_by_g: number;
  mass_participation_x_pct: number;
  mass_participation_y_pct: number;
  dominant_direction: 'Lateral Sway (X)' | 'Vertical Bounce (Y)' | 'Coupled';
  mode_shape: Record<string, [number, number]>;
}

export interface ModalAnalysisResult {
  total_seismic_mass_kg: number;
  total_weight_kn: number;
  fundamental_period_sec: number;
  num_modes: number;
  cumulative_mass_x_pct: number;
  cumulative_mass_y_pct: number;
  srss_dynamic_base_shear_kn: number;
  static_base_shear_kn: number;
  scale_factor_applied: number;
  modes: ModalModeResult[];
  notes: string[];
}

export type ViewMode = 'solid' | 'utilization' | 'bmd' | 'sfd' | 'axial' | 'deflection';

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role: string;
  company_name?: string;
  company_address?: string;
  company_contact?: string;
  company_footer?: string;
  company_logo_data_url?: string;
  created_at: string;
}
