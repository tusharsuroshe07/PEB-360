import React, { useState } from 'react';
import { CheckCircle2, RefreshCw, XCircle } from 'lucide-react';
import { useAppStore } from '../store';

const Pill: React.FC<{ status: 'PASS' | 'FAIL' | 'WARN' }> = ({ status }) =>
  status === 'PASS' ? (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
      <CheckCircle2 className="w-3 h-3" /> PASS
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-red-500/15 text-red-400 border border-red-500/30">
      <XCircle className="w-3 h-3" /> FAIL
    </span>
  );

export const WarehouseTab: React.FC = () => {
  const { result, model, updateModel, runAnalyze, loading, bracingWindDir, setBracingWindDir } = useAppStore();
  const [sub, setSub] = useState<'bracing' | 'foundation' | 'full_bom'>('bracing');

  if (!result || !model) return null;

  const lat = result.lateral;
  const fdn = result.foundation;
  const fb = result.full_bom;

  const bCfg = model.bracing_config ?? { num_braced_bays: 2, num_wind_columns: 3, rod_fy_mpa: 250 };
  const fCfg = model.foundation_config ?? { sbc_kpa: 150, concrete_fck_mpa: 25, rebar_fy_mpa: 500, foundation_depth_mm: 1800, soil_unit_weight_kn_m3: 18 };
  const cCfg = model.costing_config ?? { primary_steel_rate_per_kg: 110, secondary_steel_rate_per_kg: 115, sheeting_rate_per_m2: 550, concrete_rate_per_m3: 6500, currency: 'INR' };

  return (
    <div className="space-y-2 text-[11px]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          {[
            { id: 'bracing', label: `Bracing & End-Wall (${lat?.status ?? '—'})` },
            { id: 'foundation', label: `Foundations RCC (${fdn?.status ?? '—'})` },
            { id: 'full_bom', label: `Full Warehouse BOM (${fb ? (fb.total_steel_kg / 1000).toFixed(2) + ' MT' : '—'})` },
          ].map((b) => (
            <button
              key={b.id}
              onClick={() => setSub(b.id as typeof sub)}
              className={`px-2.5 py-1 rounded font-medium border transition ${
                sub === b.id
                  ? 'bg-sky-500/20 border-sky-500/60 text-sky-300'
                  : 'bg-slate-800/60 border-slate-700 text-slate-400 hover:text-slate-200'
              }`}
            >
              {b.label}
            </button>
          ))}
        </div>
        <button
          onClick={() => void runAnalyze()}
          disabled={loading}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white font-semibold disabled:opacity-50"
        >
          <RefreshCw className="w-3 h-3" /> Recalculate
        </button>
      </div>

      {sub === 'bracing' && lat && (
        <div className="space-y-3">
          {lat.tension_only_solver && (
            <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-950/70 border border-cyan-500/30 rounded px-3 py-2 text-[10.5px]">
              <div className="flex flex-wrap items-center gap-3">
                <span className="font-semibold text-cyan-300">
                  Tension-Only Solver: {lat.converged ? 'Converged' : 'Check'} ({lat.iterations_pos_z}/{lat.iterations_neg_z} iter)
                </span>
                <span className="text-slate-300">
                  Active: <b className="text-emerald-400 font-mono">{lat.active_rod_count ?? 0}</b> · Slack: <b className="text-slate-400 font-mono">{lat.slack_rod_count ?? 0}</b>
                </span>
                <span className="text-slate-300">
                  Max Z-Drift: <b className="text-sky-300 font-mono">{(lat.max_bracing_drift_z_mm ?? 0).toFixed(2)} mm</b>
                </span>
                <span className="text-slate-400">
                  Eq. Err: <b className="font-mono text-emerald-300">{(lat.base_shear_equilibrium_err_kn ?? 0).toFixed(4)} kN</b>
                </span>
              </div>
              <div className="flex items-center gap-1">
                <span className="text-slate-400 mr-1">3D Wind:</span>
                {(['pos_z', 'neg_z'] as const).map((dir) => (
                  <button
                    key={dir}
                    type="button"
                    onClick={() => setBracingWindDir(dir)}
                    className={`px-2 py-0.5 rounded font-mono border transition ${
                      bracingWindDir === dir
                        ? 'bg-cyan-500/20 border-cyan-400 text-cyan-200 font-semibold'
                        : 'bg-slate-900 border-slate-700 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {dir === 'pos_z' ? 'WL+Z' : 'WL-Z'}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
            <div className="lg:col-span-4 bg-slate-950/60 border border-slate-800 rounded p-2.5 space-y-2">
              <div className="flex items-center justify-between">
                <Pill status={lat.status} />
                <span className="text-slate-300">Wt: <b className="font-mono text-sky-300">{lat.total_lateral_steel_kg.toFixed(0)} kg</b></span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="flex flex-col gap-0.5 text-[10px]">
                  <span className="text-slate-400">Braced Bays</span>
                  <input
                    type="number"
                    min={1}
                    max={6}
                    value={bCfg.num_braced_bays}
                    onChange={(e) => updateModel((m) => ({ ...m, bracing_config: { ...bCfg, num_braced_bays: Number(e.target.value) } }))}
                    className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1 text-[11px]"
                  />
                </label>
                <label className="flex flex-col gap-0.5 text-[10px]">
                  <span className="text-slate-400">Wind Cols / End</span>
                  <input
                    type="number"
                    min={1}
                    max={9}
                    value={bCfg.num_wind_columns}
                    onChange={(e) => updateModel((m) => ({ ...m, bracing_config: { ...bCfg, num_wind_columns: Number(e.target.value) } }))}
                    className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1 text-[11px]"
                  />
                </label>
              </div>
              <div className="text-[10px] text-slate-400 space-y-0.5">
                <div>Long. Wind (90°): <b className="text-slate-200">{lat.longitudinal_wind_force_kn} kN</b></div>
                <div>Braced Bays: <b className="text-cyan-300">{lat.braced_bay_indices.map((i) => i + 1).join(', ')}</b></div>
                <div>3D: <span className="text-cyan-400">Solid Cyan=Roof Active</span> · <span className="text-rose-400">Solid Rose=Wall Active</span> · <span className="text-slate-400">Dashed=Slack</span></div>
              </div>
            </div>
            <div className="lg:col-span-8 border border-slate-800 rounded overflow-hidden">
              <table className="w-full">
                <thead className="bg-slate-800/80 text-slate-300">
                  <tr>
                    <th className="text-left px-2 py-1.5">Lateral Member</th>
                    <th className="text-right px-2 py-1.5">Demand</th>
                    <th className="text-right px-2 py-1.5">Capacity</th>
                    <th className="text-right px-2 py-1.5">D/C</th>
                    <th className="text-center px-2 py-1.5">Status</th>
                    <th className="text-left px-2 py-1.5">Selected Spec</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {lat.checks.map((c) => (
                    <tr key={c.check_name}>
                      <td className="px-2 py-1.5 font-medium text-slate-200">{c.check_name}</td>
                      <td className="px-2 py-1.5 text-right font-mono">{c.demand} {c.unit}</td>
                      <td className="px-2 py-1.5 text-right font-mono">{c.capacity} {c.unit}</td>
                      <td className="px-2 py-1.5 text-right font-mono font-semibold">{c.ratio.toFixed(3)}</td>
                      <td className="px-2 py-1.5 text-center"><Pill status={c.status} /></td>
                      <td className="px-2 py-1.5 text-slate-400">{c.notes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {lat.members_3d.some((m) => m.tension_only) && (
            <div className="border border-slate-800 rounded overflow-x-auto max-h-44 overflow-y-auto">
              <table className="w-full text-[10.5px]">
                <thead className="bg-slate-800/80 text-slate-300 sticky top-0">
                  <tr>
                    <th className="text-left px-2 py-1">Rod</th>
                    <th className="text-center px-2 py-1">Bay</th>
                    <th className="text-center px-2 py-1">State ({bracingWindDir === 'pos_z' ? 'WL+Z' : 'WL-Z'})</th>
                    <th className="text-right px-2 py-1">WL+Z (kN)</th>
                    <th className="text-right px-2 py-1">WL-Z (kN)</th>
                    <th className="text-right px-2 py-1">Peak D/C</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {lat.members_3d
                    .filter((m) => m.tension_only)
                    .map((m, idx) => {
                      const st = bracingWindDir === 'neg_z' ? (m.state_neg_z ?? m.state) : m.state;
                      const isSlack = st === 'slack';
                      return (
                        <tr key={m.label || idx} className={isSlack ? 'opacity-55' : ''}>
                          <td className="px-2 py-1 text-slate-200 font-medium">{m.label || `${m.kind} #${idx + 1}`}</td>
                          <td className="px-2 py-1 text-center font-mono text-slate-400">{(m.bay_index ?? 0) + 1}</td>
                          <td className="px-2 py-1 text-center">
                            <span
                              className={`px-1.5 py-0.5 rounded text-[9.5px] font-semibold ${
                                isSlack
                                  ? 'bg-slate-800 text-slate-400 border border-slate-700'
                                  : 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/40'
                              }`}
                            >
                              {isSlack ? 'SLACK' : 'TENSION'}
                            </span>
                          </td>
                          <td className="px-2 py-1 text-right font-mono">{(m.axial_kn ?? 0).toFixed(2)}</td>
                          <td className="px-2 py-1 text-right font-mono">{(m.axial_neg_z_kn ?? 0).toFixed(2)}</td>
                          <td className="px-2 py-1 text-right font-mono">{(m.dc_ratio ?? 0).toFixed(3)}</td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {sub === 'foundation' && fdn && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
          <div className="lg:col-span-4 bg-slate-950/60 border border-slate-800 rounded p-2.5 space-y-2">
            <div className="flex items-center justify-between">
              <Pill status={fdn.status} />
              <span className="text-slate-300"><b>{fdn.num_main_footings}</b> Main Footings</span>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-0.5 text-[10px]">
                <span className="text-slate-400">Soil SBC (kPa)</span>
                <input
                  type="number"
                  step={10}
                  value={fCfg.sbc_kpa}
                  onChange={(e) => updateModel((m) => ({ ...m, foundation_config: { ...fCfg, sbc_kpa: Number(e.target.value) } }))}
                  className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1 text-[11px]"
                />
              </label>
              <label className="flex flex-col gap-0.5 text-[10px]">
                <span className="text-slate-400">Depth Df (mm)</span>
                <input
                  type="number"
                  step={150}
                  value={fCfg.foundation_depth_mm}
                  onChange={(e) => updateModel((m) => ({ ...m, foundation_config: { ...fCfg, foundation_depth_mm: Number(e.target.value) } }))}
                  className="bg-slate-800 border border-slate-700 rounded px-1.5 py-1 text-[11px]"
                />
              </label>
            </div>
            <div className="text-[10px] text-slate-300 space-y-0.5">
              <div>Pad: <b className="font-mono text-sky-300">{(fdn.footing_length_mm / 1000).toFixed(2)}×{(fdn.footing_width_mm / 1000).toFixed(2)}×{(fdn.footing_thickness_mm / 1000).toFixed(2)} m</b></div>
              <div>Pedestal: <b className="font-mono">{fdn.pedestal_width_mm}×{fdn.pedestal_length_mm}×{fdn.pedestal_height_mm} mm</b></div>
              <div>Concrete: <b className="text-emerald-300">{fdn.total_concrete_m3.toFixed(2)} m³</b> · Rebar: <b className="text-amber-300">{fdn.total_rebar_kg.toFixed(0)} kg</b></div>
              <div>Mesh: <span className="text-slate-400">{fdn.main_rebar_spec}</span></div>
            </div>
          </div>
          <div className="lg:col-span-8 border border-slate-800 rounded overflow-hidden">
            <table className="w-full">
              <thead className="bg-slate-800/80 text-slate-300">
                <tr>
                  <th className="text-left px-2 py-1.5">Geotechnical / Stability Check</th>
                  <th className="text-right px-2 py-1.5">Demand</th>
                  <th className="text-right px-2 py-1.5">Allowable</th>
                  <th className="text-right px-2 py-1.5">D/C</th>
                  <th className="text-center px-2 py-1.5">Status</th>
                  <th className="text-left px-2 py-1.5">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {fdn.checks.map((c) => (
                  <tr key={c.check_name}>
                    <td className="px-2 py-1.5 font-medium text-slate-200">{c.check_name}</td>
                    <td className="px-2 py-1.5 text-right font-mono">{c.demand} {c.unit}</td>
                    <td className="px-2 py-1.5 text-right font-mono">{c.capacity} {c.unit}</td>
                    <td className="px-2 py-1.5 text-right font-mono font-semibold">{c.ratio.toFixed(3)}</td>
                    <td className="px-2 py-1.5 text-center"><Pill status={c.status} /></td>
                    <td className="px-2 py-1.5 text-slate-400">{c.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {sub === 'full_bom' && fb && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-950/60 border border-slate-800 rounded px-3 py-1.5">
            <div className="flex flex-wrap gap-4">
              <span>Total Steel: <b className="text-sky-300 font-mono">{(fb.total_steel_kg / 1000).toFixed(2)} MT</b> ({fb.overall_steel_rate_kg_m2.toFixed(1)} kg/m²)</span>
              <span>Sheeting: <b className="text-slate-200 font-mono">{(fb.roof_sheeting_area_m2 + fb.wall_sheeting_area_m2).toFixed(0)} m²</b></span>
              <span>Concrete: <b className="text-slate-200 font-mono">{fb.total_concrete_m3.toFixed(1)} m³</b></span>
              <span>Est. Total: <b className="text-emerald-400 font-mono">{fb.est_total_cost.toLocaleString()} {fb.currency}</b></span>
            </div>
            <div className="flex items-center gap-2 text-[10px]">
              <label className="flex items-center gap-1">
                <span className="text-slate-400">Steel/kg:</span>
                <input
                  type="number"
                  className="w-16 bg-slate-800 border border-slate-700 rounded px-1 py-0.5"
                  value={cCfg.primary_steel_rate_per_kg}
                  onChange={(e) => updateModel((m) => ({ ...m, costing_config: { ...cCfg, primary_steel_rate_per_kg: Number(e.target.value) } }))}
                />
              </label>
              <label className="flex items-center gap-1">
                <span className="text-slate-400">Sheet/m²:</span>
                <input
                  type="number"
                  className="w-16 bg-slate-800 border border-slate-700 rounded px-1 py-0.5"
                  value={cCfg.sheeting_rate_per_m2}
                  onChange={(e) => updateModel((m) => ({ ...m, costing_config: { ...cCfg, sheeting_rate_per_m2: Number(e.target.value) } }))}
                />
              </label>
            </div>
          </div>
          <table className="w-full border border-slate-800">
            <thead className="bg-slate-800/80 text-slate-300">
              <tr>
                <th className="text-left px-2 py-1">Category</th>
                <th className="text-left px-2 py-1">Item</th>
                <th className="text-left px-2 py-1">Spec</th>
                <th className="text-right px-2 py-1">Qty</th>
                <th className="text-right px-2 py-1">Rate ({fb.currency})</th>
                <th className="text-right px-2 py-1">Est. Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {fb.items.map((it) => (
                <tr key={it.item} className="hover:bg-slate-800/30">
                  <td className="px-2 py-1 uppercase text-[10px] text-sky-400 font-semibold">{it.category}</td>
                  <td className="px-2 py-1 text-slate-200">{it.item}</td>
                  <td className="px-2 py-1 text-slate-400">{it.spec}</td>
                  <td className="px-2 py-1 text-right font-mono">{it.qty.toLocaleString()} {it.unit}</td>
                  <td className="px-2 py-1 text-right font-mono text-slate-400">{it.unit_rate.toLocaleString()}</td>
                  <td className="px-2 py-1 text-right font-mono font-semibold text-emerald-300">{it.est_cost.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
