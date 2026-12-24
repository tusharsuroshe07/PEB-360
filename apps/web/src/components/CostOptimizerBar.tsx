import React, { useState } from 'react';
import { Check, DollarSign, Play } from 'lucide-react';
import { useAppStore } from '../store';

export const CostOptimizerBar: React.FC = () => {
  const { model, loadProjectModel } = useAppStore();
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<Record<string, any> | null>(null);
  const [err, setErr] = useState<string | null>(null);

  if (!model) return null;

  const runCostOpt = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await fetch('/api/v1/models/optimize-cost?max_iterations=24', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(model),
      });
      if (!r.ok) throw new Error(await r.text());
      setRes(await r.json());
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Cost optimization failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="bg-slate-950/60 border border-slate-800 rounded p-2.5 space-y-2 text-[11px]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <DollarSign className="w-4 h-4 text-emerald-400" />
          <div>
            <div className="font-semibold text-white">Whole-Building Installed Cost Optimizer</div>
            <div className="text-[10px] text-slate-400">
              Evaluates gross PO primary steel (incl. mother-plate nesting scrap) + connections + secondary + bracing + sheeting + civil.
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => void runCostOpt()}
            disabled={busy}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-semibold"
          >
            <Play className="w-3 h-3" /> {busy ? 'Optimizing Cost...' : 'Optimize Total Cost'}
          </button>
          {res?.recommended_model && (
            <button
              onClick={() => void loadProjectModel(res.recommended_model)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sky-500/20 hover:bg-sky-500/30 border border-sky-500/40 text-sky-300 font-semibold"
            >
              <Check className="w-3 h-3" /> Apply Lowest-Cost Model
            </button>
          )}
        </div>
      </div>

      {err && <div className="text-red-300 text-[10px]">{err}</div>}

      {res && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-3 px-2 py-1 bg-slate-900 border border-slate-800 rounded">
            <span className="text-slate-400">Before: <b className="font-mono text-white">{res.currency} {Number(res.baseline_total_cost).toLocaleString()}</b></span>
            <span className="text-slate-400">After: <b className="font-mono text-emerald-300">{res.currency} {Number(res.optimized_total_cost).toLocaleString()}</b></span>
            <span className="text-emerald-400 font-semibold">
              Savings: {res.currency} {Number(res.savings_amount).toLocaleString()} ({res.savings_pct}%)
            </span>
            <span className="text-slate-400">Scrap: <b className="font-mono text-amber-300">{res.baseline_scrap_pct}% → {res.optimized_scrap_pct}%</b></span>
          </div>
          <div className="overflow-x-auto border border-slate-800 rounded">
            <table className="w-full text-left border-collapse">
              <thead className="bg-slate-900 text-slate-400 text-[10px] uppercase">
                <tr>
                  <th className="py-1 px-2">Cost Category</th>
                  <th className="py-1 px-2 text-right">Before ({res.currency})</th>
                  <th className="py-1 px-2 text-right">After ({res.currency})</th>
                  <th className="py-1 px-2 text-right">Delta</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(res.breakdown ?? []).map((row: Record<string, any>) => (
                  <tr key={row.category}>
                    <td className="py-1 px-2 text-slate-200">{row.category}</td>
                    <td className="py-1 px-2 text-right font-mono text-slate-400">{Number(row.before_cost).toLocaleString()}</td>
                    <td className="py-1 px-2 text-right font-mono text-white">{Number(row.after_cost).toLocaleString()}</td>
                    <td className={`py-1 px-2 text-right font-mono ${row.delta_cost < 0 ? 'text-emerald-400' : 'text-slate-400'}`}>
                      {row.delta_cost >= 0 ? '+' : ''}{Number(row.delta_cost).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
