import React, { useEffect, useState } from 'react';
import { Layers, Pencil, Ruler, Wind } from 'lucide-react';
import { useAppStore } from '../store';
import type { ColdFormedCodeId, EnclosureClass, LoadCodeId, PrimaryCodeId, SoilType, TaperedISection } from '../types';

interface CityRow {
  city: string;
  state: string;
  vb_mps: number;
  seismic_zone: 'II' | 'III' | 'IV' | 'V';
  notes: string;
}

interface RegionalCityRow {
  code: string;
  city: string;
  region: string;
  vb_mps: number;
  seismic_zone: string;
  zone_factor_z: number;
  notes: string;
}

interface EC3AnnexRow {
  id: 'EU' | 'UK' | 'DE';
  label: string;
  gamma_m0: number;
  gamma_m1: number;
  gamma_m2: number;
  reference: string;
}

const NumField: React.FC<{
  label: string;
  value: number;
  step?: number;
  min?: number;
  max?: number;
  unit?: string;
  onChange: (v: number) => void;
}> = ({ label, value, step = 1, min, max, unit, onChange }) => (
  <label className="flex flex-col gap-0.5 text-[11px]">
    <span className="text-slate-400 flex justify-between">
      <span>{label}</span>
      {unit && <span className="text-slate-500">{unit}</span>}
    </span>
    <input
      type="number"
      value={value}
      step={step}
      min={min}
      max={max}
      onChange={(e) => {
        const parsed = parseFloat(e.target.value);
        if (!Number.isNaN(parsed)) onChange(parsed);
      }}
      className="bg-slate-800/90 border border-slate-700 rounded px-2 py-1 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
    />
  </label>
);

const SectionEditor: React.FC<{
  title: string;
  sec: TaperedISection;
  onChange: (next: TaperedISection) => void;
}> = ({ title, sec, onChange }) => (
  <div className="bg-slate-900/70 border border-slate-800 rounded-md p-2.5 space-y-2">
    <div className="text-[11px] font-semibold text-sky-300 uppercase tracking-wide">{title}</div>
    <div className="grid grid-cols-2 gap-2">
      <NumField label="d_start" unit="mm" value={sec.d_start_mm} step={25} min={100} onChange={(v) => onChange({ ...sec, d_start_mm: v })} />
      <NumField label="d_end" unit="mm" value={sec.d_end_mm} step={25} min={100} onChange={(v) => onChange({ ...sec, d_end_mm: v })} />
      <NumField label="Web tw" unit="mm" value={sec.tw_mm} step={1} min={4} onChange={(v) => onChange({ ...sec, tw_mm: v })} />
      <NumField label="Flange bf" unit="mm" value={sec.bf_top_mm} step={25} min={100} onChange={(v) => onChange({ ...sec, bf_top_mm: v, bf_bot_mm: v })} />
      <NumField label="Flange tf" unit="mm" value={sec.tf_top_mm} step={2} min={5} onChange={(v) => onChange({ ...sec, tf_top_mm: v, tf_bot_mm: v })} />
    </div>
  </div>
);

export const Sidebar: React.FC<{ onEditProjectDetails?: () => void }> = ({ onEditProjectDetails }) => {
  const {
    presets,
    activePresetId,
    selectPreset,
    projects,
    currentProjectId,
    isDirty,
    loadSavedProject,
    saveCurrentProject,
    model,
    updateModel,
  } = useAppStore();
  const [tab, setTab] = useState<'geometry' | 'sections' | 'loads'>('geometry');
  const [cities, setCities] = useState<CityRow[]>([]);
  const [nscpCities, setNscpCities] = useState<RegionalCityRow[]>([]);
  const [bnbcCities, setBnbcCities] = useState<RegionalCityRow[]>([]);
  const [ec3Annexes, setEc3Annexes] = useState<EC3AnnexRow[]>([]);
  const [pendingSwitchId, setPendingSwitchId] = useState<number | null>(null);

  useEffect(() => {
    fetch('/api/v1/india-cities')
      .then((r) => (r.ok ? r.json() : []))
      .then((data) => setCities(Array.isArray(data) ? data : []))
      .catch(() => {});
    fetch('/api/v1/regional-presets')
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data) return;
        setNscpCities(Array.isArray(data.nscp_cities) ? data.nscp_cities : []);
        setBnbcCities(Array.isArray(data.bnbc_cities) ? data.bnbc_cities : []);
        setEc3Annexes(Array.isArray(data.ec3_annexes) ? data.ec3_annexes : []);
      })
      .catch(() => {});
  }, []);

  if (!model) {
    return <aside className="w-72 bg-slate-900 border-r border-slate-800 p-4 text-xs text-slate-400">Loading model...</aside>;
  }

  const g = model.geometry;
  const bayCount = g.bay_spacings_mm.length;
  const typBayM = g.bay_spacings_mm[0] / 1000;
  const totalLenM = g.bay_spacings_mm.reduce((acc, b) => acc + b, 0) / 1000;

  const STEEL_GRADES = [
    { name: 'E250', fy: 250, fu: 410 },
    { name: 'E350', fy: 350, fu: 490 },
    { name: 'E410', fy: 410, fu: 540 },
    { name: 'A572 Gr50', fy: 345, fu: 450 },
    { name: 'S355', fy: 355, fu: 510 },
  ];

  return (
    <aside className="w-72 shrink-0 bg-slate-900 border-r border-slate-800 flex flex-col overflow-hidden">
      {/* Saved Projects Switcher & Design Code selectors */}
      <div className="p-3 border-b border-slate-800 space-y-2">
        {projects.length > 0 && (
          <div className="space-y-1">
            <div className="flex items-center justify-between gap-1 text-[10px] font-semibold uppercase tracking-wider text-sky-400">
              <span>My Saved Projects ({projects.length})</span>
              <div className="flex items-center gap-1.5">
                {isDirty && <span className="text-amber-300 font-normal normal-case">• Unsaved</span>}
                {onEditProjectDetails && (
                  <button
                    type="button"
                    onClick={onEditProjectDetails}
                    title="Edit project details (name, client, location, engineer)"
                    className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-medium normal-case text-[9.5px]"
                  >
                    <Pencil className="w-2.5 h-2.5 text-sky-400" /> Edit
                  </button>
                )}
              </div>
            </div>
            <select
              value={currentProjectId ?? ''}
              onChange={(e) => {
                const id = Number(e.target.value);
                if (!id || id === currentProjectId) return;
                if (isDirty) {
                  setPendingSwitchId(id);
                } else {
                  void loadSavedProject(id);
                }
              }}
              className="w-full bg-slate-950 border border-sky-500/40 rounded px-2 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-400"
            >
              {currentProjectId === null && (
                <option value="">(Unsaved Draft / Preset)</option>
              )}
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.status})
                </option>
              ))}
            </select>
            {pendingSwitchId !== null && (
              <div className="bg-amber-950/50 border border-amber-700/70 rounded p-2 space-y-1.5 text-[10px]">
                <div className="text-amber-200">Save changes to current file before switching?</div>
                <div className="flex items-center gap-1">
                  <button
                    onClick={async () => {
                      const target = pendingSwitchId;
                      setPendingSwitchId(null);
                      await saveCurrentProject();
                      await loadSavedProject(target);
                    }}
                    className="flex-1 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                  >
                    Save &amp; Switch
                  </button>
                  <button
                    onClick={() => {
                      const target = pendingSwitchId;
                      setPendingSwitchId(null);
                      void loadSavedProject(target);
                    }}
                    className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
                  >
                    Discard
                  </button>
                  <button
                    onClick={() => setPendingSwitchId(null)}
                    className="px-1.5 py-1 rounded bg-slate-900 text-slate-400"
                  >
                    ✕
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        <div className="space-y-1">
          <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            <span>Building Preset</span>
            {projects.length === 0 && onEditProjectDetails && (
              <button
                type="button"
                onClick={onEditProjectDetails}
                title="Edit project details (name, client, location, engineer)"
                className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-medium normal-case text-[9.5px]"
              >
                <Pencil className="w-2.5 h-2.5 text-sky-400" /> Edit Details
              </button>
            )}
          </div>
          <select
            value={activePresetId}
            onChange={(e) => selectPreset(e.target.value)}
            className="w-full bg-slate-800 border border-slate-700 rounded px-2 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
          >
            {Object.entries(presets).map(([id, p]) => (
              <option key={id} value={id}>
                {p.meta.name}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-1.5 text-[10px]">
          <label className="flex flex-col gap-0.5">
            <span className="text-slate-400">Primary Steel</span>
            <select
              value={model.meta.primary_code}
              onChange={(e) =>
                updateModel((m) => ({ ...m, meta: { ...m.meta, primary_code: e.target.value as PrimaryCodeId } }))
              }
              className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1 text-[11px] text-sky-300"
            >
              <option value="IS800">IS 800 (LSM)</option>
              <option value="AISC">AISC 360 (LRFD)</option>
              <option value="EC3">EC3 (EN 1993)</option>
              <option value="3ECP">3ECP (ASD)</option>
              <option value="NSCP">NSCP 2015</option>
              <option value="BNBC">BNBC 2020</option>
            </select>
          </label>
          <label className="flex flex-col gap-0.5">
            <span className="text-slate-400">Loads / Combos</span>
            <select
              value={model.meta.load_code}
              onChange={(e) =>
                updateModel((m) => ({ ...m, meta: { ...m.meta, load_code: e.target.value as LoadCodeId } }))
              }
              className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1 text-[11px] text-amber-300"
            >
              <option value="IS800">IS 875 / 1893</option>
              <option value="ASCE7">ASCE 7-22</option>
              <option value="IBC">IBC 2024</option>
              <option value="EC3">EN 1990/1991</option>
              <option value="3ECP">3ECP / ECP201</option>
              <option value="NSCP">NSCP Sec. 207</option>
              <option value="BNBC">BNBC Part 6</option>
            </select>
          </label>
          <label className="flex flex-col gap-0.5">
            <span className="text-slate-400">Cold-Formed</span>
            <select
              value={model.meta.cold_formed_code}
              onChange={(e) =>
                updateModel((m) => ({ ...m, meta: { ...m.meta, cold_formed_code: e.target.value as ColdFormedCodeId } }))
              }
              className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1 text-[11px] text-emerald-300"
            >
              <option value="IS801">IS 801 (WSM)</option>
              <option value="AISI">AISI S100 (LRFD)</option>
            </select>
          </label>
          <label className="flex flex-col gap-0.5">
            <span className="text-slate-400">Open-Web Joist</span>
            <select
              value={model.meta.joist_code}
              disabled
              className="bg-slate-800/60 border border-slate-700 rounded px-1.5 py-1 text-[11px] text-purple-300"
            >
              <option value="SJI">SJI K/LH</option>
            </select>
          </label>
        </div>

        {model.meta.primary_code === 'EC3' && (
          <label className="flex flex-col gap-0.5 text-[10px]">
            <span className="text-slate-400">EC3 National Annex (γM0 / γM1 / γM2)</span>
            <select
              value={model.meta.ec3_national_annex ?? 'EU'}
              onChange={(e) =>
                updateModel((m) => ({
                  ...m,
                  meta: { ...m.meta, ec3_national_annex: e.target.value as 'EU' | 'UK' | 'DE' },
                }))
              }
              className="bg-slate-800 border border-sky-500/40 rounded px-1.5 py-1 text-[11px] text-sky-200"
            >
              {(ec3Annexes.length > 0
                ? ec3Annexes
                : [
                    { id: 'EU', label: 'EU Recommended (EN 1993-1-1)', gamma_m0: 1.0, gamma_m1: 1.0, gamma_m2: 1.25 },
                    { id: 'UK', label: 'UK (BS EN 1993-1-1 NA)', gamma_m0: 1.0, gamma_m1: 1.0, gamma_m2: 1.1 },
                    { id: 'DE', label: 'Germany (DIN EN 1993-1-1 NA)', gamma_m0: 1.0, gamma_m1: 1.1, gamma_m2: 1.25 },
                  ]
              ).map((na) => (
                <option key={na.id} value={na.id}>
                  {na.label} ({na.gamma_m0.toFixed(2)}/{na.gamma_m1.toFixed(2)}/{na.gamma_m2.toFixed(2)})
                </option>
              ))}
            </select>
          </label>
        )}

        {(model.meta.load_code === 'NSCP' || model.meta.load_code === 'BNBC') && (
          <label className="flex flex-col gap-0.5 text-[10px]">
            <span className="text-slate-400">
              {model.meta.load_code === 'NSCP'
                ? 'Philippines City (NSCP 2015 Wind/Seismic)'
                : 'Bangladesh City (BNBC 2020 Wind/Seismic)'}
            </span>
            <select
              value={model.meta.regional_city ?? ''}
              onChange={(e) => {
                const cityList = model.meta.load_code === 'NSCP' ? nscpCities : bnbcCities;
                const chosen = cityList.find((c) => c.city === e.target.value);
                if (!chosen) return;
                updateModel((m) => ({
                  ...m,
                  meta: {
                    ...m.meta,
                    regional_city: chosen.city,
                    location: `${chosen.city}, ${m.meta.load_code === 'NSCP' ? 'Philippines' : 'Bangladesh'}`,
                  },
                  loads: {
                    ...m.loads,
                    wind: { ...m.loads.wind, basic_wind_speed_mps: chosen.vb_mps },
                  },
                }));
              }}
              className="bg-slate-800 border border-amber-500/40 rounded px-1.5 py-1 text-[11px] text-amber-200"
            >
              <option value="">Select city preset...</option>
              {(model.meta.load_code === 'NSCP' ? nscpCities : bnbcCities).map((c) => (
                <option key={c.city} value={c.city}>
                  {c.city} — {c.vb_mps} m/s · Zone {c.seismic_zone} (Z={c.zone_factor_z})
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      {/* Category tabs */}
      <div className="grid grid-cols-3 border-b border-slate-800 text-[11px] font-medium">
        <button
          onClick={() => setTab('geometry')}
          className={`py-2 flex items-center justify-center gap-1 border-b-2 transition ${
            tab === 'geometry' ? 'border-sky-500 text-sky-300 bg-slate-800/40' : 'border-transparent text-slate-400 hover:text-slate-200'
          }`}
        >
          <Ruler className="w-3.5 h-3.5" /> Geometry
        </button>
        <button
          onClick={() => setTab('sections')}
          className={`py-2 flex items-center justify-center gap-1 border-b-2 transition ${
            tab === 'sections' ? 'border-sky-500 text-sky-300 bg-slate-800/40' : 'border-transparent text-slate-400 hover:text-slate-200'
          }`}
        >
          <Layers className="w-3.5 h-3.5" /> Sections
        </button>
        <button
          onClick={() => setTab('loads')}
          className={`py-2 flex items-center justify-center gap-1 border-b-2 transition ${
            tab === 'loads' ? 'border-sky-500 text-sky-300 bg-slate-800/40' : 'border-transparent text-slate-400 hover:text-slate-200'
          }`}
        >
          <Wind className="w-3.5 h-3.5" /> IS Loads
        </button>
      </div>

      {/* Tab Body */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {tab === 'geometry' && (
          <>
            <label className="flex flex-col gap-0.5 text-[11px]">
              <span className="text-slate-400">Custom Project Name</span>
              <input
                type="text"
                value={model.meta.name}
                onChange={(e) => updateModel((m) => ({ ...m, meta: { ...m.meta, name: e.target.value } }))}
                className="bg-slate-800/90 border border-slate-700 rounded px-2 py-1 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
              />
            </label>

            <div className="space-y-1">
              <span className="text-[11px] text-slate-400">Building Topology</span>
              <div className="grid grid-cols-2 gap-1 bg-slate-800/70 p-0.5 rounded border border-slate-700 text-[10px]">
                {([
                  ['gable', 'Gable'],
                  ['mono_slope', 'Mono-Slope'],
                  ['lean_to', 'Lean-To'],
                  ['multi_gable', 'Multi-Gable'],
                  ['saw_tooth', 'Saw-Tooth'],
                  ['curved_arch', 'Curved Arch'],
                ] as const).map(([tid, tlabel]) => (
                  <button
                    key={tid}
                    type="button"
                    onClick={() => updateModel((m) => ({ ...m, geometry: { ...m.geometry, building_topology: tid } }))}
                    className={`py-1 rounded font-medium transition ${
                      (g.building_topology ?? 'gable') === tid
                        ? 'bg-sky-500 text-slate-950 font-semibold'
                        : 'text-slate-300 hover:text-white'
                    }`}
                  >
                    {tlabel}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <NumField
                label="Span"
                unit="m"
                value={g.span_mm / 1000}
                step={1}
                min={6}
                max={90}
                onChange={(v) => updateModel((m) => ({ ...m, geometry: { ...m.geometry, span_mm: v * 1000 } }))}
              />
              <NumField
                label="Slope"
                unit="deg"
                value={g.roof_slope_deg}
                step={0.5}
                min={1}
                max={30}
                onChange={(v) => updateModel((m) => ({ ...m, geometry: { ...m.geometry, roof_slope_deg: v } }))}
              />
              <NumField
                label="Eave Left"
                unit="m"
                value={g.eave_height_left_mm / 1000}
                step={0.5}
                min={3}
                max={25}
                onChange={(v) => updateModel((m) => ({ ...m, geometry: { ...m.geometry, eave_height_left_mm: v * 1000 } }))}
              />
              <NumField
                label="Eave Right"
                unit="m"
                value={g.eave_height_right_mm / 1000}
                step={0.5}
                min={3}
                max={25}
                onChange={(v) => updateModel((m) => ({ ...m, geometry: { ...m.geometry, eave_height_right_mm: v * 1000 } }))}
              />
              <NumField
                label="Bays"
                value={bayCount}
                step={1}
                min={1}
                max={20}
                onChange={(v) => {
                  const n = Math.max(1, Math.round(v));
                  updateModel((m) => ({
                    ...m,
                    geometry: { ...m.geometry, bay_spacings_mm: Array(n).fill(m.geometry.bay_spacings_mm[0]) },
                  }));
                }}
              />
              <NumField
                label="Bay Spacing"
                unit="m"
                value={typBayM}
                step={0.5}
                min={3}
                max={12}
                onChange={(v) =>
                  updateModel((m) => ({
                    ...m,
                    geometry: { ...m.geometry, bay_spacings_mm: Array(m.geometry.bay_spacings_mm.length).fill(v * 1000) },
                  }))
                }
              />
              <NumField
                label="Purlin Spacing"
                unit="mm"
                value={g.purlin_spacing_mm}
                step={100}
                min={600}
                max={3000}
                onChange={(v) => updateModel((m) => ({ ...m, geometry: { ...m.geometry, purlin_spacing_mm: v } }))}
              />
              <NumField
                label="Girt Spacing"
                unit="mm"
                value={g.girt_spacing_mm}
                step={100}
                min={600}
                max={3000}
                onChange={(v) => updateModel((m) => ({ ...m, geometry: { ...m.geometry, girt_spacing_mm: v } }))}
              />
            </div>

            <label className="flex flex-col gap-0.5 text-[11px]">
              <span className="text-slate-400">Unequal Bays (m, comma-separated)</span>
              <input
                type="text"
                value={g.bay_spacings_mm.map((b) => (b / 1000).toString()).join(', ')}
                onChange={(e) => {
                  const vals = e.target.value
                    .split(',')
                    .map((s) => parseFloat(s.trim()))
                    .filter((v) => !Number.isNaN(v) && v >= 3 && v <= 15);
                  if (vals.length > 0) {
                    updateModel((m) => ({ ...m, geometry: { ...m.geometry, bay_spacings_mm: vals.map((v) => v * 1000) } }));
                  }
                }}
                placeholder="6, 7.5, 9, 7.5, 6"
                className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs font-mono text-slate-100"
              />
            </label>

            <label className="flex flex-col gap-0.5 text-[11px]">
              <span className="text-slate-400 flex justify-between">
                <span>Ridge Offset (Asymmetric)</span>
                <span className="font-mono text-sky-300">{Math.round(g.ridge_offset_ratio * 100)}%</span>
              </span>
              <input
                type="range"
                min={0.25}
                max={0.75}
                step={0.05}
                value={g.ridge_offset_ratio}
                onChange={(e) =>
                  updateModel((m) => ({ ...m, geometry: { ...m.geometry, ridge_offset_ratio: parseFloat(e.target.value) } }))
                }
                className="accent-sky-500"
              />
            </label>

            <label className="flex flex-col gap-0.5 text-[11px]">
              <span className="text-slate-400">Interior Columns X (m, optional)</span>
              <input
                type="text"
                value={g.interior_column_positions_mm.map((x) => (x / 1000).toString()).join(', ')}
                onChange={(e) => {
                  const txt = e.target.value.trim();
                  if (!txt) {
                    updateModel((m) => ({ ...m, geometry: { ...m.geometry, interior_column_positions_mm: [] } }));
                    return;
                  }
                  const vals = txt
                    .split(',')
                    .map((s) => parseFloat(s.trim()))
                    .filter((v) => !Number.isNaN(v) && v > 1 && v < g.span_mm / 1000 - 1);
                  updateModel((m) => ({
                    ...m,
                    geometry: { ...m.geometry, interior_column_positions_mm: vals.map((v) => v * 1000) },
                  }));
                }}
                placeholder="e.g. 12 or 12, 24"
                className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs font-mono text-slate-100"
              />
            </label>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-0.5 text-[11px]">
                <span className="text-slate-400">Base Condition</span>
                <select
                  value={g.base_condition}
                  onChange={(e) =>
                    updateModel((m) => ({
                      ...m,
                      geometry: { ...m.geometry, base_condition: e.target.value as 'pinned' | 'fixed' },
                    }))
                  }
                  className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs"
                >
                  <option value="pinned">Pinned</option>
                  <option value="fixed">Fixed</option>
                </select>
              </label>

              <label className="flex flex-col gap-0.5 text-[11px]">
                <span className="text-slate-400">Steel Grade</span>
                <select
                  value={model.meta.steel_grade.name}
                  onChange={(e) => {
                    const sg = STEEL_GRADES.find((x) => x.name === e.target.value);
                    if (!sg) return;
                    updateModel((m) => ({
                      ...m,
                      meta: {
                        ...m.meta,
                        steel_grade: { ...m.meta.steel_grade, name: sg.name, fy_mpa: sg.fy, fu_mpa: sg.fu },
                      },
                    }));
                  }}
                  className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs text-sky-300"
                >
                  {STEEL_GRADES.map((sg) => (
                    <option key={sg.name} value={sg.name}>
                      {sg.name} ({sg.fy})
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <label className="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={Boolean(g.release_ridge_hinge)}
                onChange={(e) =>
                  updateModel((m) => ({
                    ...m,
                    geometry: { ...m.geometry, release_ridge_hinge: e.target.checked },
                  }))
                }
                className="accent-sky-500"
              />
              <span>3-Hinged Ridge Release (Pin at Ridge)</span>
            </label>

            <label className="flex flex-col gap-0.5 text-[11px]" title="Optional vertical soil spring stiffness at each column base (1 kN/m = 1 N/mm). Leave blank for rigid support.">
              <span className="text-slate-400">
                Soil Spring Ky (kN/m, optional)
                {g.soil_spring_ky_kn_per_m ? (
                  <span className="ml-1 text-sky-400 font-mono">Active</span>
                ) : (
                  <span className="ml-1 text-slate-500">Rigid</span>
                )}
              </span>
              <input
                type="number"
                min={100}
                max={5000000}
                step={500}
                placeholder="Rigid (e.g. 25000 for soil)"
                value={g.soil_spring_ky_kn_per_m ?? ''}
                onChange={(e) => {
                  const raw = e.target.value.trim();
                  const val = raw === '' ? null : Number(raw);
                  updateModel((m) => ({
                    ...m,
                    geometry: {
                      ...m.geometry,
                      soil_spring_ky_kn_per_m: val !== null && Number.isFinite(val) ? val : null,
                    },
                  }));
                }}
                className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs font-mono"
              />
            </label>

            <div className="bg-slate-950/60 border border-slate-800 rounded p-2.5 text-[11px] space-y-1 text-slate-400">
              <div className="flex justify-between">
                <span>Building Length:</span>
                <span className="text-slate-200">{totalLenM.toFixed(1)} m ({bayCount} bays)</span>
              </div>
              <div className="flex justify-between">
                <span>Plan Area:</span>
                <span className="text-slate-200">{(((g.span_mm / 1000) * totalLenM)).toFixed(0)} m²</span>
              </div>
              <div className="flex justify-between">
                <span>Steel Grade:</span>
                <span className="text-sky-300">{model.meta.steel_grade.name} ({model.meta.steel_grade.fy_mpa} MPa)</span>
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={model.enable_p_delta}
                onChange={(e) => updateModel((m) => ({ ...m, enable_p_delta: e.target.checked }))}
                className="rounded accent-sky-500"
              />
              Enable P-Δ Geometric Non-linearity
            </label>
          </>
        )}

        {tab === 'sections' && (
          <>
            <SectionEditor
              title="Main Column (Base → Knee)"
              sec={model.sections.column}
              onChange={(column) => updateModel((m) => ({ ...m, sections: { ...m.sections, column } }))}
            />
            <SectionEditor
              title="Rafter Haunch (Knee → Splice)"
              sec={model.sections.rafter_haunch}
              onChange={(rafter_haunch) => updateModel((m) => ({ ...m, sections: { ...m.sections, rafter_haunch } }))}
            />
            <SectionEditor
              title="Rafter Mid (Splice → Ridge)"
              sec={model.sections.rafter_mid}
              onChange={(rafter_mid) => updateModel((m) => ({ ...m, sections: { ...m.sections, rafter_mid } }))}
            />
            <NumField
              label="Haunch Length Ratio"
              value={model.sections.haunch_length_ratio}
              step={0.05}
              min={0.1}
              max={0.45}
              onChange={(v) => updateModel((m) => ({ ...m, sections: { ...m.sections, haunch_length_ratio: v } }))}
            />
          </>
        )}

        {tab === 'loads' && (
          <>
            {cities.length > 0 && (
              <div className="bg-slate-900/70 border border-slate-800 rounded-md p-2.5 space-y-1.5">
                <div className="text-[11px] font-semibold text-emerald-300 uppercase tracking-wide">
                  Indian City Auto-Fill (IS 875 / 1893)
                </div>
                <select
                  defaultValue=""
                  onChange={(e) => {
                    const hit = cities.find((c) => c.city === e.target.value);
                    if (!hit) return;
                    updateModel((m) => ({
                      ...m,
                      meta: { ...m.meta, location: `${hit.city}, ${hit.state}` },
                      loads: {
                        ...m.loads,
                        wind: { ...m.loads.wind, basic_wind_speed_vb_mps: hit.vb_mps },
                        seismic: { ...m.loads.seismic, zone: hit.seismic_zone },
                      },
                    }));
                  }}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs text-slate-100"
                >
                  <option value="">Select Indian City...</option>
                  {cities.map((c) => (
                    <option key={c.city} value={c.city}>
                      {c.city} ({c.vb_mps} m/s · Zone {c.seismic_zone})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="bg-slate-900/70 border border-slate-800 rounded-md p-2.5 space-y-2">
              <div className="text-[11px] font-semibold text-amber-300 uppercase tracking-wide">Gravity (IS 875 Pt 1 & 2)</div>
              <div className="grid grid-cols-2 gap-2">
                <NumField
                  label="Roof DL"
                  unit="kN/m²"
                  value={model.loads.dead_roof_kn_m2}
                  step={0.02}
                  min={0}
                  onChange={(v) => updateModel((m) => ({ ...m, loads: { ...m.loads, dead_roof_kn_m2: v } }))}
                />
                <NumField
                  label="Collateral"
                  unit="kN/m²"
                  value={model.loads.collateral_kn_m2}
                  step={0.05}
                  min={0}
                  onChange={(v) => updateModel((m) => ({ ...m, loads: { ...m.loads, collateral_kn_m2: v } }))}
                />
                <NumField
                  label="Roof LL"
                  unit="kN/m²"
                  value={model.loads.live_roof_kn_m2}
                  step={0.05}
                  min={0}
                  onChange={(v) => updateModel((m) => ({ ...m, loads: { ...m.loads, live_roof_kn_m2: v } }))}
                />
                <NumField
                  label="Wall DL"
                  unit="kN/m²"
                  value={model.loads.dead_wall_kn_m2}
                  step={0.02}
                  min={0}
                  onChange={(v) => updateModel((m) => ({ ...m, loads: { ...m.loads, dead_wall_kn_m2: v } }))}
                />
              </div>
            </div>

            <div className="bg-slate-900/70 border border-slate-800 rounded-md p-2.5 space-y-2">
              <div className="text-[11px] font-semibold text-sky-300 uppercase tracking-wide">Wind (IS 875 Pt 3:2015)</div>
              <div className="grid grid-cols-2 gap-2">
                <NumField
                  label="Basic Vb"
                  unit="m/s"
                  value={model.loads.wind.basic_wind_speed_vb_mps}
                  step={1}
                  min={20}
                  max={70}
                  onChange={(v) =>
                    updateModel((m) => ({ ...m, loads: { ...m.loads, wind: { ...m.loads.wind, basic_wind_speed_vb_mps: v } } }))
                  }
                />
                <label className="flex flex-col gap-0.5 text-[11px]">
                  <span className="text-slate-400">Terrain Cat</span>
                  <select
                    value={model.loads.wind.terrain_category}
                    onChange={(e) =>
                      updateModel((m) => ({
                        ...m,
                        loads: { ...m.loads, wind: { ...m.loads.wind, terrain_category: Number(e.target.value) as 1 | 2 | 3 | 4 } },
                      }))
                    }
                    className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs"
                  >
                    <option value={1}>Cat 1 (Open)</option>
                    <option value={2}>Cat 2 (Suburban)</option>
                    <option value={3}>Cat 3 (Industrial)</option>
                    <option value={4}>Cat 4 (Dense Urban)</option>
                  </select>
                </label>
                <label className="flex flex-col gap-0.5 text-[11px] col-span-2">
                  <span className="text-slate-400">Enclosure (Cpi)</span>
                  <select
                    value={model.loads.wind.enclosure_class}
                    onChange={(e) =>
                      updateModel((m) => ({
                        ...m,
                        loads: { ...m.loads, wind: { ...m.loads.wind, enclosure_class: e.target.value as EnclosureClass } },
                      }))
                    }
                    className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs"
                  >
                    <option value="low">Low Permeability (±0.2)</option>
                    <option value="medium">Medium Permeability (±0.5)</option>
                    <option value="high">High Permeability (±0.7)</option>
                  </select>
                </label>
              </div>
            </div>

            <div className="bg-slate-900/70 border border-slate-800 rounded-md p-2.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold text-purple-300 uppercase tracking-wide">Seismic (IS 1893:2016)</span>
                <input
                  type="checkbox"
                  checked={model.loads.seismic.enabled}
                  onChange={(e) =>
                    updateModel((m) => ({ ...m, loads: { ...m.loads, seismic: { ...m.loads.seismic, enabled: e.target.checked } } }))
                  }
                  className="accent-purple-500"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="flex flex-col gap-0.5 text-[11px]">
                  <span className="text-slate-400">Zone</span>
                  <select
                    value={model.loads.seismic.zone}
                    onChange={(e) =>
                      updateModel((m) => ({
                        ...m,
                        loads: { ...m.loads, seismic: { ...m.loads.seismic, zone: e.target.value as 'II' | 'III' | 'IV' | 'V' } },
                      }))
                    }
                    className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs"
                  >
                    <option value="II">Zone II (0.10)</option>
                    <option value="III">Zone III (0.16)</option>
                    <option value="IV">Zone IV (0.24)</option>
                    <option value="V">Zone V (0.36)</option>
                  </select>
                </label>
                <label className="flex flex-col gap-0.5 text-[11px]">
                  <span className="text-slate-400">Soil Type</span>
                  <select
                    value={model.loads.seismic.soil_type}
                    onChange={(e) =>
                      updateModel((m) => ({
                        ...m,
                        loads: { ...m.loads, seismic: { ...m.loads.seismic, soil_type: e.target.value as SoilType } },
                      }))
                    }
                    className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs"
                  >
                    <option value="I">I (Rock/Hard)</option>
                    <option value="II">II (Medium)</option>
                    <option value="III">III (Soft)</option>
                  </select>
                </label>
              </div>
            </div>
          </>
        )}
      </div>
    </aside>
  );
};
