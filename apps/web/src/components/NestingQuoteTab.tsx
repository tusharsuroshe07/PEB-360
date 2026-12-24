import React, { useState } from 'react';
import { ChevronLeft, ChevronRight, Download, Layers, Play, Receipt } from 'lucide-react';
import { downloadNestingCsvApi, downloadQuotePdfApi, fetchPlateNestingApi } from '../api';
import { useAppStore } from '../store';
import type { PlateNestingResult } from '../types';

const STOCK_PRESETS: Array<{ label: string; w: number; l: number }> = [
  { label: '2500 × 12000 mm (Std PEB)', w: 2500, l: 12000 },
  { label: '2000 × 6000 mm (Mid Sheet)', w: 2000, l: 6000 },
  { label: '1500 × 6000 mm (Compact)', w: 1500, l: 6000 },
];

export const NestingQuoteTab: React.FC = () => {
  const { model, result } = useAppStore();
  const [stockIdx, setStockIdx] = useState(0);
  const [nesting, setNesting] = useState<PlateNestingResult | null>(null);
  const [selectedThk, setSelectedThk] = useState<number>(0);
  const [sheetIdx, setSheetIdx] = useState<number>(0);
  const [busy, setBusy] = useState(false);
  const [quoting, setQuoting] = useState(false);
  const [csvBusy, setCsvBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  if (!model || !result) return null;

  const stock = STOCK_PRESETS[stockIdx];

  const runNesting = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await fetchPlateNestingApi(model, stock.w, stock.l, 6);
      setNesting(r);
      setSelectedThk(0);
      setSheetIdx(0);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Plate nesting failed');
    } finally {
      setBusy(false);
    }
  };

  const downloadCsv = async () => {
    setCsvBusy(true);
    setErr(null);
    try {
      await downloadNestingCsvApi(model, stock.w, stock.l, 6);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'CSV export failed');
    } finally {
      setCsvBusy(false);
    }
  };

  const downloadQuote = async () => {
    setQuoting(true);
    setErr(null);
    try {
      const cap = (window as unknown as Record<string, (() => string) | undefined>).__PEB_CAPTURE_3D__;
      const snap = cap ? cap() : null;
      await downloadQuotePdfApi(model, snap, stock.w, stock.l);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Quote PDF failed');
    } finally {
      setQuoting(false);
    }
  };

  const previewRow = nesting?.by_thickness[selectedThk] ?? nesting?.by_thickness[0] ?? null;
  const sheetList = previewRow?.sheets?.length
    ? previewRow.sheets
    : previewRow?.preview_sheet
      ? [previewRow.preview_sheet]
      : [];
  const safeSheetIdx = Math.min(sheetIdx, Math.max(0, sheetList.length - 1));
  const sheet = sheetList[safeSheetIdx] ?? null;

  return (
    <div className="space-y-2.5 text-[11px]">
      <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-950/60 border border-slate-800 rounded p-2">
        <div className="flex items-center gap-2">
          <Layers className="w-4 h-4 text-cyan-400" />
          <div>
            <div className="font-semibold text-white">Maximal-Rectangles Plate Nesting &amp; Client Quotation PDF</div>
            <div className="text-[10px] text-slate-400">
              Cross-sheet BSSF packing with 90° rotation &amp; head-to-tail tapered web pairing to cut plasma scrap.
            </div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <select
            value={stockIdx}
            onChange={(e) => setStockIdx(Number(e.target.value))}
            className="bg-slate-800 text-[11px] text-slate-200 border border-slate-700 rounded px-2 py-1 focus:outline-none focus:border-sky-500"
          >
            {STOCK_PRESETS.map((sp, i) => (
              <option key={sp.label} value={i}>
                {sp.label}
              </option>
            ))}
          </select>
          <button
            onClick={() => void runNesting()}
            disabled={busy}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sky-500 hover:bg-sky-400 disabled:opacity-50 text-slate-950 font-semibold"
          >
            <Play className="w-3 h-3" /> {busy ? 'Nesting...' : 'Run Nesting'}
          </button>
          <button
            onClick={() => void downloadCsv()}
            disabled={csvBusy || !nesting}
            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 font-semibold disabled:opacity-40"
          >
            <Download className="w-3 h-3" /> {csvBusy ? '...' : 'Cut-List CSV'}
          </button>
          <button
            onClick={() => void downloadQuote()}
            disabled={quoting}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-cyan-600/20 hover:bg-cyan-600/30 border border-cyan-500/40 text-cyan-300 font-semibold disabled:opacity-50"
          >
            <Receipt className="w-3 h-3" /> {quoting ? 'Building...' : 'Quote PDF (3D Snapshot)'}
          </button>
        </div>
      </div>

      {err && <div className="text-red-300 bg-red-950/50 border border-red-800 rounded px-2 py-1">{err}</div>}

      {nesting ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-2.5">
          <div className="lg:col-span-2 space-y-2">
            <div className="flex flex-wrap items-center gap-3 px-2.5 py-1.5 bg-slate-950/50 border border-slate-800 rounded">
              <span className="text-slate-400">Sheets: <b className="font-mono text-white">{nesting.total_sheets}</b></span>
              <span className="text-slate-400">Net: <b className="font-mono text-emerald-300">{(nesting.total_net_kg / 1000).toFixed(2)} MT</b></span>
              <span className="text-slate-400">Gross PO: <b className="font-mono text-sky-300">{(nesting.total_gross_kg / 1000).toFixed(2)} MT</b></span>
              <span className="text-slate-400">Scrap: <b className="font-mono text-amber-300">{nesting.overall_scrap_pct.toFixed(1)}%</b> <span className="text-slate-500">(vs {nesting.naive_scrap_pct_est.toFixed(1)}% naive)</span></span>
              {nesting.pairing_savings_kg > 0 && (
                <span className="text-emerald-400 font-semibold">Saved {(nesting.pairing_savings_kg / 1000).toFixed(2)} MT</span>
              )}
            </div>

            <div className="overflow-x-auto border border-slate-800 rounded">
              <table className="w-full text-left border-collapse">
                <thead className="bg-slate-950 text-slate-400 text-[10px] uppercase">
                  <tr>
                    <th className="py-1.5 px-2">Thk</th>
                    <th className="py-1.5 px-2">Grade</th>
                    <th className="py-1.5 px-2 text-right">Pieces</th>
                    <th className="py-1.5 px-2 text-right">Paired</th>
                    <th className="py-1.5 px-2 text-right">Sheets</th>
                    <th className="py-1.5 px-2 text-right">Net (kg)</th>
                    <th className="py-1.5 px-2 text-right">Gross (kg)</th>
                    <th className="py-1.5 px-2 text-right">Scrap %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {nesting.by_thickness.map((row, idx) => (
                    <tr
                      key={`${row.thickness_mm}_${row.grade}`}
                      onClick={() => {
                        setSelectedThk(idx);
                        setSheetIdx(0);
                      }}
                      className={`cursor-pointer hover:bg-slate-800/50 ${idx === selectedThk ? 'bg-sky-500/10' : ''}`}
                    >
                      <td className="py-1 px-2 font-mono text-white">{row.thickness_mm} mm</td>
                      <td className="py-1 px-2 text-slate-300">{row.grade}</td>
                      <td className="py-1 px-2 text-right font-mono">{row.pieces_count}</td>
                      <td className="py-1 px-2 text-right font-mono text-cyan-300">{row.paired_web_groups}</td>
                      <td className="py-1 px-2 text-right font-mono font-semibold text-white">{row.sheets_required}</td>
                      <td className="py-1 px-2 text-right font-mono text-emerald-300">{row.net_weight_kg.toFixed(0)}</td>
                      <td className="py-1 px-2 text-right font-mono text-sky-300">{row.gross_stock_weight_kg.toFixed(0)}</td>
                      <td className="py-1 px-2 text-right font-mono text-amber-300">{row.scrap_pct.toFixed(1)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Interactive Multi-Sheet SVG Layout Preview */}
          <div className="bg-slate-950/60 border border-slate-800 rounded p-2 flex flex-col">
            <div className="flex items-center justify-between gap-1 mb-1.5">
              <span className="font-semibold text-slate-200 text-[10px] uppercase">
                Sheet #{sheet?.sheet_index ?? 1}/{sheetList.length || 1} ({previewRow ? `${previewRow.thickness_mm} mm` : ''})
              </span>
              <div className="flex items-center gap-1">
                {sheet && (
                  <span className="text-[10px] text-slate-400 font-mono mr-1">
                    {sheet.used_area_pct}% used
                  </span>
                )}
                {sheetList.length > 1 && (
                  <>
                    <button
                      onClick={() => setSheetIdx((i) => Math.max(0, i - 1))}
                      disabled={safeSheetIdx === 0}
                      className="p-0.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-30"
                      title="Previous sheet"
                    >
                      <ChevronLeft className="w-3 h-3" />
                    </button>
                    <button
                      onClick={() => setSheetIdx((i) => Math.min(sheetList.length - 1, i + 1))}
                      disabled={safeSheetIdx >= sheetList.length - 1}
                      className="p-0.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-30"
                      title="Next sheet"
                    >
                      <ChevronRight className="w-3 h-3" />
                    </button>
                  </>
                )}
              </div>
            </div>
            {sheet ? (
              <svg
                viewBox={`0 0 ${sheet.stock_length_mm} ${sheet.stock_width_mm}`}
                className="w-full flex-1 min-h-[100px] bg-slate-900 border border-slate-700 rounded"
              >
                {sheet.placements.map((p, i) => (
                  <g key={i}>
                    <rect
                      x={p.x_mm}
                      y={p.y_mm}
                      width={Math.max(40, p.length_mm)}
                      height={Math.max(40, p.width_mm)}
                      fill={p.paired_taper ? '#0284c7' : p.plate_type === 'web' ? '#10b981' : '#f59e0b'}
                      fillOpacity={0.8}
                      stroke="#0f172a"
                      strokeWidth={24}
                    >
                      <title>{`${p.mark} (${p.length_mm}×${p.width_mm} mm${p.rotated ? ', rot 90°' : ''})`}</title>
                    </rect>
                  </g>
                ))}
              </svg>
            ) : (
              <div className="text-slate-500 text-[10px]">No sheet preview available</div>
            )}
            <div className="flex items-center gap-3 mt-1.5 text-[9px] text-slate-400">
              <span className="flex items-center gap-1"><i className="w-2 h-2 bg-sky-500 inline-block" /> Paired Web</span>
              <span className="flex items-center gap-1"><i className="w-2 h-2 bg-emerald-500 inline-block" /> Single Web</span>
              <span className="flex items-center gap-1"><i className="w-2 h-2 bg-amber-500 inline-block" /> Flange</span>
            </div>
          </div>
        </div>
      ) : (
        <div className="text-slate-400 bg-slate-950/40 border border-dashed border-slate-800 rounded p-3">
          Select a commercial steel mother-plate size and click <b className="text-sky-300">Run Nesting</b> to calculate sheets required, gross PO tonnage, scrap %, and preview every sheet layout. Use <b className="text-cyan-300">Quote PDF</b> to export a client proposal with the live 3D snapshot.
        </div>
      )}
    </div>
  );
};
