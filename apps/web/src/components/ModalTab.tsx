import React, { useState } from 'react';
import { Activity, Play, Square } from 'lucide-react';
import { fetchModalAnalysisApi } from '../api';
import { useAppStore } from '../store';
import type { ModalAnalysisResult } from '../types';

export const ModalTab: React.FC = () => {
  const { model, activeModalMode, setActiveModalMode } = useAppStore();
  const [modalRes, setModalRes] = useState<ModalAnalysisResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  if (!model) return null;

  const runModal = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await fetchModalAnalysisApi(model, 6);
      setModalRes(r);
      if (r.modes.length > 0) setActiveModalMode(r.modes[0]);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Modal analysis failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2.5 text-[11px]">
      <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-950/60 border border-slate-800 rounded p-2">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-fuchsia-400" />
          <div>
            <div className="font-semibold text-white">Modal Eigenvalue &amp; IS 1893 Response Spectrum (SRSS)</div>
            <div className="text-[10px] text-slate-400">
              Computes exact natural periods, mass participation %, dynamic base shear, and animates 3D vibration mode shapes.
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          {activeModalMode && (
            <button
              onClick={() => setActiveModalMode(null)}
              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-slate-200 font-medium"
            >
              <Square className="w-3 h-3 text-rose-400" /> Stop 3D Mode
            </button>
          )}
          <button
            onClick={() => void runModal()}
            disabled={busy}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-fuchsia-600 hover:bg-fuchsia-500 disabled:opacity-50 text-white font-semibold"
          >
            <Play className="w-3 h-3" /> {busy ? 'Solving...' : 'Run Modal & Spectrum'}
          </button>
        </div>
      </div>

      {err && <div className="text-red-300 bg-red-950/50 border border-red-800 rounded px-2 py-1">{err}</div>}

      {modalRes ? (
        <>
          <div className="flex flex-wrap items-center gap-3 px-2.5 py-1.5 bg-slate-950/50 border border-slate-800 rounded">
            <span className="text-slate-400">T₁: <b className="font-mono text-fuchsia-300">{modalRes.fundamental_period_sec.toFixed(4)} s</b></span>
            <span className="text-slate-400">Seismic Wt: <b className="font-mono text-white">{modalRes.total_weight_kn.toFixed(1)} kN</b></span>
            <span className="text-slate-400">ΣMx: <b className="font-mono text-emerald-300">{modalRes.cumulative_mass_x_pct.toFixed(1)}%</b></span>
            <span className="text-slate-400">ΣMy: <b className="font-mono text-sky-300">{modalRes.cumulative_mass_y_pct.toFixed(1)}%</b></span>
            <span className="text-slate-400">SRSS Vb: <b className="font-mono text-amber-300">{modalRes.srss_dynamic_base_shear_kn.toFixed(2)} kN</b></span>
            <span className="text-slate-400">Static Vb: <b className="font-mono text-slate-200">{modalRes.static_base_shear_kn.toFixed(2)} kN</b></span>
            <span className="text-slate-400">Scale: <b className="font-mono text-cyan-300">{modalRes.scale_factor_applied.toFixed(2)}×</b></span>
          </div>

          <div className="overflow-x-auto border border-slate-800 rounded">
            <table className="w-full text-left border-collapse">
              <thead className="bg-slate-950 text-slate-400 text-[10px] uppercase">
                <tr>
                  <th className="py-1.5 px-2">Mode</th>
                  <th className="py-1.5 px-2 text-right">Period T (s)</th>
                  <th className="py-1.5 px-2 text-right">Freq f (Hz)</th>
                  <th className="py-1.5 px-2 text-right">Sa/g</th>
                  <th className="py-1.5 px-2 text-right">Mass X %</th>
                  <th className="py-1.5 px-2 text-right">Mass Y %</th>
                  <th className="py-1.5 px-2">Dominant Motion</th>
                  <th className="py-1.5 px-2 text-center">3D Mode</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {modalRes.modes.map((m) => {
                  const isActive = activeModalMode?.mode_number === m.mode_number;
                  return (
                    <tr key={m.mode_number} className={isActive ? 'bg-fuchsia-500/15' : 'hover:bg-slate-800/40'}>
                      <td className="py-1 px-2 font-mono font-bold text-white">M{m.mode_number}</td>
                      <td className="py-1 px-2 text-right font-mono text-fuchsia-300">{m.period_sec.toFixed(4)}</td>
                      <td className="py-1 px-2 text-right font-mono">{m.frequency_hz.toFixed(3)}</td>
                      <td className="py-1 px-2 text-right font-mono text-amber-300">{m.sa_by_g.toFixed(3)}</td>
                      <td className="py-1 px-2 text-right font-mono text-emerald-300">{m.mass_participation_x_pct.toFixed(1)}%</td>
                      <td className="py-1 px-2 text-right font-mono text-sky-300">{m.mass_participation_y_pct.toFixed(1)}%</td>
                      <td className="py-1 px-2 text-slate-300">{m.dominant_direction}</td>
                      <td className="py-1 px-2 text-center">
                        <button
                          onClick={() => setActiveModalMode(isActive ? null : m)}
                          className={`px-2 py-0.5 rounded text-[10px] font-semibold transition ${
                            isActive
                              ? 'bg-fuchsia-500 text-slate-950'
                              : 'bg-slate-800 hover:bg-slate-700 text-fuchsia-300 border border-fuchsia-500/40'
                          }`}
                        >
                          {isActive ? 'Playing' : 'Animate'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="space-y-0.5 text-[10px] text-slate-400">
            {modalRes.notes.map((n, i) => (
              <div key={i}>• {n}</div>
            ))}
          </div>
        </>
      ) : (
        <div className="text-slate-400 bg-slate-950/40 border border-dashed border-slate-800 rounded p-3">
          Click <b className="text-fuchsia-300">Run Modal &amp; Spectrum</b> to compute natural vibration modes and IS 1893 SRSS dynamic base shear, then animate any mode shape right on the 3D frame (automatically best seen in <b className="text-sky-300">Steel</b> view).
        </div>
      )}
    </div>
  );
};
