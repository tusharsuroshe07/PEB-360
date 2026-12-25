import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  ClipboardCheck,
  Copy,
  Database,
  FilePlus2,
  FolderOpen,
  History,
  Pencil,
  Plus,
  RefreshCw,
  Save,
  Search,
  Shield,
  Trash2,
  User as UserIcon,
  Users,
  X,
  XCircle,
} from 'lucide-react';
import {
  deleteProjectApi,
  getProjectApi,
  listAdminProjectsApi,
  listAdminUsersApi,
  listProjectsApi,
  submitReviewApi,
  updateUserRoleApi,
} from '../api';
import { useAppStore } from '../store';
import type { AdminUserSummary, PrimaryCodeId, ReviewLogItem, SavedProjectSummary } from '../types';

interface Props {
  open: boolean;
  initialMode?: 'list' | 'create' | 'edit';
  initialEditProjectId?: number | null;
  onClose: () => void;
}

const TOPOLOGIES: Array<{ id: 'gable' | 'mono_slope' | 'lean_to' | 'multi_gable' | 'saw_tooth' | 'curved_arch'; label: string }> = [
  { id: 'gable', label: 'Gable' },
  { id: 'mono_slope', label: 'Mono-Slope' },
  { id: 'lean_to', label: 'Lean-To' },
  { id: 'multi_gable', label: 'Multi-Gable' },
  { id: 'saw_tooth', label: 'Saw-Tooth' },
  { id: 'curved_arch', label: 'Curved Arch' },
];

const PRIMARY_CODES: PrimaryCodeId[] = ['IS800', 'AISC', 'EC3', '3ECP', 'NSCP', 'BNBC'];

const statusStyle = (status: string): string => {
  if (status === 'APPROVED' || status === 'PASS') {
    return 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/35';
  }
  if (status === 'REVISE') {
    return 'bg-amber-500/15 text-amber-300 border border-amber-500/35';
  }
  if (status === 'FAIL') {
    return 'bg-red-500/15 text-red-300 border border-red-500/35';
  }
  return 'bg-slate-700/60 text-slate-300 border border-slate-600';
};

export const ProjectsDrawer: React.FC<Props> = ({
  open,
  initialMode = 'list',
  initialEditProjectId = null,
  onClose,
}) => {
  const {
    user,
    model,
    presets,
    projects,
    currentProjectId,
    isDirty,
    saving,
    saveCurrentProject,
    saveProjectAsNew,
    updateProjectDetails,
    duplicateSavedProject,
    createNewProject,
    loadSavedProject,
    setProjects,
  } = useAppStore();

  const [creating, setCreating] = useState(initialMode === 'create');
  const [editing, setEditing] = useState(initialMode === 'edit');
  const [editingProjectId, setEditingProjectId] = useState<number | null>(null);
  const [editLoading, setEditLoading] = useState(false);
  const [editName, setEditName] = useState('');
  const [editClient, setEditClient] = useState('');
  const [editLocation, setEditLocation] = useState('');
  const [editEngineer, setEditEngineer] = useState('');
  const [newName, setNewName] = useState('');
  const [newClient, setNewClient] = useState('');
  const [newLocation, setNewLocation] = useState('');
  const [newPresetId, setNewPresetId] = useState('warehouse_24x45');
  const [newTopology, setNewTopology] = useState<'gable' | 'mono_slope' | 'lean_to' | 'multi_gable' | 'saw_tooth' | 'curved_arch'>('gable');
  const [newSpanM, setNewSpanM] = useState(20);
  const [newBays, setNewBays] = useState(5);
  const [newBaySpacingM, setNewBaySpacingM] = useState(7.5);
  const [newEaveM, setNewEaveM] = useState(8);
  const [newCode, setNewCode] = useState<PrimaryCodeId>('IS800');

  const [saveName, setSaveName] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [busyId, setBusyId] = useState<number | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [pendingLoadId, setPendingLoadId] = useState<number | null>(null);
  const [reviewOpenId, setReviewOpenId] = useState<number | null>(null);
  const [reviewLogs, setReviewLogs] = useState<Record<number, ReviewLogItem[]>>({});
  const [reviewNote, setReviewNote] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const isAdmin = (user?.role || '').toLowerCase() === 'admin';
  const [scope, setScope] = useState<'mine' | 'all' | 'users'>('mine');
  const [adminProjects, setAdminProjects] = useState<SavedProjectSummary[]>([]);
  const [adminUsers, setAdminUsers] = useState<AdminUserSummary[]>([]);
  const [ownerFilter, setOwnerFilter] = useState<string>('all');
  const [roleBusyId, setRoleBusyId] = useState<number | null>(null);

  const openEditDetails = async (projectId: number | null) => {
    setCreating(false);
    setEditing(true);
    setEditingProjectId(projectId);
    setErr(null);

    // If editing the currently loaded model (saved or unsaved draft), seed immediately for instant UI response.
    if (model && (projectId === null || projectId === currentProjectId)) {
      setEditName(model.meta.name || '');
      setEditClient(model.meta.client || '');
      setEditLocation(model.meta.location || '');
      setEditEngineer(model.meta.engineer || '');
      if (projectId === null) return;
    }

    if (projectId !== null) {
      setEditLoading(true);
      try {
        const detail = await getProjectApi(projectId);
        setEditName(detail.model.meta.name || detail.name || '');
        setEditClient(detail.model.meta.client || '');
        setEditLocation(detail.model.meta.location || '');
        setEditEngineer(detail.model.meta.engineer || '');
      } catch (e) {
        setErr(e instanceof Error ? e.message : 'Failed to load project details.');
      } finally {
        setEditLoading(false);
      }
    }
  };

  useEffect(() => {
    setReviewLogs({});
    setReviewOpenId(null);
    setReviewNote('');
    setSearchQuery('');
    setPendingLoadId(null);
    setConfirmDeleteId(null);
    setEditing(false);
    setEditingProjectId(null);
    setCreating(false);
    setScope('mine');
    setAdminProjects([]);
    setAdminUsers([]);
    setOwnerFilter('all');
    setErr(null);
  }, [user?.id]);

  useEffect(() => {
    if (open) {
      setErr(null);
      setConfirmDeleteId(null);
      if (model) setSaveName(model.meta.name);
      if (initialMode === 'edit') {
        void openEditDetails(initialEditProjectId);
      } else {
        setEditing(false);
        setCreating(initialMode === 'create');
      }
      void refresh();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialMode, initialEditProjectId]);

  if (!open) return null;

  const presetKeys = Object.keys(presets);
  const effectivePresetId = presets[newPresetId] ? newPresetId : presetKeys[0] || '';

  const applyTemplateDefaults = (pid: string) => {
    setNewPresetId(pid);
    const p = presets[pid];
    if (!p) return;
    setNewSpanM(Number((p.geometry.span_mm / 1000).toFixed(1)));
    setNewBays(p.geometry.bay_spacings_mm.length);
    setNewBaySpacingM(Number(((p.geometry.bay_spacings_mm[0] ?? 7500) / 1000).toFixed(1)));
    setNewEaveM(Number((p.geometry.eave_height_left_mm / 1000).toFixed(1)));
    setNewTopology(p.geometry.building_topology ?? 'gable');
    setNewCode(p.meta.primary_code);
  };

  const refresh = async (overrideOwnerFilter?: string) => {
    setRefreshing(true);
    setErr(null);
    try {
      const list = await listProjectsApi();
      setProjects(list);
      if (isAdmin) {
        const filt = overrideOwnerFilter ?? ownerFilter;
        const [allProj, allUsr] = await Promise.all([
          listAdminProjectsApi(filt),
          listAdminUsersApi(),
        ]);
        setAdminProjects(allProj);
        setAdminUsers(allUsr);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to load projects.');
    } finally {
      setRefreshing(false);
    }
  };

  const handleToggleRole = async (u: AdminUserSummary) => {
    const nextRole: 'admin' | 'engineer' = u.role === 'admin' ? 'engineer' : 'admin';
    setRoleBusyId(u.id);
    setErr(null);
    try {
      await updateUserRoleApi(u.id, nextRole);
      const allUsr = await listAdminUsersApi();
      setAdminUsers(allUsr);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to update role.');
    } finally {
      setRoleBusyId(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanName = newName.trim();
    if (!cleanName) {
      setErr('Please enter a project name.');
      return;
    }
    if (newSpanM < 6 || newBays < 1 || newBaySpacingM < 3 || newEaveM < 3) {
      setErr('Check dimensions: Span >= 6 m, Bays >= 1, Bay spacing >= 3 m, Eave height >= 3 m.');
      return;
    }
    if (presetKeys.length === 0) {
      setErr('Templates are still loading. Please wait a moment and try again.');
      return;
    }
    setErr(null);
    try {
      await createNewProject({
        name: cleanName,
        client: newClient,
        location: newLocation,
        presetId: effectivePresetId,
        topology: newTopology,
        span_m: newSpanM,
        bays: newBays,
        bay_spacing_m: newBaySpacingM,
        eave_height_m: newEaveM,
        primary_code: newCode,
      });
      setNewName('');
      setNewClient('');
      setNewLocation('');
      setCreating(false);
      onClose();
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : 'Failed to create project.');
    }
  };

  const handleSaveDetails = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanName = editName.trim();
    if (!cleanName) {
      setErr('Project name cannot be empty.');
      return;
    }
    setErr(null);
    try {
      await updateProjectDetails(editingProjectId, {
        name: cleanName,
        client: editClient,
        location: editLocation,
        engineer: editEngineer,
      });
      setSaveName(cleanName);
      setEditing(false);
      if (isAdmin) {
        void refresh();
      }
      if (initialMode === 'edit') {
        onClose();
      }
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : 'Failed to save project details.');
    }
  };

  const handleLoad = async (p: SavedProjectSummary, skipDirtyCheck = false) => {
    if (isDirty && p.id !== currentProjectId && !skipDirtyCheck) {
      setPendingLoadId(p.id);
      return;
    }
    setPendingLoadId(null);
    setBusyId(p.id);
    setErr(null);
    try {
      await loadSavedProject(p.id);
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to load project.');
    } finally {
      setBusyId(null);
    }
  };

  const handleSaveAndLoad = async (p: SavedProjectSummary) => {
    setBusyId(p.id);
    setErr(null);
    try {
      await saveCurrentProject(saveName.trim() || undefined);
      setPendingLoadId(null);
      await loadSavedProject(p.id);
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to save and switch project.');
    } finally {
      setBusyId(null);
    }
  };

  const activeList = scope === 'all' ? adminProjects : projects;
  const filteredProjects = activeList.filter((p) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      p.name.toLowerCase().includes(q) ||
      p.primary_code.toLowerCase().includes(q) ||
      p.status.toLowerCase().includes(q) ||
      (p.owner_name || '').toLowerCase().includes(q) ||
      (p.owner_email || '').toLowerCase().includes(q)
    );
  });

  const handleDelete = async (id: number) => {
    setBusyId(id);
    setErr(null);
    try {
      await deleteProjectApi(id);
      await refresh();
      setConfirmDeleteId(null);
      if (reviewOpenId === id) setReviewOpenId(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to delete project.');
    } finally {
      setBusyId(null);
    }
  };

  const toggleReview = async (id: number) => {
    if (reviewOpenId === id) {
      setReviewOpenId(null);
      return;
    }
    setReviewOpenId(id);
    setReviewNote('');
    setErr(null);
    try {
      const detail = await getProjectApi(id);
      setReviewLogs((prev) => ({ ...prev, [id]: detail.review_logs || [] }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to load review log.');
    }
  };

  const handleReview = async (id: number, action: 'APPROVED' | 'REVISE') => {
    setBusyId(id);
    setErr(null);
    try {
      const entry = await submitReviewApi(id, action, reviewNote.trim());
      setReviewLogs((prev) => ({ ...prev, [id]: [entry, ...(prev[id] || [])] }));
      setReviewNote('');
      await refresh();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to submit review.');
    } finally {
      setBusyId(null);
    }
  };

  const fmtDate = (iso: string) => {
    try {
      return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
    } catch {
      return iso;
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-slate-950/65 backdrop-blur-[1px]" onClick={onClose} />
      <aside className="relative z-10 w-full max-w-md h-full bg-slate-900 border-l border-slate-700 shadow-2xl flex flex-col">
        {/* Drawer Header */}
        <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <Database className="w-4 h-4 text-sky-400 shrink-0" />
            <div className="min-w-0">
              <h2 className="text-sm font-bold text-white leading-tight">
                {editing ? 'Edit Project Details' : creating ? 'Create New Project' : 'My Projects'}
              </h2>
              <p className="text-[10px] text-slate-400 truncate">
                {user?.full_name || user?.email} · {projects.length} saved
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            <button
              onClick={() => {
                if (editing) {
                  setEditing(false);
                } else {
                  setCreating((v) => !v);
                }
                setErr(null);
              }}
              className={`inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-semibold border transition ${
                creating || editing
                  ? 'bg-slate-800 border-slate-600 text-slate-200 hover:bg-slate-700'
                  : 'bg-sky-500 border-sky-400 text-slate-950 hover:bg-sky-400'
              }`}
            >
              {creating || editing ? (
                'Back to List'
              ) : (
                <>
                  <Plus className="w-3.5 h-3.5" /> New Project
                </>
              )}
            </button>
            {!creating && !editing && (
              <button
                onClick={() => void refresh()}
                disabled={refreshing}
                title="Refresh list"
                className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300 disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              </button>
            )}
            <button
              onClick={onClose}
              title="Close"
              className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {err && (
          <div className="mx-4 mt-3 text-xs text-red-200 bg-red-950/70 border border-red-800 rounded px-3 py-2">
            {err}
          </div>
        )}

        {/* Edit Project Details Form */}
        {editing ? (
          <form onSubmit={handleSaveDetails} className="flex-1 overflow-y-auto p-4 space-y-3 text-xs">
            <div className="text-[11px] text-slate-400 bg-slate-950/60 border border-slate-800 rounded px-3 py-2">
              {editingProjectId === null
                ? 'Editing active draft details. These appear immediately in Quote & Calc Report PDFs.'
                : 'Changes update this saved project immediately and appear in Quote & Calc Report PDFs.'}
            </div>

            {editLoading ? (
              <div className="py-8 text-center text-slate-400 text-xs">Loading project details...</div>
            ) : (
              <>
                <div>
                  <label className="block text-[11px] font-medium text-slate-300 mb-1">Project Name *</label>
                  <input
                    type="text"
                    required
                    autoFocus
                    maxLength={120}
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    placeholder="e.g. Pune Cold Storage 20x40m"
                    className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-300 mb-1">Client</label>
                  <input
                    type="text"
                    maxLength={120}
                    value={editClient}
                    onChange={(e) => setEditClient(e.target.value)}
                    placeholder="Client / Company name"
                    className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-300 mb-1">Location</label>
                  <input
                    type="text"
                    maxLength={160}
                    value={editLocation}
                    onChange={(e) => setEditLocation(e.target.value)}
                    placeholder="City / Site address"
                    className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-300 mb-1">Engineer</label>
                  <input
                    type="text"
                    maxLength={100}
                    value={editEngineer}
                    onChange={(e) => setEditEngineer(e.target.value)}
                    placeholder="Prepared by / Structural engineer"
                    className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                  />
                </div>
                <div className="flex items-center gap-2 pt-2">
                  <button
                    type="submit"
                    disabled={saving}
                    className="flex-1 py-2.5 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-50 text-slate-950 font-semibold text-xs inline-flex items-center justify-center gap-1.5 shadow"
                  >
                    <Save className="w-4 h-4" />
                    {saving ? 'Saving...' : 'Save Details'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setEditing(false);
                      setErr(null);
                    }}
                    className="px-4 py-2.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-medium text-xs"
                  >
                    Cancel
                  </button>
                </div>
              </>
            )}
          </form>
        ) : creating ? (
          <form onSubmit={handleCreate} className="flex-1 overflow-y-auto p-4 space-y-3 text-xs">
            <div>
              <label className="block text-[11px] font-medium text-slate-300 mb-1">Project Name *</label>
              <input
                type="text"
                required
                autoFocus
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. Pune Cold Storage 20x40m"
                className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
              />
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Client (optional)</label>
                <input
                  type="text"
                  value={newClient}
                  onChange={(e) => setNewClient(e.target.value)}
                  placeholder="Client name"
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Location (optional)</label>
                <input
                  type="text"
                  value={newLocation}
                  onChange={(e) => setNewLocation(e.target.value)}
                  placeholder="City / Site"
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-slate-300 mb-1">Starting Template</label>
              <select
                value={effectivePresetId}
                onChange={(e) => applyTemplateDefaults(e.target.value)}
                disabled={presetKeys.length === 0}
                className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500 disabled:opacity-50"
              >
                {presetKeys.length === 0 ? (
                  <option value="">Loading templates...</option>
                ) : (
                  presetKeys.map((k) => (
                    <option key={k} value={k}>
                      {presets[k]?.meta.name || k}
                    </option>
                  ))
                )}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Building Topology</label>
                <select
                  value={newTopology}
                  onChange={(e) => setNewTopology(e.target.value as typeof newTopology)}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                >
                  {TOPOLOGIES.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Primary Design Code</label>
                <select
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value as PrimaryCodeId)}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                >
                  {PRIMARY_CODES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Span (m)</label>
                <input
                  type="number"
                  min={6}
                  max={80}
                  step={0.5}
                  value={newSpanM}
                  onChange={(e) => setNewSpanM(Number(e.target.value))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs font-mono text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Eave Height (m)</label>
                <input
                  type="number"
                  min={3}
                  max={25}
                  step={0.5}
                  value={newEaveM}
                  onChange={(e) => setNewEaveM(Number(e.target.value))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs font-mono text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">No. of Bays</label>
                <input
                  type="number"
                  min={1}
                  max={20}
                  step={1}
                  value={newBays}
                  onChange={(e) => setNewBays(Number(e.target.value))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs font-mono text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Bay Spacing (m)</label>
                <input
                  type="number"
                  min={3}
                  max={12}
                  step={0.5}
                  value={newBaySpacingM}
                  onChange={(e) => setNewBaySpacingM(Number(e.target.value))}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs font-mono text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
            </div>

            <div className="bg-slate-950/70 border border-slate-800 rounded px-3 py-2 text-[11px] text-slate-400 flex justify-between">
              <span>Building Length:</span>
              <span className="font-mono text-slate-200">{(newBays * newBaySpacingM).toFixed(1)} m ({newBays} bays)</span>
            </div>

            <button
              type="submit"
              disabled={saving || presetKeys.length === 0}
              className="w-full py-2.5 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-50 text-slate-950 font-semibold text-xs inline-flex items-center justify-center gap-1.5 shadow"
            >
              <FilePlus2 className="w-4 h-4" />
              {saving ? 'Creating & Analyzing...' : presetKeys.length === 0 ? 'Loading Templates...' : 'Create & Open Project'}
            </button>
          </form>
        ) : (
          <>
            {/* Admin Scope Switcher */}
            {isAdmin && (
              <div className="px-4 pt-2.5 pb-1 border-b border-slate-800 bg-slate-950/50">
                <div className="grid grid-cols-3 gap-1 bg-slate-900 border border-slate-800 rounded-lg p-0.5 text-[10.5px] font-medium">
                  <button
                    type="button"
                    onClick={() => setScope('mine')}
                    className={`py-1 rounded-md inline-flex items-center justify-center gap-1 transition ${
                      scope === 'mine' ? 'bg-sky-500 text-slate-950 font-semibold' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    My ({projects.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setScope('all');
                      void refresh();
                    }}
                    className={`py-1 rounded-md inline-flex items-center justify-center gap-1 transition ${
                      scope === 'all' ? 'bg-amber-500 text-slate-950 font-semibold' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    <Shield className="w-3 h-3" /> All ({adminProjects.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setScope('users');
                      void refresh();
                    }}
                    className={`py-1 rounded-md inline-flex items-center justify-center gap-1 transition ${
                      scope === 'users' ? 'bg-amber-500 text-slate-950 font-semibold' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    <Users className="w-3 h-3" /> Users ({adminUsers.length})
                  </button>
                </div>
              </div>
            )}

            {/* Save Bar */}
            {model && scope === 'mine' && (
              <div className="px-4 py-3 bg-slate-950/60 border-b border-slate-800 space-y-2">
                <label className="block text-[10px] uppercase tracking-wider font-semibold text-slate-400">
                  Save Current Workbench Model
                </label>
                <input
                  type="text"
                  value={saveName}
                  onChange={(e) => setSaveName(e.target.value)}
                  placeholder="Project name"
                  className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => void saveCurrentProject(saveName.trim() || undefined)}
                    disabled={saving}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded bg-sky-500 hover:bg-sky-400 disabled:opacity-50 text-slate-950 font-semibold text-xs"
                  >
                    <Save className="w-3.5 h-3.5" />
                    {currentProjectId ? 'Update Active' : 'Save Project'}
                  </button>
                  <button
                    onClick={() => void saveProjectAsNew(saveName.trim() || model.meta.name)}
                    disabled={saving}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-medium text-xs disabled:opacity-50"
                  >
                    <Plus className="w-3.5 h-3.5" /> Save As New
                  </button>
                </div>
              </div>
            )}

            {/* Users Directory (Admin Only) */}
            {isAdmin && scope === 'users' ? (
              <div className="flex-1 overflow-y-auto p-4 space-y-2.5">
                {adminUsers.map((u) => {
                  const isSelf = u.id === user?.id;
                  const uIsAdmin = u.role === 'admin';
                  return (
                    <div key={u.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="text-xs font-semibold text-white truncate">
                              {u.full_name || u.email}
                            </span>
                            <span
                              className={`text-[9px] px-1.5 py-0.5 rounded font-semibold uppercase ${
                                uIsAdmin
                                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                                  : 'bg-slate-800 text-slate-300 border border-slate-700'
                              }`}
                            >
                              {u.role}
                            </span>
                          </div>
                          <div className="text-[10px] text-slate-400 truncate">{u.email}</div>
                          <div className="text-[10px] text-slate-500 mt-0.5">
                            {u.project_count} project{u.project_count === 1 ? '' : 's'}
                            {u.last_login_at ? ` · Last login ${fmtDate(u.last_login_at)}` : ''}
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 pt-2 border-t border-slate-800/80">
                        <button
                          type="button"
                          onClick={() => {
                            const filt = String(u.id);
                            setOwnerFilter(filt);
                            setScope('all');
                            void refresh(filt);
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/40 text-sky-300 text-[11px] font-medium"
                        >
                          <FolderOpen className="w-3 h-3" /> View Projects
                        </button>
                        <div className="flex-1" />
                        <button
                          type="button"
                          disabled={isSelf || roleBusyId === u.id}
                          onClick={() => void handleToggleRole(u)}
                          title={isSelf ? 'You cannot remove your own admin role' : undefined}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-[10.5px] disabled:opacity-40"
                        >
                          <Shield className="w-3 h-3 text-amber-400" />
                          {uIsAdmin ? 'Set Engineer' : 'Make Admin'}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
            /* Saved Projects List */
            <div className="flex-1 overflow-y-auto p-4 space-y-2.5">
              {isAdmin && scope === 'all' && (
                <select
                  value={ownerFilter}
                  onChange={(e) => {
                    const val = e.target.value;
                    setOwnerFilter(val);
                    void refresh(val);
                  }}
                  className="w-full bg-slate-950 border border-amber-500/40 rounded px-2.5 py-1.5 text-[11px] text-slate-200 focus:outline-none focus:border-amber-400"
                >
                  <option value="all">All Users &amp; Legacy Projects</option>
                  {adminUsers.map((u) => (
                    <option key={u.id} value={String(u.id)}>
                      {u.full_name || u.email} ({u.email}) — {u.project_count}
                    </option>
                  ))}
                  <option value="unassigned">Unassigned / Legacy Projects</option>
                </select>
              )}
              {activeList.length > 0 && (
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder={scope === 'all' ? 'Filter by project, user, code...' : 'Filter saved projects...'}
                    className="w-full bg-slate-950 border border-slate-800 rounded pl-8 pr-2.5 py-1.5 text-[11px] text-slate-200 placeholder-slate-500 focus:outline-none focus:border-sky-500"
                  />
                </div>
              )}
              {activeList.length === 0 ? (
                <div className="text-center py-8 px-4 border border-dashed border-slate-800 rounded-lg text-slate-400 text-xs space-y-3">
                  <div>{scope === 'all' ? 'No projects found for this filter.' : 'No saved projects yet for this account.'}</div>
                  {scope === 'mine' && (
                    <button
                      onClick={() => setCreating(true)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold text-xs"
                    >
                      <Plus className="w-3.5 h-3.5" /> Create Your First Project
                    </button>
                  )}
                </div>
              ) : filteredProjects.length === 0 ? (
                <div className="text-center py-6 text-slate-400 text-xs">
                  No projects match &ldquo;{searchQuery}&rdquo;.
                </div>
              ) : (
                filteredProjects.map((p) => {
                  const isActive = p.id === currentProjectId;
                  const isBusy = busyId === p.id;
                  const logs = reviewLogs[p.id] || [];
                  return (
                    <div
                      key={p.id}
                      className={`rounded-lg border p-3 transition ${
                        isActive
                          ? 'bg-sky-950/30 border-sky-500/60'
                          : 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="text-xs font-semibold text-white truncate">{p.name}</span>
                            {isActive && (
                              <span className="text-[9px] px-1.5 py-0.5 rounded bg-sky-500/20 text-sky-300 font-semibold">
                                ACTIVE
                              </span>
                            )}
                          </div>
                          {scope === 'all' && (
                            <div className="inline-flex items-center gap-1 text-[9.5px] text-amber-300/90 mt-0.5">
                              <UserIcon className="w-2.5 h-2.5 shrink-0" />
                              <span className="truncate">
                                {p.owner_user_id ? `${p.owner_name || p.owner_email} (${p.owner_email})` : 'Unassigned / Legacy'}
                              </span>
                            </div>
                          )}
                          <div className="text-[10px] text-slate-400 mt-0.5 font-mono">
                            {p.primary_code}/{p.load_code} · D/C {p.max_dc.toFixed(3)} · {p.total_steel_mt.toFixed(2)} MT
                          </div>
                          <div className="text-[10px] text-slate-500 mt-0.5">Updated {fmtDate(p.updated_at)}</div>
                        </div>
                        <span className={`shrink-0 text-[10px] font-semibold px-1.5 py-0.5 rounded ${statusStyle(p.status)}`}>
                          {p.status}
                        </span>
                      </div>

                      <div className="flex items-center gap-1.5 mt-2.5 pt-2 border-t border-slate-800/80">
                        <button
                          onClick={() => void handleLoad(p)}
                          disabled={isBusy}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/40 text-sky-300 text-[11px] font-medium disabled:opacity-40"
                        >
                          <FolderOpen className="w-3 h-3" /> {isActive ? 'Reload' : 'Open'}
                        </button>
                        <button
                          onClick={() => void toggleReview(p.id)}
                          disabled={isBusy}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-[11px] disabled:opacity-40"
                        >
                          <ClipboardCheck className="w-3 h-3 text-emerald-400" /> Review
                        </button>
                        <button
                          onClick={() => void openEditDetails(p.id)}
                          disabled={isBusy}
                          title="Edit project details"
                          aria-label={`Edit details for ${p.name}`}
                          className="p-1 rounded bg-slate-800/80 hover:bg-slate-700 hover:text-sky-300 border border-slate-700 text-slate-300 disabled:opacity-40"
                        >
                          <Pencil className="w-3 h-3" />
                        </button>
                        <button
                          onClick={() => void duplicateSavedProject(p.id)}
                          disabled={isBusy || saving}
                          title="Duplicate project"
                          className="p-1 rounded bg-slate-800/80 hover:bg-slate-700 border border-slate-700 text-slate-300 disabled:opacity-40"
                        >
                          <Copy className="w-3 h-3" />
                        </button>
                        <div className="flex-1" />
                        {confirmDeleteId === p.id ? (
                          <div className="flex items-center gap-1">
                            <button
                              onClick={() => void handleDelete(p.id)}
                              disabled={isBusy}
                              className="px-2 py-1 rounded bg-red-600 hover:bg-red-500 text-white text-[10px] font-semibold disabled:opacity-40"
                            >
                              Confirm
                            </button>
                            <button
                              onClick={() => setConfirmDeleteId(null)}
                              className="px-1.5 py-1 rounded bg-slate-800 text-slate-300 text-[10px]"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <button
                            onClick={() => setConfirmDeleteId(p.id)}
                            disabled={isBusy}
                            title="Delete project"
                            className="p-1 rounded bg-slate-800/80 hover:bg-red-950/70 hover:text-red-300 border border-slate-700 text-slate-400 disabled:opacity-40"
                          >
                            <Trash2 className="w-3 h-3" />
                          </button>
                        )}
                      </div>

                      {pendingLoadId === p.id && (
                        <div className="mt-2 pt-2 border-t border-amber-700/50 bg-amber-950/40 rounded p-2 space-y-1.5 text-[10px]">
                          <div className="text-amber-200">You have unsaved edits on the active project.</div>
                          <div className="flex items-center gap-1.5">
                            <button
                              onClick={() => void handleSaveAndLoad(p)}
                              disabled={isBusy || saving}
                              className="flex-1 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                            >
                              Save &amp; Open
                            </button>
                            <button
                              onClick={() => void handleLoad(p, true)}
                              disabled={isBusy}
                              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
                            >
                              Discard
                            </button>
                            <button
                              onClick={() => setPendingLoadId(null)}
                              className="px-2 py-1 rounded bg-slate-900 text-slate-400"
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      )}

                      {reviewOpenId === p.id && (
                        <div className="mt-2.5 pt-2.5 border-t border-slate-800 space-y-2">
                          <input
                            type="text"
                            value={reviewNote}
                            onChange={(e) => setReviewNote(e.target.value)}
                            placeholder="Add review note (optional)..."
                            className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-[11px] text-slate-100 focus:outline-none focus:border-sky-500"
                          />
                          <div className="flex items-center gap-1.5">
                            <button
                              onClick={() => void handleReview(p.id, 'APPROVED')}
                              disabled={isBusy}
                              className="flex-1 inline-flex items-center justify-center gap-1 px-2 py-1 rounded bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 text-[11px] font-semibold disabled:opacity-40"
                            >
                              <CheckCircle2 className="w-3 h-3" /> Approve
                            </button>
                            <button
                              onClick={() => void handleReview(p.id, 'REVISE')}
                              disabled={isBusy}
                              className="flex-1 inline-flex items-center justify-center gap-1 px-2 py-1 rounded bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-300 text-[11px] font-semibold disabled:opacity-40"
                            >
                              <XCircle className="w-3 h-3" /> Request Revision
                            </button>
                          </div>
                          {logs.length > 0 && (
                            <div className="space-y-1 max-h-36 overflow-y-auto pt-1">
                              <div className="flex items-center gap-1 text-[9px] uppercase tracking-wider text-slate-500 font-semibold">
                                <History className="w-2.5 h-2.5" /> Approval History
                              </div>
                              {logs.map((l) => (
                                <div key={l.id} className="bg-slate-900/80 border border-slate-800 rounded px-2 py-1 text-[10px]">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className={l.action === 'APPROVED' ? 'text-emerald-300 font-semibold' : 'text-amber-300 font-semibold'}>
                                      {l.action}
                                    </span>
                                    <span className="text-slate-500">{l.reviewer_name}</span>
                                  </div>
                                  {l.note && <div className="text-slate-300 mt-0.5">{l.note}</div>}
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
            )}
          </>
        )}
      </aside>
    </div>
  );
};
