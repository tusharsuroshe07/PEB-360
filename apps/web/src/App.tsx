import React, { useEffect, useRef, useState } from 'react';
import {
  Box,
  CheckCircle2,
  ChevronDown,
  Cpu,
  Database,
  Download,
  FileCode2,
  FilePlus2,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  Grid3x3,
  LogOut,
  Play,
  Receipt,
  Redo2,
  Save,
  Sparkles,
  Undo2,
  Upload,
  User as UserIcon,
  XCircle,
} from 'lucide-react';
import { downloadExport, downloadQuotePdfApi, importStaadApi } from './api';
import { AccountModal } from './components/AccountModal';
import { AuthPage } from './components/AuthPage';
import { InspectorPanel } from './components/InspectorPanel';
import { ProjectsDrawer } from './components/ProjectsDrawer';
import { Sidebar } from './components/Sidebar';
import { Viewport3D } from './components/Viewport3D';
import { useAppStore } from './store';

export default function App() {
  const {
    user,
    authChecked,
    checkAuth,
    logout,
    projects,
    currentProjectId,
    isDirty,
    viewResetCounter,
    saveCurrentProject,
    saving,
    toast,
    model,
    result,
    loading,
    optimizing,
    error,
    runAnalyze,
    runOptimize,
    loadProjectModel,
    undoModel,
    redoModel,
    historyPast,
    historyFuture,
  } = useAppStore();
  const [exportMsg, setExportMsg] = useState<string | null>(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [projectsOpen, setProjectsOpen] = useState(false);
  const [projectsMode, setProjectsMode] = useState<'list' | 'create' | 'edit'>('list');
  const [editProjectId, setEditProjectId] = useState<number | null>(null);
  const [accountOpen, setAccountOpen] = useState(false);
  const [unitSys, setUnitSys] = useState<'SI' | 'US'>('SI');
  const fileInputRef = useRef<HTMLInputElement>(null);
  const staadInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    void checkAuth();
  }, [checkAuth]);

  useEffect(() => {
    setUnitSys('SI');
    setExportOpen(false);
    setExportMsg(null);
  }, [viewResetCounter]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key.toLowerCase() === 'z' && !e.shiftKey) {
        e.preventDefault();
        undoModel();
      } else if (e.key.toLowerCase() === 'y' || (e.key.toLowerCase() === 'z' && e.shiftKey)) {
        e.preventDefault();
        redoModel();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [undoModel, redoModel]);

  const handleSaveJson = () => {
    if (!model) return;
    const blob = new Blob([JSON.stringify(model, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${model.meta.name.replace(/[^a-zA-Z0-9_-]+/g, '_')}.peb.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleLoadJson = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result));
        void loadProjectModel(parsed);
      } catch {
        setExportMsg('Invalid .json project file');
      }
    };
    reader.readAsText(file);
    e.target.value = '';
  };

  const handleLoadStaad = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      setExportMsg('Importing STAAD .std...');
      try {
        const res = await importStaadApi(String(reader.result));
        await loadProjectModel(res.model);
        setExportMsg(`Imported ${res.summary.span_m}×${res.summary.length_m}m (${res.summary.frames_detected} frames)`);
        setTimeout(() => setExportMsg(null), 4000);
      } catch (err) {
        setExportMsg(err instanceof Error ? err.message : 'Invalid STAAD .std file');
      }
    };
    reader.readAsText(file);
    e.target.value = '';
  };

  const handleExport = async (kind: 'bom?fmt=xlsx' | 'dxf' | 'report' | 'staad' | 'ifc' | 'anchor-plan-dxf' | 'framing-plan-dxf' | 'shop-tickets-dxf' | 'nc1', fallback: string) => {
    if (!model) return;
    setExportOpen(false);
    setExportMsg(`Generating ${fallback}...`);
    try {
      await downloadExport(kind, model, fallback);
      setExportMsg(null);
    } catch (e) {
      setExportMsg(e instanceof Error ? e.message : 'Export failed');
    }
  };

  const handleQuotePdf = async () => {
    if (!model) return;
    setExportOpen(false);
    setExportMsg('Building Quotation PDF...');
    try {
      const cap = (window as unknown as Record<string, (() => string) | undefined>).__PEB_CAPTURE_3D__;
      const snap = cap ? cap() : null;
      await downloadQuotePdfApi(model, snap);
      setExportMsg(null);
    } catch (e) {
      setExportMsg(e instanceof Error ? e.message : 'Quote PDF failed');
    }
  };

  if (!authChecked) {
    return (
      <div className="h-screen w-screen bg-slate-950 text-slate-300 flex flex-col items-center justify-center gap-3">
        <div className="px-3 h-9 rounded-lg bg-gradient-to-br from-sky-500 to-blue-700 flex items-center justify-center font-black text-xs text-white shadow">
          P 360
        </div>
        <div className="text-xs text-slate-400">Checking session...</div>
      </div>
    );
  }

  if (!user) {
    return <AuthPage />;
  }

  return (
    <div className="h-screen w-screen flex flex-col bg-slate-950 text-slate-100">
      {/* Top Command Bar */}
      <header className="h-12 shrink-0 bg-slate-900 border-b border-slate-800 px-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex items-center gap-2 shrink-0">
            <div className="px-2 h-7 rounded bg-gradient-to-br from-sky-500 to-blue-700 flex items-center justify-center font-black text-[10px] tracking-tight text-white shadow whitespace-nowrap">
              P 360
            </div>
            <div>
              <div className="text-xs font-bold leading-none tracking-wide text-white">PEB 360</div>
              <div className="text-[10px] text-slate-400 leading-tight truncate max-w-[155px] xl:max-w-[220px]">
                {result ? result.code_pack : '11 Design Codes · 3D Workbench'}
              </div>
            </div>
          </div>

          {result && (
            <div className="hidden xl:flex items-center gap-3 pl-2 border-l border-slate-700 text-[11px] whitespace-nowrap">
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded font-semibold ${
                  result.status === 'PASS'
                    ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                    : 'bg-red-500/15 text-red-400 border border-red-500/30'
                }`}
              >
                {result.status === 'PASS' ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
                {result.status}
              </span>
              <span className="text-slate-400">
                D/C: <b className="text-slate-100 font-mono">{result.max_strength_ratio.toFixed(3)}</b>
              </span>
              <span className="text-slate-400">
                Frame: <b className="text-slate-100 font-mono">
                  {unitSys === 'SI'
                    ? `${result.bom.frame_weight_kg.toFixed(0)} kg`
                    : `${(result.bom.frame_weight_kg * 0.00220462).toFixed(2)} kip`}
                </b>
              </span>
              <span className="text-slate-400">
                Total Steel: <b className="text-sky-300 font-mono">
                  {unitSys === 'SI'
                    ? `${((result.full_bom?.total_steel_kg ?? result.bom.total_primary_weight_kg) / 1000).toFixed(2)} MT`
                    : `${(((result.full_bom?.total_steel_kg ?? result.bom.total_primary_weight_kg) * 2.20462) / 2000).toFixed(2)} US ton`}
                </b>
              </span>
              <span className="text-slate-400">
                Rate: <b className="text-amber-300 font-mono">
                  {unitSys === 'SI'
                    ? `${(result.full_bom?.overall_steel_rate_kg_m2 ?? result.bom.kg_per_m2_plan).toFixed(1)} kg/m²`
                    : `${((result.full_bom?.overall_steel_rate_kg_m2 ?? result.bom.kg_per_m2_plan) * 0.204816).toFixed(2)} psf`}
                </b>
              </span>
              <button
                onClick={() => setUnitSys((u) => (u === 'SI' ? 'US' : 'SI'))}
                title="Toggle Display Units (SI Metric ↔ US Imperial)"
                className="px-1.5 py-0.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 font-mono text-[10px] text-sky-300"
              >
                {unitSys}
              </button>
            </div>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {(toast || exportMsg) && <span className="text-[11px] text-emerald-300 mr-1">{toast || exportMsg}</span>}

          <button
            onClick={undoModel}
            disabled={historyPast.length === 0}
            title="Undo (Ctrl+Z)"
            className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 disabled:opacity-30"
          >
            <Undo2 className="w-3.5 h-3.5 text-slate-300" />
          </button>
          <button
            onClick={redoModel}
            disabled={historyFuture.length === 0}
            title="Redo (Ctrl+Y)"
            className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 disabled:opacity-30"
          >
            <Redo2 className="w-3.5 h-3.5 text-slate-300" />
          </button>

          <button
            onClick={runAnalyze}
            disabled={loading || optimizing || !model}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-sky-500 hover:bg-sky-400 disabled:opacity-50 text-slate-950 font-semibold text-xs transition"
          >
            <Play className="w-3.5 h-3.5" /> {loading ? 'Solving...' : 'Analyze'}
          </button>

          <button
            onClick={runOptimize}
            disabled={loading || optimizing || !model}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-semibold text-xs transition"
          >
            <Sparkles className="w-3.5 h-3.5" /> {optimizing ? 'Optimizing...' : 'Optimize'}
          </button>

          <button
            onClick={() => {
              setProjectsMode('create');
              setProjectsOpen(true);
            }}
            disabled={loading || optimizing || !model}
            title="Create New Project"
            className="inline-flex items-center gap-1 px-2 py-1.5 rounded bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/40 text-[11px] font-medium text-sky-300 disabled:opacity-40"
          >
            <FilePlus2 className="w-3.5 h-3.5" />
            <span className="hidden lg:inline">New</span>
          </button>

          <button
            onClick={() => void saveCurrentProject()}
            disabled={saving || !model}
            title={isDirty ? 'Unsaved changes — click to save' : 'Save Project Revision'}
            className={`inline-flex items-center gap-1 px-2 py-1.5 rounded border text-[11px] disabled:opacity-40 ${
              isDirty
                ? 'bg-amber-500/15 hover:bg-amber-500/25 border-amber-500/50 text-amber-200'
                : 'bg-slate-800 hover:bg-slate-700 border-slate-700 text-slate-200'
            }`}
          >
            <Save className={`w-3.5 h-3.5 ${isDirty ? 'text-amber-400' : 'text-sky-400'}`} />
            {saving ? '...' : isDirty ? 'Save*' : 'Save'}
          </button>

          <button
            onClick={() => {
              setProjectsMode('list');
              setProjectsOpen(true);
            }}
            title="Open My Saved Projects & Review History"
            className="inline-flex items-center gap-1 px-2 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-[11px] text-slate-200"
          >
            <Database className="w-3.5 h-3.5 text-cyan-400" />
            <span className="hidden lg:inline">Projects</span>
            {projects.length > 0 && (
              <span className="px-1 rounded bg-sky-500/20 text-sky-300 font-mono text-[10px]">
                {projects.length}
              </span>
            )}
          </button>

          <div className="h-5 w-px bg-slate-700 mx-0.5" />

          <div className="relative">
            <button
              onClick={() => setExportOpen((o) => !o)}
              disabled={!result}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[11px] font-medium text-sky-300 disabled:opacity-40"
              title="Export Drawings, Reports, BIM, STAAD & CNC Files"
            >
              <Download className="w-3.5 h-3.5" /> Export <ChevronDown className="w-3 h-3" />
            </button>
            {exportOpen && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setExportOpen(false)} />
                <div className="absolute right-0 mt-1.5 w-60 bg-slate-900 border border-slate-700 rounded-lg shadow-2xl z-50 py-1.5 text-[11px]">
                  <div className="px-3 py-1 text-[9px] font-semibold uppercase tracking-wider text-slate-500">Drawings (CAD)</div>
                  <button onClick={() => handleExport('dxf', 'frame.dxf')} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <Download className="w-3.5 h-3.5 text-sky-400" /> 4-View GA Frame (.dxf)
                  </button>
                  <button onClick={() => handleExport('anchor-plan-dxf', 'anchor_plan.dxf')} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <Grid3x3 className="w-3.5 h-3.5 text-teal-400" /> Anchor-Bolt Setting Plan (.dxf)
                  </button>
                  <button onClick={() => handleExport('framing-plan-dxf', 'roof_framing_plan.dxf')} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <Grid3x3 className="w-3.5 h-3.5 text-sky-300" /> Roof Framing &amp; Purlin Plan (.dxf)
                  </button>
                  <button onClick={() => handleExport('shop-tickets-dxf', 'shop_tickets.dxf')} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <FileText className="w-3.5 h-3.5 text-emerald-300" /> Shop Piece Tickets (.dxf)
                  </button>
                  <div className="border-t border-slate-800 my-1" />
                  <div className="px-3 py-1 text-[9px] font-semibold uppercase tracking-wider text-slate-500">Reports &amp; Cost</div>
                  <button onClick={() => handleExport('bom?fmt=xlsx', 'bom.xlsx')} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" /> Full Building BOM (.xlsx)
                  </button>
                  <button onClick={() => handleExport('report', 'report.pdf')} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <FileText className="w-3.5 h-3.5 text-amber-400" /> Engineering Calc Report (.pdf)
                  </button>
                  <button onClick={() => void handleQuotePdf()} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <Receipt className="w-3.5 h-3.5 text-cyan-400" /> Client Quotation + 3D (.pdf)
                  </button>
                  <div className="border-t border-slate-800 my-1" />
                  <div className="px-3 py-1 text-[9px] font-semibold uppercase tracking-wider text-slate-500">BIM / FEA / CNC</div>
                  <button onClick={() => handleExport('staad', 'model.std')} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <FileCode2 className="w-3.5 h-3.5 text-violet-400" /> STAAD.Pro Model (.std)
                  </button>
                  <button onClick={() => handleExport('ifc', 'model.ifc')} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <Box className="w-3.5 h-3.5 text-indigo-400" /> IFC 4 BIM Model (.ifc)
                  </button>
                  <button onClick={() => handleExport('nc1', 'cnc_dstv.zip')} className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-slate-800 text-slate-200 text-left">
                    <Cpu className="w-3.5 h-3.5 text-rose-400" /> DSTV CNC Plates (.nc1 .zip)
                  </button>
                </div>
              </>
            )}
          </div>

          <input ref={staadInputRef} type="file" accept=".std,.txt" onChange={handleLoadStaad} className="hidden" />
          <button
            onClick={() => staadInputRef.current?.click()}
            title="Import STAAD.Pro (.std) file directly into 3D workbench"
            className="inline-flex items-center gap-1 px-2 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-[11px] text-violet-300"
          >
            <Upload className="w-3.5 h-3.5" /> .std
          </button>

          <input ref={fileInputRef} type="file" accept=".json" onChange={handleLoadJson} className="hidden" />
          <button onClick={handleSaveJson} disabled={!model} title="Export JSON" className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 disabled:opacity-40">
            <Save className="w-3.5 h-3.5 text-slate-300" />
          </button>
          <button onClick={() => fileInputRef.current?.click()} title="Import JSON" className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700">
            <FolderOpen className="w-3.5 h-3.5 text-slate-300" />
          </button>

          <div className="h-5 w-px bg-slate-700 mx-0.5" />

          <button
            onClick={() => setAccountOpen(true)}
            className="hidden md:inline-flex items-center gap-1.5 px-2 py-1 rounded bg-slate-800/80 hover:bg-slate-700 border border-slate-700 text-[11px] text-slate-200 max-w-[140px] transition"
            title={`Account settings (${user.email})`}
          >
            <UserIcon className="w-3.5 h-3.5 text-sky-400 shrink-0" />
            <span className="truncate">{user.full_name || user.email}</span>
          </button>
          <button
            onClick={() => void logout()}
            title={`Sign out (${user.email})`}
            className="inline-flex items-center gap-1 px-2 py-1.5 rounded bg-slate-800 hover:bg-red-950/70 hover:border-red-700/70 hover:text-red-200 border border-slate-700 text-[11px] text-slate-300 transition"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="hidden lg:inline">Logout</span>
          </button>
        </div>
      </header>

      {error && (
        <div className="bg-red-950/80 border-b border-red-800 px-4 py-1.5 text-xs text-red-200 flex items-center justify-between">
          <span>Error: {error}</span>
        </div>
      )}

      {/* Main Split Layout — key={viewResetCounter} resets all individual sub-views & cached tab results on project switch */}
      <div className="flex-1 flex overflow-hidden">
        <Sidebar
          key={`sb-${viewResetCounter}`}
          onEditProjectDetails={() => {
            setEditProjectId(currentProjectId);
            setProjectsMode('edit');
            setProjectsOpen(true);
          }}
        />
        <main className="flex-1 flex flex-col overflow-hidden">
          <Viewport3D />
          <InspectorPanel key={`ip-${viewResetCounter}`} />
        </main>
      </div>

      <ProjectsDrawer
        open={projectsOpen}
        initialMode={projectsMode}
        initialEditProjectId={editProjectId}
        onClose={() => setProjectsOpen(false)}
      />
      <AccountModal open={accountOpen} onClose={() => setAccountOpen(false)} />
    </div>
  );
}
