import { create } from 'zustand';
import {
  analyzeModelApi,
  fetchCodes,
  fetchCurrentUserApi,
  fetchPresets,
  getProjectApi,
  listProjectsApi,
  loginApi,
  logoutApi,
  optimizeModelApi,
  registerApi,
  saveProjectApi,
  setUnauthorizedHandler,
  updateProjectDetailsApi,
} from './api';
import type { ProjectDetailsPayload } from './api';
import type {
  AnalysisResult,
  AuthUser,
  CodeMetadata,
  LoadCodeId,
  ModalModeResult,
  OptimizationResult,
  PrimaryCodeId,
  ProjectModel,
  SavedProjectSummary,
  SelectedObjectInfo,
  ViewMode,
} from './types';

export interface NewProjectInput {
  name: string;
  client?: string;
  location?: string;
  presetId: string;
  topology: 'gable' | 'mono_slope' | 'lean_to' | 'multi_gable' | 'saw_tooth' | 'curved_arch';
  span_m: number;
  bays: number;
  bay_spacing_m: number;
  eave_height_m: number;
  primary_code: PrimaryCodeId;
}

interface AppState {
  user: AuthUser | null;
  authChecked: boolean;
  authBusy: boolean;
  authError: string | null;
  authNotice: string | null;
  codes: CodeMetadata[];
  presets: Record<string, ProjectModel>;
  projects: SavedProjectSummary[];
  currentProjectId: number | null;
  isDirty: boolean;
  viewResetCounter: number;
  activePresetId: string;
  model: ProjectModel | null;
  previousModel: ProjectModel | null;
  historyPast: ProjectModel[];
  historyFuture: ProjectModel[];
  result: AnalysisResult | null;
  optimization: OptimizationResult | null;
  viewMode: ViewMode;
  showSecondary: boolean;
  showBracing: boolean;
  bracingWindDir: 'pos_z' | 'neg_z';
  showLoads: boolean;
  selectedCase: string;
  selectedStationId: string | null;
  selectedObject: SelectedObjectInfo | null;
  activeModalMode: ModalModeResult | null;
  activeTab: 'summary' | 'trace' | 'connections' | 'warehouse' | 'bom' | 'optimizer' | 'modules' | 'pro' | 'validation' | 'nesting' | 'modal';
  loading: boolean;
  optimizing: boolean;
  saving: boolean;
  toast: string | null;
  error: string | null;

  checkAuth: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<boolean>;
  logout: () => Promise<void>;
  setUser: (user: AuthUser) => void;
  clearAuthError: () => void;
  clearAuthNotice: () => void;
  init: () => Promise<void>;
  selectPreset: (id: string) => Promise<void>;
  loadProjectModel: (model: ProjectModel) => Promise<void>;
  loadSavedProject: (id: number) => Promise<void>;
  createNewProject: (input: NewProjectInput) => Promise<void>;
  saveCurrentProject: (nameOverride?: string) => Promise<void>;
  saveProjectAsNew: (name: string) => Promise<void>;
  updateProjectDetails: (projectId: number | null, details: ProjectDetailsPayload) => Promise<void>;
  duplicateSavedProject: (id: number) => Promise<void>;
  setProjects: (projects: SavedProjectSummary[]) => void;
  updateModel: (updater: (m: ProjectModel) => ProjectModel) => void;
  runAnalyze: () => Promise<void>;
  runOptimize: () => Promise<void>;
  undoOptimization: () => Promise<void>;
  undoModel: () => void;
  redoModel: () => void;
  setViewMode: (mode: ViewMode) => void;
  setShowSecondary: (show: boolean) => void;
  setShowBracing: (show: boolean) => void;
  setBracingWindDir: (dir: 'pos_z' | 'neg_z') => void;
  setShowLoads: (show: boolean) => void;
  setSelectedCase: (name: string) => void;
  setSelectedStationId: (id: string | null) => void;
  setSelectedObject: (obj: SelectedObjectInfo | null) => void;
  setActiveModalMode: (mode: ModalModeResult | null) => void;
  setActiveTab: (tab: 'summary' | 'trace' | 'connections' | 'warehouse' | 'bom' | 'optimizer' | 'modules' | 'pro' | 'validation' | 'nesting' | 'modal') => void;
}

const DEFAULT_VIEW_STATE = {
  viewMode: 'solid' as ViewMode,
  showSecondary: true,
  showBracing: true,
  bracingWindDir: 'pos_z' as const,
  showLoads: true,
  selectedObject: null,
  activeModalMode: null,
  activeTab: 'summary' as const,
};

export const useAppStore = create<AppState>((set, get) => ({
  user: null,
  authChecked: false,
  authBusy: false,
  authError: null,
  authNotice: null,
  codes: [],
  presets: {},
  projects: [],
  currentProjectId: null,
  isDirty: false,
  viewResetCounter: 0,
  activePresetId: 'warehouse_24x45',
  model: null,
  previousModel: null,
  historyPast: [],
  historyFuture: [],
  result: null,
  optimization: null,
  ...DEFAULT_VIEW_STATE,
  selectedCase: '1.5(DL+CL+LL)',
  selectedStationId: null,
  selectedObject: null,
  activeModalMode: null,
  activeTab: 'summary',
  loading: false,
  optimizing: false,
  saving: false,
  toast: null,
  error: null,

  setUser: (user) => set({ user }),
  clearAuthError: () => set({ authError: null }),
  clearAuthNotice: () => set({ authNotice: null }),

  checkAuth: async () => {
    setUnauthorizedHandler(() => {
      set({
        user: null,
        projects: [],
        currentProjectId: null,
        model: null,
        result: null,
        optimization: null,
        authError: 'Your session expired. Please sign in again.',
      });
    });
    try {
      const user = await fetchCurrentUserApi();
      set({ user, authChecked: true });
      if (user) {
        await get().init();
      }
    } catch {
      set({ user: null, authChecked: true });
    }
  },

  login: async (email, password) => {
    set({ authBusy: true, authError: null, authNotice: null });
    try {
      const user = await loginApi(email, password);
      set({ user, authBusy: false, authError: null, authNotice: null });
      await get().init();
    } catch (e) {
      set({ authBusy: false, authError: e instanceof Error ? e.message : 'Sign in failed.' });
    }
  },

  register: async (email, password, fullName) => {
    set({ authBusy: true, authError: null, authNotice: null });
    try {
      await registerApi(email, password, fullName);
      set({
        user: null,
        authBusy: false,
        authError: null,
        authNotice: 'Account created successfully. Please sign in with your email and password.',
      });
      return true;
    } catch (e) {
      set({ authBusy: false, authError: e instanceof Error ? e.message : 'Registration failed.' });
      return false;
    }
  },

  logout: async () => {
    try {
      await logoutApi();
    } catch {
      // Clear local session state even if network call fails
    }
    set({
      user: null,
      projects: [],
      currentProjectId: null,
      isDirty: false,
      viewResetCounter: get().viewResetCounter + 1,
      model: null,
      previousModel: null,
      historyPast: [],
      historyFuture: [],
      result: null,
      optimization: null,
      ...DEFAULT_VIEW_STATE,
      toast: null,
      error: null,
      authError: null,
    });
  },

  init: async () => {
    set({ loading: true, error: null });
    try {
      const [codes, presets, projects] = await Promise.all([fetchCodes(), fetchPresets(), listProjectsApi()]);
      const firstId = presets['warehouse_24x45'] ? 'warehouse_24x45' : Object.keys(presets)[0];
      const model = structuredClone(presets[firstId]);
      const result = await analyzeModelApi(model);
      set({
        codes,
        presets,
        projects,
        activePresetId: firstId,
        currentProjectId: null,
        isDirty: false,
        model,
        result,
        selectedCase: result.governing_combo || '1.5(DL+CL+LL)',
        selectedStationId: result.station_results[0]?.sub_element_id ?? null,
        loading: false,
      });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Failed to connect to backend API', loading: false });
    }
  },

  selectPreset: async (id) => {
    const preset = get().presets[id];
    if (!preset) return;
    const model = structuredClone(preset);
    set({
      activePresetId: id,
      currentProjectId: null,
      isDirty: false,
      viewResetCounter: get().viewResetCounter + 1,
      ...DEFAULT_VIEW_STATE,
      model,
      optimization: null,
      loading: true,
      error: null,
    });
    try {
      const result = await analyzeModelApi(model);
      set({
        result,
        selectedCase: result.governing_combo || '1.5(DL+CL+LL)',
        selectedStationId: result.station_results[0]?.sub_element_id ?? null,
        loading: false,
      });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Analysis failed', loading: false });
    }
  },

  loadProjectModel: async (incoming) => {
    set({
      model: incoming,
      currentProjectId: null,
      isDirty: false,
      viewResetCounter: get().viewResetCounter + 1,
      ...DEFAULT_VIEW_STATE,
      optimization: null,
      loading: true,
      error: null,
    });
    try {
      const result = await analyzeModelApi(incoming);
      set({
        result,
        selectedCase: result.governing_combo || '1.5(DL+CL+LL)',
        selectedStationId: result.station_results[0]?.sub_element_id ?? null,
        loading: false,
      });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Failed to load model', loading: false });
    }
  },

  setProjects: (projects) => set({ projects }),

  createNewProject: async (input) => {
    const { presets, user } = get();
    const baseKey = presets[input.presetId] ? input.presetId : Object.keys(presets)[0];
    const base = presets[baseKey];
    if (!base) throw new Error('No base template available.');

    const next = structuredClone(base);
    const loadCodeMap: Record<PrimaryCodeId, LoadCodeId> = {
      IS800: 'IS800',
      AISC: 'ASCE7',
      EC3: 'EC3',
      '3ECP': '3ECP',
      NSCP: 'NSCP',
      BNBC: 'BNBC',
    };
    const spanMm = Math.max(6000, Math.round(input.span_m * 1000));
    const bays = Math.max(1, Math.min(20, Math.round(input.bays)));
    const bayMm = Math.max(3000, Math.round(input.bay_spacing_m * 1000));
    const eaveMm = Math.max(3000, Math.round(input.eave_height_m * 1000));

    next.meta.name = input.name.trim();
    next.meta.client = (input.client ?? '').trim();
    next.meta.location = (input.location ?? '').trim() || next.meta.location;
    next.meta.engineer = user?.full_name || user?.email || next.meta.engineer;
    next.meta.primary_code = input.primary_code;
    next.meta.load_code = loadCodeMap[input.primary_code];
    next.meta.code_pack = `${input.primary_code} + ${loadCodeMap[input.primary_code]}`;

    next.geometry.building_topology = input.topology;
    next.geometry.span_mm = spanMm;
    next.geometry.bay_spacings_mm = Array.from({ length: bays }, () => bayMm);
    next.geometry.eave_height_left_mm = eaveMm;
    next.geometry.eave_height_right_mm =
      input.topology === 'mono_slope' || input.topology === 'lean_to'
        ? Math.max(3000, Math.round(eaveMm + Math.tan((next.geometry.roof_slope_deg * Math.PI) / 180) * spanMm))
        : eaveMm;
    // Clear interior columns if switching to clear-span topology
    if (input.topology !== 'multi_gable' && input.topology !== 'saw_tooth' && input.presetId !== 'multispan_36x48') {
      next.geometry.interior_column_positions_mm = [];
    }

    set({ loading: true, saving: true, error: null, toast: null });
    try {
      const result = await analyzeModelApi(next);
      const saved = await saveProjectApi(next.meta.name, 'build', next, null);
      const projects = await listProjectsApi();
      set({
        model: next,
        currentProjectId: saved.id,
        isDirty: false,
        viewResetCounter: get().viewResetCounter + 1,
        ...DEFAULT_VIEW_STATE,
        projects,
        result,
        optimization: null,
        previousModel: null,
        historyPast: [],
        historyFuture: [],
        selectedCase: result.governing_combo || '1.5(DL+CL+LL)',
        selectedStationId: result.station_results[0]?.sub_element_id ?? null,
        loading: false,
        saving: false,
        toast: `Created "${saved.name}"`,
      });
      setTimeout(() => set({ toast: null }), 2800);
    } catch (e) {
      set({
        error: e instanceof Error ? e.message : 'Failed to create project',
        loading: false,
        saving: false,
      });
      throw e;
    }
  },

  loadSavedProject: async (id) => {
    set({ loading: true, error: null });
    try {
      const detail = await getProjectApi(id);
      const result = await analyzeModelApi(detail.model);
      set({
        model: detail.model,
        currentProjectId: detail.id,
        isDirty: false,
        viewResetCounter: get().viewResetCounter + 1,
        ...DEFAULT_VIEW_STATE,
        optimization: null,
        result,
        historyPast: [],
        historyFuture: [],
        selectedCase: result.governing_combo || '1.5(DL+CL+LL)',
        selectedStationId: result.station_results[0]?.sub_element_id ?? null,
        loading: false,
        toast: `Loaded "${detail.name}"`,
      });
      setTimeout(() => set({ toast: null }), 2800);
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Failed to load saved project', loading: false });
      throw e;
    }
  },

  saveCurrentProject: async (nameOverride) => {
    const { model, currentProjectId } = get();
    if (!model) return;
    const name = (nameOverride || model.meta.name).trim() || model.meta.name;
    const modelToSave = name !== model.meta.name ? { ...model, meta: { ...model.meta, name } } : model;
    set({ saving: true, error: null, toast: null });
    try {
      const saved = await saveProjectApi(name, 'build', modelToSave, currentProjectId);
      const projects = await listProjectsApi();
      set({ model: modelToSave, currentProjectId: saved.id, isDirty: false, projects, saving: false, toast: `Saved "${saved.name}"` });
      setTimeout(() => set({ toast: null }), 2800);
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Save failed', saving: false });
    }
  },

  saveProjectAsNew: async (name) => {
    const { model } = get();
    if (!model) return;
    const cleanName = name.trim() || model.meta.name;
    const modelToSave = cleanName !== model.meta.name ? { ...model, meta: { ...model.meta, name: cleanName } } : model;
    set({ saving: true, error: null, toast: null });
    try {
      const saved = await saveProjectApi(cleanName, 'build', modelToSave, null);
      const projects = await listProjectsApi();
      set({ model: modelToSave, currentProjectId: saved.id, isDirty: false, projects, saving: false, toast: `Saved new "${saved.name}"` });
      setTimeout(() => set({ toast: null }), 2800);
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Save failed', saving: false });
    }
  },

  updateProjectDetails: async (projectId, details) => {
    const clean: ProjectDetailsPayload = {
      name: details.name.trim(),
      client: details.client.trim(),
      location: details.location.trim(),
      engineer: details.engineer.trim(),
    };
    if (!clean.name) throw new Error('Project name cannot be empty.');
    const curModel = get().model;
    const curId = get().currentProjectId;

    if (projectId === null) {
      if (!curModel) return;
      set({
        model: { ...curModel, meta: { ...curModel.meta, ...clean } },
        toast: 'Project details updated',
      });
      setTimeout(() => set({ toast: null }), 2500);
      return;
    }

    set({ saving: true, error: null, toast: null });
    try {
      await updateProjectDetailsApi(projectId, clean);
      const projects = await listProjectsApi();
      const nextModel =
        curModel && curId === projectId
          ? { ...curModel, meta: { ...curModel.meta, ...clean } }
          : curModel;
      set({
        model: nextModel,
        projects,
        saving: false,
        toast: `Updated "${clean.name}"`,
      });
      setTimeout(() => set({ toast: null }), 2500);
    } catch (e) {
      set({
        error: e instanceof Error ? e.message : 'Failed to update project details',
        saving: false,
      });
      throw e;
    }
  },

  duplicateSavedProject: async (id) => {
    set({ saving: true, error: null, toast: null });
    try {
      const detail = await getProjectApi(id);
      const copyName = `${detail.name} (Copy)`;
      const copyModel = { ...detail.model, meta: { ...detail.model.meta, name: copyName } };
      await saveProjectApi(copyName, detail.mode || 'build', copyModel, null);
      const projects = await listProjectsApi();
      set({ projects, saving: false, toast: `Duplicated "${detail.name}"` });
      setTimeout(() => set({ toast: null }), 2800);
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Duplicate failed', saving: false });
    }
  },

  updateModel: (updater) => {
    const cur = get().model;
    if (!cur) return;
    const past = [...get().historyPast.slice(-24), structuredClone(cur)];
    set({ model: updater(structuredClone(cur)), isDirty: true, historyPast: past, historyFuture: [] });
  },

  undoModel: () => {
    const { historyPast, model, historyFuture } = get();
    if (!model || historyPast.length === 0) return;
    const prev = historyPast[historyPast.length - 1];
    set({
      model: prev,
      historyPast: historyPast.slice(0, -1),
      historyFuture: [structuredClone(model), ...historyFuture.slice(0, 24)],
    });
  },

  redoModel: () => {
    const { historyPast, model, historyFuture } = get();
    if (!model || historyFuture.length === 0) return;
    const next = historyFuture[0];
    set({
      model: next,
      historyPast: [...historyPast.slice(-24), structuredClone(model)],
      historyFuture: historyFuture.slice(1),
    });
  },

  runAnalyze: async () => {
    const model = get().model;
    if (!model) return;
    set({ loading: true, error: null });
    try {
      const result = await analyzeModelApi(model);
      set({
        result,
        selectedCase: result.load_cases.some((c) => c.name === get().selectedCase)
          ? get().selectedCase
          : result.governing_combo || '1.5(DL+CL+LL)',
        loading: false,
      });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Analysis failed', loading: false });
    }
  },

  runOptimize: async () => {
    const model = get().model;
    if (!model) return;
    set({ optimizing: true, error: null, previousModel: structuredClone(model) });
    try {
      const opt = await optimizeModelApi(model);
      set({
        optimization: opt,
        model: opt.optimized_model,
        result: opt.analysis,
        activeTab: 'optimizer',
        selectedCase: opt.analysis.governing_combo || '1.5(DL+CL+LL)',
        optimizing: false,
      });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Optimization failed', optimizing: false });
    }
  },

  undoOptimization: async () => {
    const prev = get().previousModel;
    if (!prev) return;
    set({ model: prev, previousModel: null, loading: true });
    try {
      const result = await analyzeModelApi(prev);
      set({ result, loading: false });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Undo failed', loading: false });
    }
  },

  setViewMode: (viewMode) => set({ viewMode }),
  setShowSecondary: (showSecondary) => set({ showSecondary }),
  setShowBracing: (showBracing) => set({ showBracing }),
  setBracingWindDir: (bracingWindDir) => set({ bracingWindDir }),
  setShowLoads: (showLoads) => set({ showLoads }),
  setSelectedCase: (selectedCase) => set({ selectedCase }),
  setSelectedStationId: (selectedStationId) => {
    set({ selectedStationId });
    if (selectedStationId) set({ activeTab: 'trace' });
  },
  setSelectedObject: (selectedObject) => {
    set({ selectedObject });
    if (selectedObject?.stationId) {
      set({ selectedStationId: selectedObject.stationId });
    }
  },
  setActiveModalMode: (activeModalMode) => set({ activeModalMode }),
  setActiveTab: (activeTab) => set({ activeTab }),
}));
