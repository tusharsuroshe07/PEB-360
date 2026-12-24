import React, { useState } from 'react';
import { CheckCircle2, Download, Play, RefreshCw, XCircle } from 'lucide-react';
import { useAppStore } from '../store';

const Pill: React.FC<{ status: string }> = ({ status }) =>
  status === 'PASS' ? (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
      <CheckCircle2 className="w-3 h-3" /> PASS
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-red-500/15 text-red-400 border border-red-500/30">
      <XCircle className="w-3 h-3" /> {status}
    </span>
  );

const DEFAULT_BATCH = `# name, span_m, length_m, eave_m, slope_deg, bay_m, vb_mps, primary_code
WH_Small_18, 18, 36, 7.0, 5.71, 6.0, 39, IS800
WH_Std_24, 24, 45, 8.5, 5.71, 7.5, 47, IS800
WH_US_24, 24, 45, 8.5, 5.71, 7.5, 47, AISC
WH_EU_24, 24, 45, 8.5, 5.71, 7.5, 47, EC3`;

export const GMatrixProTab: React.FC = () => {
  const { result, model, updateModel, runAnalyze, loading } = useAppStore();
  const [sub, setSub] = useState<'warping' | 'coupled' | 'accessories' | 'owsj' | 'lgsf' | 'batch' | 'compare'>('warping');
  const [coupledRes, setCoupledRes] = useState<Record<string, any> | null>(null);

  const [joistSpan, setJoistSpan] = useState(12000);
  const [joistRes, setJoistRes] = useState<{ result: Record<string, any>; panels: Array<Record<string, any>> } | null>(null);

  const [lgsfW, setLgsfW] = useState(9000);
  const [lgsfL, setLgsfL] = useState(18000);
  const [lgsfCode, setLgsfCode] = useState<'AISI' | 'IS801'>('AISI');
  const [lgsfRes, setLgsfRes] = useState<Record<string, any> | null>(null);

  const [batchText, setBatchText] = useState(DEFAULT_BATCH);
  const [batchRes, setBatchRes] = useState<Array<Record<string, any>>>([]);
  const [cmpRes, setCmpRes] = useState<Array<Record<string, any>>>([]);
  const [busy, setBusy] = useState(false);

  if (!result || !model) return null;

  const s3d = result.solver_3d;
  const acc = result.accessories;
  const aCfg = model.accessories_config ?? {
    enable_openings: true,
    rolling_shutter_count: 2,
    shutter_width_mm: 4500,
    shutter_height_mm: 5000,
    shutter_wall: 'left' as const,
    shutter_bay_indices: [] as number[],
    enable_canopy: false,
    canopy_side: 'left' as const,
    canopy_start_bay: 0,
    canopy_projection_mm: 3000,
    canopy_bays: 2,
    enable_mezzanine: false,
    mezzanine_start_bay: null as number | null,
    mezzanine_bays: 2,
    mezzanine_height_mm: 4000,
    mezzanine_live_load_kpa: 4.0,
    enable_crane: false,
    crane_capacity_mt: 10,
    crane_rail_height_mm: 6500,
    enable_monitor_vent: true,
    monitor_width_mm: 2400,
    monitor_height_mm: 1200,
  };

  const runJoistPanels = async () => {
    setBusy(true);
    try {
      const r = await fetch('/api/v1/design/joist-panels', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ span_mm: joistSpan, spacing_mm: 1800, dead_load_kpa: 0.75, live_load_kpa: 1.5 }),
      });
      setJoistRes(await r.json());
    } finally {
      setBusy(false);
    }
  };

  const downloadJoistDxf = async () => {
    const r = await fetch('/api/v1/exports/joist-dxf', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ span_mm: joistSpan, spacing_mm: 1800, dead_load_kpa: 0.75, live_load_kpa: 1.5 }),
    });
    if (!r.ok) return;
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `OWSJ_${joistSpan}mm_Shop.dxf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const runLgsf = async () => {
    setBusy(true);
    try {
      const r = await fetch('/api/v1/design/lgsf-building', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: lgsfCode, width_mm: lgsfW, length_mm: lgsfL }),
      });
      setLgsfRes(await r.json());
    } finally {
      setBusy(false);
    }
  };

  const runBatch = async () => {
    setBusy(true);
    try {
      const r = await fetch('/api/v1/batch/text', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: batchText }),
      });
      setBatchRes(await r.json());
    } finally {
      setBusy(false);
    }
  };

  const runCoupled3d = async () => {
    setBusy(true);
    try {
      const r = await fetch('/api/v1/analysis/coupled-3d', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(model),
      });
      setCoupledRes(await r.json());
    } finally {
      setBusy(false);
    }
  };

  const runCompare = async () => {
    setBusy(true);
    try {
      const r = await fetch('/api/v1/compare-codes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(model),
      });
      setCmpRes(await r.json());
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2 text-[11px]">
      <div className="flex flex-wrap items-center gap-1.5">
        {[
          { id: 'warping', label: '3D 7-DOF Warping' },
          { id: 'coupled', label: 'Coupled 3D Checks' },
          { id: 'accessories', label: 'Accessories (3D)' },
          { id: 'owsj', label: 'OWSJ Truss & Shop DXF' },
          { id: 'lgsf', label: 'LGSF Building' },
          { id: 'batch', label: 'Batch Text API' },
          { id: 'compare', label: 'Compare 6 Codes' },
        ].map((b) => (
          <button
            key={b.id}
            onClick={() => setSub(b.id as typeof sub)}
            className={`px-2 py-1 rounded font-medium border transition ${
              sub === b.id
                ? 'bg-sky-500/20 border-sky-500/60 text-sky-300'
                : 'bg-slate-800/60 border-slate-700 text-slate-400 hover:text-slate-200'
            }`}
          >
            {b.label}
          </button>
        ))}
      </div>

      {sub === 'warping' && s3d && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
          {[
            ['3D Model Size', `${s3d.num_nodes_3d} nodes · ${s3d.num_elements_3d} elems`],
            ['Total 7-DOF System', `${s3d.total_dofs_7dof} DOFs (Vlasov)`],
            ['Tension-Only Bracing', `${s3d.active_brace_members} active / ${s3d.slack_brace_members} slack`],
            ['Max p-δ Factor (B1)', `${s3d.max_p_delta_b1_factor}`],
            ['3D Drift (X / Z / Y)', `${s3d.max_lateral_drift_mm} / ${s3d.max_longitudinal_drift_mm} / ${s3d.max_vertical_deflection_mm} mm`],
            ['Max Torsion (St. Venant)', `${s3d.max_torsion_knm} kN·m`],
            ['Max Bimoment (B)', `${s3d.max_bimoment_knm2} kN·m²`],
            ['Max Warping Stress (σw)', `${s3d.max_warping_stress_mpa} MPa`],
          ].map(([k, v]) => (
            <div key={k} className="bg-slate-950/60 border border-slate-800 rounded p-2">
              <div className="text-[10px] text-slate-400">{k}</div>
              <div className="font-mono font-semibold text-sky-300 mt-0.5">{v}</div>
            </div>
          ))}
          <div className="col-span-2 lg:col-span-4 text-[10px] text-slate-400 bg-slate-950/40 border border-slate-800 rounded px-2.5 py-1.5">
            {s3d.notes.join(' · ')}
          </div>
        </div>
      )}

      {sub === 'coupled' && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-950/60 border border-slate-800 rounded px-2.5 py-1.5">
            <div className="text-[10px] text-slate-300">
              Checks <b className="text-white">every frame (1..N)</b> with true bay tributary widths + 3D Vlasov warping stress, plus bracing rods, eave struts, wind columns &amp; accessories.
            </div>
            <button
              onClick={() => void runCoupled3d()}
              disabled={busy}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sky-500 hover:bg-sky-400 disabled:opacity-50 text-slate-950 font-semibold"
            >
              <Play className="w-3 h-3" /> {busy ? 'Checking...' : 'Run Coupled 3D Check'}
            </button>
          </div>
          {coupledRes ? (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-3 px-2 py-1 bg-slate-950/50 border border-slate-800 rounded">
                <Pill status={coupledRes.overall_status} />
                <span className="text-slate-400">Checked: <b className="font-mono text-white">{coupledRes.passed_count}/{coupledRes.total_groups_checked}</b></span>
                <span className="text-slate-400">Governing: <b className="text-sky-300">{coupledRes.governing_group}</b> (<b className="font-mono">{coupledRes.governing_dc}</b>)</span>
                <span className="text-slate-400">σw: <b className="font-mono text-amber-300">{coupledRes.warping_stress_mpa} / {coupledRes.allowable_warping_mpa} MPa</b></span>
                <span className="text-slate-400">3D Drift: <b className="font-mono text-emerald-300">{coupledRes.max_lateral_drift_mm} / {coupledRes.allowable_drift_mm} mm</b></span>
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-2">
                <div className="overflow-x-auto border border-slate-800 rounded">
                  <table className="w-full text-left border-collapse">
                    <thead className="bg-slate-950 text-slate-400 text-[10px] uppercase">
                      <tr>
                        <th className="py-1 px-2">Frame</th>
                        <th className="py-1 px-2">Type</th>
                        <th className="py-1 px-2 text-right">Trib (m)</th>
                        <th className="py-1 px-2 text-right">σw Ratio</th>
                        <th className="py-1 px-2 text-right">3D D/C</th>
                        <th className="py-1 px-2 text-center">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {(coupledRes.frames ?? []).map((f: Record<string, any>) => (
                        <tr key={f.frame_index}>
                          <td className="py-1 px-2 font-mono text-white">{f.label} <span className="text-slate-500">({f.z_m}m)</span></td>
                          <td className="py-1 px-2 text-slate-400">{f.frame_type}</td>
                          <td className="py-1 px-2 text-right font-mono">{f.tributary_width_m}</td>
                          <td className="py-1 px-2 text-right font-mono text-amber-300">{f.warping_stress_ratio}</td>
                          <td className="py-1 px-2 text-right font-mono text-sky-300 font-semibold">{f.coupled_dc_3d}</td>
                          <td className="py-1 px-2 text-center"><Pill status={f.status} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="overflow-x-auto border border-slate-800 rounded">
                  <table className="w-full text-left border-collapse">
                    <thead className="bg-slate-950 text-slate-400 text-[10px] uppercase">
                      <tr>
                        <th className="py-1 px-2">Lateral / Bracing Group</th>
                        <th className="py-1 px-2">Profile</th>
                        <th className="py-1 px-2 text-right">D/C</th>
                        <th className="py-1 px-2 text-center">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {(coupledRes.lateral_members ?? []).map((lr: Record<string, any>, i: number) => (
                        <tr key={i}>
                          <td className="py-1 px-2 text-white">{lr.member_group}</td>
                          <td className="py-1 px-2 font-mono text-slate-300">{lr.profile}</td>
                          <td className="py-1 px-2 text-right font-mono text-sky-300 font-semibold">{lr.dc_ratio}</td>
                          <td className="py-1 px-2 text-center"><Pill status={lr.status} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              <div className="text-[10px] text-amber-300/80">{coupledRes.disclaimer}</div>
            </div>
          ) : (
            <div className="text-slate-400 bg-slate-950/40 border border-dashed border-slate-800 rounded p-3">
              Click <b className="text-sky-300">Run Coupled 3D Check</b> to evaluate every frame (including unequal bays &amp; end frames), warping stress superposition, lateral X-bracing, eave struts, and gable wind columns together.
            </div>
          )}
        </div>
      )}

      {sub === 'accessories' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
          <div className="lg:col-span-5 bg-slate-950/60 border border-slate-800 rounded p-2.5 space-y-2">
            <div className="flex flex-wrap gap-3 text-[11px]">
              {[
                ['enable_openings', 'Rolling Shutters'],
                ['enable_canopy', 'Side Canopy'],
                ['enable_mezzanine', 'Mezzanine Deck'],
                ['enable_crane', 'EOT Crane'],
                ['enable_monitor_vent', 'Monitor Vent'],
              ].map(([key, lbl]) => (
                <label key={key} className="inline-flex items-center gap-1.5 cursor-pointer text-slate-200">
                  <input
                    type="checkbox"
                    checked={Boolean((aCfg as unknown as Record<string, unknown>)[key])}
                    onChange={(e) =>
                      updateModel((m) => ({
                        ...m,
                        accessories_config: { ...aCfg, [key]: e.target.checked },
                      }))
                    }
                    className="accent-sky-500"
                  />
                  {lbl}
                </label>
              ))}
            </div>
            <div className="grid grid-cols-3 gap-1.5 text-[10px]">
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Shutter Wall</span>
                <select value={aCfg.shutter_wall ?? 'left'} onChange={(e) => updateModel((m) => ({ ...m, accessories_config: { ...aCfg, shutter_wall: e.target.value as 'left' | 'right' } }))} className="bg-slate-800 border border-slate-700 rounded px-1 py-0.5">
                  <option value="left">Left Wall</option>
                  <option value="right">Right Wall</option>
                </select>
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Shutter Bays</span>
                <input
                  type="text"
                  placeholder="1, 3"
                  value={(aCfg.shutter_bay_indices ?? []).map((i) => i + 1).join(', ')}
                  onChange={(e) => {
                    const idxs = e.target.value.split(',').map((s) => parseInt(s.trim(), 10) - 1).filter((v) => !Number.isNaN(v) && v >= 0);
                    updateModel((m) => ({ ...m, accessories_config: { ...aCfg, shutter_bay_indices: idxs, rolling_shutter_count: idxs.length || aCfg.rolling_shutter_count } }));
                  }}
                  className="bg-slate-800 border border-slate-700 rounded px-1.5 py-0.5 font-mono"
                />
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Canopy Side</span>
                <select value={aCfg.canopy_side ?? 'left'} onChange={(e) => updateModel((m) => ({ ...m, accessories_config: { ...aCfg, canopy_side: e.target.value as 'left' | 'right' | 'both' } }))} className="bg-slate-800 border border-slate-700 rounded px-1 py-0.5">
                  <option value="left">Left</option>
                  <option value="right">Right</option>
                  <option value="both">Both</option>
                </select>
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Canopy Start</span>
                <input type="number" min={1} max={12} value={(aCfg.canopy_start_bay ?? 0) + 1} onChange={(e) => updateModel((m) => ({ ...m, accessories_config: { ...aCfg, canopy_start_bay: Math.max(0, Number(e.target.value) - 1) } }))} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-0.5" />
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Crane (MT)</span>
                <input type="number" min={2} max={50} value={aCfg.crane_capacity_mt} onChange={(e) => updateModel((m) => ({ ...m, accessories_config: { ...aCfg, crane_capacity_mt: Number(e.target.value) } }))} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-0.5" />
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Mezz Bays</span>
                <input type="number" min={1} max={8} value={aCfg.mezzanine_bays} onChange={(e) => updateModel((m) => ({ ...m, accessories_config: { ...aCfg, mezzanine_bays: Number(e.target.value) } }))} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-0.5" />
              </label>
            </div>
            <button onClick={() => void runAnalyze()} disabled={loading} className="w-full inline-flex items-center justify-center gap-1 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white font-semibold">
              <RefreshCw className="w-3 h-3" /> Apply & Update 3D Model
            </button>
          </div>
          <div className="lg:col-span-7 border border-slate-800 rounded overflow-hidden">
            <table className="w-full">
              <thead className="bg-slate-800/80 text-slate-300">
                <tr>
                  <th className="text-left px-2 py-1">Accessory</th>
                  <th className="text-left px-2 py-1">Spec</th>
                  <th className="text-right px-2 py-1">Steel (kg)</th>
                  <th className="text-right px-2 py-1">Area (m²)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {acc?.items.map((it) => (
                  <tr key={it.name}>
                    <td className="px-2 py-1 text-slate-200">{it.name}</td>
                    <td className="px-2 py-1 text-slate-400">{it.spec}</td>
                    <td className="px-2 py-1 text-right font-mono">{it.steel_kg.toFixed(1)}</td>
                    <td className="px-2 py-1 text-right font-mono">{it.area_m2 ? it.area_m2.toFixed(1) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {sub === 'owsj' && (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1.5">
              <span className="text-slate-400">Joist Span (mm):</span>
              <input type="number" step={1000} value={joistSpan} onChange={(e) => setJoistSpan(Number(e.target.value))} className="w-24 bg-slate-800 border border-slate-700 rounded px-2 py-1" />
            </label>
            <button onClick={() => void runJoistPanels()} disabled={busy} className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-purple-600 hover:bg-purple-500 text-white font-semibold">
              <Play className="w-3 h-3" /> Analyze Panels
            </button>
            <button onClick={() => void downloadJoistDxf()} className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-semibold">
              <Download className="w-3 h-3" /> Joist Shop DXF
            </button>
            {joistRes && <span className="font-mono text-purple-300">{joistRes.result.suggested_designation} · {joistRes.panels.length} Warren panels</span>}
          </div>
          {joistRes && (
            <table className="w-full border border-slate-800">
              <thead className="bg-slate-800/80 text-slate-300">
                <tr>
                  <th className="px-2 py-1 text-center">Panel</th>
                  <th className="px-2 py-1 text-right">X0–X1 (mm)</th>
                  <th className="px-2 py-1 text-right">Chord Force (kN)</th>
                  <th className="px-2 py-1 text-right">Web Force (kN)</th>
                  <th className="px-2 py-1 text-center">Sense</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {joistRes.panels.slice(0, 8).map((p) => (
                  <tr key={p.panel}>
                    <td className="px-2 py-1 text-center font-mono">{p.panel}</td>
                    <td className="px-2 py-1 text-right font-mono">{p.x_start_mm}–{p.x_end_mm}</td>
                    <td className="px-2 py-1 text-right font-mono">{p.chord_kn}</td>
                    <td className="px-2 py-1 text-right font-mono">{p.web_kn}</td>
                    <td className="px-2 py-1 text-center text-sky-300">{p.web_sense === 'T' ? 'Tension' : 'Compression'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {sub === 'lgsf' && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <select value={lgsfCode} onChange={(e) => setLgsfCode(e.target.value as 'AISI' | 'IS801')} className="bg-slate-800 border border-slate-700 rounded px-2 py-1">
              <option value="AISI">AISI S100 (LRFD)</option>
              <option value="IS801">IS 801 (WSM)</option>
            </select>
            <label className="flex items-center gap-1"><span className="text-slate-400">Width (mm):</span><input type="number" step={500} value={lgsfW} onChange={(e) => setLgsfW(Number(e.target.value))} className="w-20 bg-slate-800 border border-slate-700 rounded px-1.5 py-1" /></label>
            <label className="flex items-center gap-1"><span className="text-slate-400">Length (mm):</span><input type="number" step={1000} value={lgsfL} onChange={(e) => setLgsfL(Number(e.target.value))} className="w-20 bg-slate-800 border border-slate-700 rounded px-1.5 py-1" /></label>
            <button onClick={() => void runLgsf()} disabled={busy} className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-semibold">
              <Play className="w-3 h-3" /> Design LGSF Building
            </button>
          </div>
          {lgsfRes && (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
              <div className="bg-slate-950/60 border border-slate-800 rounded p-2"><div className="text-[10px] text-slate-400">Status</div><Pill status={lgsfRes.status} /></div>
              <div className="bg-slate-950/60 border border-slate-800 rounded p-2"><div className="text-[10px] text-slate-400">Wall Studs</div><div className="font-mono text-sky-300">{lgsfRes.stud_count}× {lgsfRes.wall_stud_designation}</div></div>
              <div className="bg-slate-950/60 border border-slate-800 rounded p-2"><div className="text-[10px] text-slate-400">Roof Trusses</div><div className="font-mono text-sky-300">{lgsfRes.truss_count}× {lgsfRes.truss_chord_designation}</div></div>
              <div className="bg-slate-950/60 border border-slate-800 rounded p-2"><div className="text-[10px] text-slate-400">Total Cold-Formed</div><div className="font-mono text-emerald-300">{lgsfRes.total_lgsf_steel_kg} kg ({lgsfRes.steel_rate_kg_m2} kg/m²)</div></div>
            </div>
          )}
        </div>
      )}

      {sub === 'batch' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
          <div className="lg:col-span-5 space-y-1.5">
            <textarea
              rows={5}
              value={batchText}
              onChange={(e) => setBatchText(e.target.value)}
              className="w-full font-mono text-[10px] bg-slate-950 border border-slate-700 rounded p-2 text-slate-200"
            />
            <button onClick={() => void runBatch()} disabled={busy} className="w-full inline-flex items-center justify-center gap-1 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white font-semibold">
              <Play className="w-3 h-3" /> {busy ? 'Running...' : 'Run Batch Comparison'}
            </button>
          </div>
          <div className="lg:col-span-7 border border-slate-800 rounded overflow-hidden">
            <table className="w-full">
              <thead className="bg-slate-800/80 text-slate-300">
                <tr>
                  <th className="text-left px-2 py-1">Variant</th>
                  <th className="text-center px-2 py-1">Code</th>
                  <th className="text-right px-2 py-1">D/C</th>
                  <th className="text-right px-2 py-1">Total MT</th>
                  <th className="text-right px-2 py-1">kg/m²</th>
                  <th className="text-center px-2 py-1">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {batchRes.map((r) => (
                  <tr key={r.name}>
                    <td className="px-2 py-1 font-mono text-sky-300">{r.name}</td>
                    <td className="px-2 py-1 text-center">{r.code}</td>
                    <td className="px-2 py-1 text-right font-mono">{r.max_dc.toFixed(3)}</td>
                    <td className="px-2 py-1 text-right font-mono">{r.total_steel_mt.toFixed(2)}</td>
                    <td className="px-2 py-1 text-right font-mono">{r.steel_rate_kg_m2.toFixed(1)}</td>
                    <td className="px-2 py-1 text-center"><Pill status={r.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {sub === 'compare' && (
        <div className="space-y-2">
          <button onClick={() => void runCompare()} disabled={busy} className="inline-flex items-center gap-1 px-3 py-1 rounded bg-amber-600 hover:bg-amber-500 text-white font-semibold">
            <Play className="w-3 h-3" /> {busy ? 'Comparing...' : 'Compare Current Frame Across 6 Codes'}
          </button>
          {cmpRes.length > 0 && (
            <table className="w-full border border-slate-800">
              <thead className="bg-slate-800/80 text-slate-300">
                <tr>
                  <th className="text-left px-2 py-1">Primary Code</th>
                  <th className="text-left px-2 py-1">Load Code</th>
                  <th className="text-right px-2 py-1">Strength D/C</th>
                  <th className="text-right px-2 py-1">Service D/C</th>
                  <th className="text-left px-2 py-1">Governing Combo</th>
                  <th className="text-center px-2 py-1">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {cmpRes.map((c) => (
                  <tr key={c.primary_code}>
                    <td className="px-2 py-1 font-mono text-sky-300 font-semibold">{c.primary_code}</td>
                    <td className="px-2 py-1 font-mono text-slate-300">{c.load_code}</td>
                    <td className="px-2 py-1 text-right font-mono font-semibold">{c.max_dc.toFixed(3)}</td>
                    <td className="px-2 py-1 text-right font-mono">{c.service_dc.toFixed(3)}</td>
                    <td className="px-2 py-1 text-slate-400">{c.governing_combo}</td>
                    <td className="px-2 py-1 text-center"><Pill status={c.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
};
