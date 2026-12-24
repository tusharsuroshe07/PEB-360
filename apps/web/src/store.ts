import { create } from 'zustand';
import {
  analyzeModelApi,
  fetchCodes,
  fetchCurrentUserApi,
  fetchPresets,
  listProjectsApi,
  loginApi,
  logoutApi,
  optimizeModelApi,
  registerApi,
  saveProjectApi,
  setUnauthorizedHandler,
} from './api';
import type {
  AnalysisResult,
  AuthUser,
  CodeMetadata,
  ModalModeResult,
  OptimizationResult,
  ProjectModel,
  SavedProjectSummary,
  SelectedObjectInfo,
  ViewMode,
} from './types';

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
  clearAuthError: () => void;
  clearAuthNotice: () => void;
  init: () => Promise<void>;
  selectPreset: (id: string) => Promise<void>;
  loadProjectModel: (model: ProjectModel) => Promise<void>;
  saveCurrentProject: () => Promise<void>;
  updateModel: (updater: (m: ProjectModel) => ProjectModel) => void;
  runAnalyze: () => Promise<void>;
  runOptimize: () => Promise<void>;
  undoOptimization: () => Promise<void>;
  undoModel: () => void;
  redoModel: () => void;
  setViewMode: (mode: ViewMode) => void;
  setShowSecondary: (show: boolean) => void;
  setShowBracing: (show: boolean) => void;
  setShowLoads: (show: boolean) => void;
  setSelectedCase: (name: string) => void;
  setSelectedStationId: (id: string | null) => void;
  setSelectedObject: (obj: SelectedObjectInfo | null) => void;
  setActiveModalMode: (mode: ModalModeResult | null) => void;
  setActiveTab: (tab: 'summary' | 'trace' | 'connections' | 'warehouse' | 'bom' | 'optimizer' | 'modules' | 'pro' | 'validation' | 'nesting' | 'modal') => void;
}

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
  activePresetId: 'warehouse_24x45',
  model: null,
  previousModel: null,
  historyPast: [],
  historyFuture: [],
  result: null,
  optimization: null,
  viewMode: 'utilization',
  showSecondary: true,
  showBracing: true,
  showLoads: true,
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
      model: null,
      previousModel: null,
      historyPast: [],
      historyFuture: [],
      result: null,
      optimization: null,
      selectedObject: null,
      activeModalMode: null,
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
    set({ activePresetId: id, currentProjectId: null, model, optimization: null, loading: true, error: null });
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
    set({ model: incoming, currentProjectId: null, optimization: null, loading: true, error: null });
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

  saveCurrentProject: async () => {
    const { model, currentProjectId } = get();
    if (!model) return;
    set({ saving: true, error: null, toast: null });
    try {
      const saved = await saveProjectApi(model.meta.name, 'build', model, currentProjectId);
      const projects = await listProjectsApi();
      set({ currentProjectId: saved.id, projects, saving: false, toast: `Saved "${saved.name}"` });
      setTimeout(() => set({ toast: null }), 2800);
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Save failed', saving: false });
    }
  },

  updateModel: (updater) => {
    const cur = get().model;
    if (!cur) return;
    const past = [...get().historyPast.slice(-24), structuredClone(cur)];
    set({ model: updater(structuredClone(cur)), historyPast: past, historyFuture: [] });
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
