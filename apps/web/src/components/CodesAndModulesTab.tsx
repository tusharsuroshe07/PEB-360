import React, { useState } from 'react';
import { CheckCircle2, Play, XCircle } from 'lucide-react';
import { checkColdFormedApi, checkJoistApi } from '../api';
import { useAppStore } from '../store';
import type { ColdFormedInput, ColdFormedResult, JoistInput, JoistResult } from '../types';

const StatusPill: React.FC<{ status: 'PASS' | 'FAIL' }> = ({ status }) =>
  status === 'PASS' ? (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
      <CheckCircle2 className="w-3 h-3" /> PASS
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-red-500/15 text-red-400 border border-red-500/30">
      <XCircle className="w-3 h-3" /> FAIL
    </span>
  );

export const CodesAndModulesTab: React.FC = () => {
  const { codes, model } = useAppStore();
  const [sub, setSub] = useState<'matrix' | 'cold_formed' | 'joist'>('matrix');

  const [cfIn, setCfIn] = useState<ColdFormedInput>({
    code: model?.meta.cold_formed_code ?? 'AISI',
    profile: 'Z',
    span_mm: model?.geometry.bay_spacings_mm[0] ?? 7500,
    spacing_mm: model?.geometry.purlin_spacing_mm ?? 1500,
    continuous_spans: 2,
    depth_mm: 200,
    flange_width_mm: 75,
    lip_depth_mm: 20,
    thickness_mm: 2.0,
    fy_mpa: 345,
    dead_load_kpa: 0.15,
    live_load_kpa: 0.75,
    wind_uplift_kpa: 1.0,
  });
  const [cfRes, setCfRes] = useState<ColdFormedResult | null>(null);
  const [cfBusy, setCfBusy] = useState(false);

  const [jIn, setJIn] = useState<JoistInput>({
    span_mm: 12000,
    spacing_mm: 1800,
    depth_mm: null,
    dead_load_kpa: 0.75,
    live_load_kpa: 1.5,
    fy_mpa: 345,
  });
  const [jRes, setJRes] = useState<JoistResult | null>(null);
  const [jBusy, setJBusy] = useState(false);

  const runCf = async () => {
    setCfBusy(true);
    try {
      setCfRes(await checkColdFormedApi(cfIn));
    } finally {
      setCfBusy(false);
    }
  };

  const runJoist = async () => {
    setJBusy(true);
    try {
      setJRes(await checkJoistApi(jIn));
    } finally {
      setJBusy(false);
    }
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1.5">
        {[
          { id: 'matrix', label: `All ${codes.length || 11} Supported Standards` },
          { id: 'cold_formed', label: 'Purlin / Girt (AISI & IS 801)' },
          { id: 'joist', label: 'Open-Web Joist (SJI)' },
        ].map((b) => (
          <button
            key={b.id}
            onClick={() => setSub(b.id as typeof sub)}
            className={`px-2.5 py-1 rounded text-[11px] font-medium border transition ${
              sub === b.id
                ? 'bg-sky-500/20 border-sky-500/60 text-sky-300'
                : 'bg-slate-800/60 border-slate-700 text-slate-400 hover:text-slate-200'
            }`}
          >
            {b.label}
          </button>
        ))}
      </div>

      {sub === 'matrix' && (
        <table className="w-full text-[11px] border border-slate-800">
          <thead className="bg-slate-800/80 text-slate-300">
            <tr>
              <th className="text-left px-2 py-1">Code</th>
              <th className="text-left px-2 py-1">Edition</th>
              <th className="text-left px-2 py-1">Roles</th>
              <th className="text-center px-2 py-1">Method</th>
              <th className="text-left px-2 py-1">Factors / Basis</th>
              <th className="text-center px-2 py-1">Tier</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {codes.map((c) => (
              <tr key={c.id} className="hover:bg-slate-800/40">
                <td className="px-2 py-1 font-mono font-semibold text-sky-300">{c.id}</td>
                <td className="px-2 py-1 text-slate-200">{c.edition}</td>
                <td className="px-2 py-1 text-slate-400">{c.roles.join(', ')}</td>
                <td className="px-2 py-1 text-center font-mono text-amber-300">{c.philosophy}</td>
                <td className="px-2 py-1 text-slate-400">{c.material_factor_note}</td>
                <td className="px-2 py-1 text-center">
                  <span
                    className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                      c.implementation_tier === 'full_mvp'
                        ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                        : 'bg-sky-500/15 text-sky-300 border border-sky-500/30'
                    }`}
                  >
                    {c.implementation_tier === 'full_mvp' ? 'FULL MVP' : 'BASELINE'}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {sub === 'cold_formed' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
          <div className="bg-slate-950/60 border border-slate-800 rounded p-2.5 space-y-2 text-[11px]">
            <div className="grid grid-cols-3 gap-1.5">
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Code</span>
                <select
                  value={cfIn.code}
                  onChange={(e) => setCfIn({ ...cfIn, code: e.target.value as 'AISI' | 'IS801' })}
                  className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1"
                >
                  <option value="AISI">AISI S100</option>
                  <option value="IS801">IS 801</option>
                </select>
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Profile</span>
                <select
                  value={cfIn.profile}
                  onChange={(e) => setCfIn({ ...cfIn, profile: e.target.value as 'Z' | 'C' })}
                  className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1"
                >
                  <option value="Z">Z-Purlin</option>
                  <option value="C">C-Girt</option>
                </select>
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Spans</span>
                <select
                  value={cfIn.continuous_spans}
                  onChange={(e) => setCfIn({ ...cfIn, continuous_spans: Number(e.target.value) as 1 | 2 })}
                  className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1"
                >
                  <option value={1}>1-Span</option>
                  <option value={2}>2-Span</option>
                </select>
              </label>
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Span (mm)</span>
                <input type="number" value={cfIn.span_mm} onChange={(e) => setCfIn({ ...cfIn, span_mm: Number(e.target.value) })} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1" />
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Depth (mm)</span>
                <input type="number" value={cfIn.depth_mm} onChange={(e) => setCfIn({ ...cfIn, depth_mm: Number(e.target.value) })} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1" />
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Thk (mm)</span>
                <input type="number" step={0.2} value={cfIn.thickness_mm} onChange={(e) => setCfIn({ ...cfIn, thickness_mm: Number(e.target.value) })} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1" />
              </label>
            </div>
            <button onClick={runCf} disabled={cfBusy} className="w-full inline-flex items-center justify-center gap-1.5 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-semibold">
              <Play className="w-3 h-3" /> {cfBusy ? 'Checking...' : `Run ${cfIn.code} Check`}
            </button>
          </div>

          <div className="lg:col-span-2 bg-slate-950/60 border border-slate-800 rounded p-2.5 text-[11px]">
            {!cfRes ? (
              <div className="text-slate-400 py-8 text-center">Click Run Check to evaluate cold-formed local buckling, shear & deflection.</div>
            ) : (
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-4">
                  <StatusPill status={cfRes.status} />
                  <span className="font-mono text-sky-300 font-semibold">{cfRes.designation}</span>
                  <span>Code: <b>{cfRes.code}</b></span>
                  <span>Mass: <b>{cfRes.weight_kg_per_m} kg/m</b></span>
                  <span>Max D/C: <b className="font-mono">{cfRes.max_ratio.toFixed(3)}</b></span>
                </div>
                <table className="w-full border border-slate-800">
                  <thead className="bg-slate-800/80 text-slate-300">
                    <tr>
                      <th className="text-left px-2 py-1">Check</th>
                      <th className="text-left px-2 py-1">Clause</th>
                      <th className="text-right px-2 py-1">Demand</th>
                      <th className="text-right px-2 py-1">Capacity</th>
                      <th className="text-right px-2 py-1">D/C</th>
                      <th className="text-center px-2 py-1">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {cfRes.checks.map((c) => (
                      <tr key={c.check_name}>
                        <td className="px-2 py-1">{c.check_name}</td>
                        <td className="px-2 py-1 font-mono text-sky-300">{c.clause}</td>
                        <td className="px-2 py-1 text-right font-mono">{c.demand} {c.unit}</td>
                        <td className="px-2 py-1 text-right font-mono">{c.capacity} {c.unit}</td>
                        <td className="px-2 py-1 text-right font-mono font-semibold">{c.ratio.toFixed(3)}</td>
                        <td className="px-2 py-1 text-center"><StatusPill status={c.status === 'PASS' ? 'PASS' : 'FAIL'} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {sub === 'joist' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
          <div className="bg-slate-950/60 border border-slate-800 rounded p-2.5 space-y-2 text-[11px]">
            <div className="grid grid-cols-2 gap-1.5">
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Span (mm)</span>
                <input type="number" step={500} value={jIn.span_mm} onChange={(e) => setJIn({ ...jIn, span_mm: Number(e.target.value) })} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1" />
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Spacing (mm)</span>
                <input type="number" step={150} value={jIn.spacing_mm} onChange={(e) => setJIn({ ...jIn, spacing_mm: Number(e.target.value) })} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1" />
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Dead (kPa)</span>
                <input type="number" step={0.1} value={jIn.dead_load_kpa} onChange={(e) => setJIn({ ...jIn, dead_load_kpa: Number(e.target.value) })} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1" />
              </label>
              <label className="flex flex-col gap-0.5">
                <span className="text-slate-400">Live (kPa)</span>
                <input type="number" step={0.1} value={jIn.live_load_kpa} onChange={(e) => setJIn({ ...jIn, live_load_kpa: Number(e.target.value) })} className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1" />
              </label>
            </div>
            <button onClick={runJoist} disabled={jBusy} className="w-full inline-flex items-center justify-center gap-1.5 py-1.5 rounded bg-purple-600 hover:bg-purple-500 text-white font-semibold">
              <Play className="w-3 h-3" /> {jBusy ? 'Sizing...' : 'Select SJI Joist'}
            </button>
          </div>

          <div className="lg:col-span-2 bg-slate-950/60 border border-slate-800 rounded p-2.5 text-[11px]">
            {!jRes ? (
              <div className="text-slate-400 py-8 text-center">Click Select SJI Joist to size a preliminary K/LH-Series open-web steel joist.</div>
            ) : (
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-4">
                  <StatusPill status={jRes.status} />
                  <span className="font-mono text-purple-300 font-semibold">{jRes.suggested_designation}</span>
                  <span>{jRes.series}</span>
                  <span>Chord Force: <b>{jRes.chord_force_kn} kN</b></span>
                  <span>End Shear: <b>{jRes.end_shear_kn} kN</b></span>
                  <span>Est. Wt: <b>{jRes.est_self_weight_kg_per_m} kg/m</b></span>
                </div>
                <table className="w-full border border-slate-800">
                  <thead className="bg-slate-800/80 text-slate-300">
                    <tr>
                      <th className="text-left px-2 py-1">Check</th>
                      <th className="text-left px-2 py-1">Clause</th>
                      <th className="text-right px-2 py-1">Demand</th>
                      <th className="text-right px-2 py-1">Limit</th>
                      <th className="text-right px-2 py-1">D/C</th>
                      <th className="text-center px-2 py-1">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {jRes.checks.map((c) => (
                      <tr key={c.check_name}>
                        <td className="px-2 py-1">{c.check_name}</td>
                        <td className="px-2 py-1 font-mono text-purple-300">{c.clause}</td>
                        <td className="px-2 py-1 text-right font-mono">{c.demand} {c.unit}</td>
                        <td className="px-2 py-1 text-right font-mono">{c.capacity} {c.unit}</td>
                        <td className="px-2 py-1 text-right font-mono font-semibold">{c.ratio.toFixed(3)}</td>
                        <td className="px-2 py-1 text-center"><StatusPill status={c.status === 'PASS' ? 'PASS' : 'FAIL'} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
