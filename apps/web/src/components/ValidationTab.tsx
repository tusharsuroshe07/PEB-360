import React, { useState } from 'react';
import { CheckCircle2, FileCode2, Play, ShieldCheck, XCircle } from 'lucide-react';
import { downloadExport, fetchValidationReportApi } from '../api';
import { useAppStore } from '../store';
import type { ValidationReport } from '../types';

export const ValidationTab: React.FC = () => {
  const { model } = useAppStore();
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  if (!model) return null;

  const runValidation = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await fetchValidationReportApi(model);
      setReport(r);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Validation failed');
    } finally {
      setBusy(false);
    }
  };

  const exportStaad = async () => {
    setExporting(true);
    setErr(null);
    try {
      await downloadExport('staad', model, 'model.std');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'STAAD export failed');
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-2.5 text-[11px]">
      <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-950/60 border border-slate-800 rounded p-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-400" />
          <div>
            <div className="font-semibold text-white">Engineering Verification &amp; STAAD.Pro Cross-Check</div>
            <div className="text-[10px] text-slate-400">
              Runs closed-form Euler-Bernoulli, buckling eigenvalue, AISC F1-1/DG25, and active-model static equilibrium checks live.
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => void runValidation()}
            disabled={busy}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-semibold"
          >
            <Play className="w-3 h-3" /> {busy ? 'Verifying...' : 'Run Benchmarks'}
          </button>
          <button
            onClick={() => void exportStaad()}
            disabled={exporting}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-violet-600/20 hover:bg-violet-600/30 border border-violet-500/40 text-violet-300 font-semibold disabled:opacity-50"
          >
            <FileCode2 className="w-3 h-3" /> {exporting ? 'Exporting...' : 'Export STAAD (.std)'}
          </button>
        </div>
      </div>

      {err && <div className="text-red-300 bg-red-950/50 border border-red-800 rounded px-2 py-1">{err}</div>}

      {report ? (
        <>
          <div className="flex flex-wrap items-center gap-3 px-2 py-1 bg-slate-950/40 border border-slate-800 rounded">
            <span
              className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded font-bold text-[10px] ${
                report.overall_status === 'PASS'
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                  : 'bg-red-500/20 text-red-300 border border-red-500/40'
              }`}
            >
              {report.overall_status === 'PASS' ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
              {report.overall_status} ({report.passed_count}/{report.total_count})
            </span>
            <span className="text-slate-400">
              Max Error: <b className="font-mono text-sky-300">{report.max_error_pct.toFixed(4)}%</b>
            </span>
          </div>

          <div className="overflow-x-auto border border-slate-800 rounded">
            <table className="w-full text-left border-collapse">
              <thead className="bg-slate-950 text-slate-400 text-[10px] uppercase">
                <tr>
                  <th className="py-1.5 px-2">ID</th>
                  <th className="py-1.5 px-2">Benchmark</th>
                  <th className="py-1.5 px-2">Reference Formula</th>
                  <th className="py-1.5 px-2 text-right">Computed</th>
                  <th className="py-1.5 px-2 text-right">Analytical</th>
                  <th className="py-1.5 px-2 text-right">Error %</th>
                  <th className="py-1.5 px-2 text-center">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {report.checks.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-800/40">
                    <td className="py-1 px-2 font-mono text-slate-400">{c.id}</td>
                    <td className="py-1 px-2">
                      <div className="text-slate-100 font-medium">{c.name}</div>
                      <div className="text-[10px] text-slate-500">{c.metric}{c.notes ? ` · ${c.notes}` : ''}</div>
                    </td>
                    <td className="py-1 px-2 text-slate-400 font-mono text-[10px]">{c.reference_source}</td>
                    <td className="py-1 px-2 text-right font-mono text-slate-100">
                      {c.computed} {c.unit}
                    </td>
                    <td className="py-1 px-2 text-right font-mono text-slate-300">
                      {c.expected} {c.unit}
                    </td>
                    <td className="py-1 px-2 text-right font-mono text-sky-300">
                      {c.error_pct.toFixed(4)}% <span className="text-slate-500">(≤{c.tolerance_pct}%)</span>
                    </td>
                    <td className="py-1 px-2 text-center">
                      {c.status === 'PASS' ? (
                        <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-400 text-[10px] font-bold">
                          PASS
                        </span>
                      ) : (
                        <span className="px-1.5 py-0.5 rounded bg-red-500/15 text-red-400 text-[10px] font-bold">
                          FAIL
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[10px] text-amber-300/80">{report.disclaimer}</p>
        </>
      ) : (
        <div className="text-slate-400 bg-slate-950/40 border border-dashed border-slate-800 rounded p-3">
          Click <b className="text-emerald-300">Run Benchmarks</b> to verify the live FEA solver against exact textbook formulas and audit global equilibrium on the active building. Use <b className="text-violet-300">Export STAAD (.std)</b> to cross-check tapered frames directly in STAAD.Pro.
        </div>
      )}
    </div>
  );
};
