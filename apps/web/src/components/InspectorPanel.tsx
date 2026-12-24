import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, Undo2, XCircle } from 'lucide-react';
import { useAppStore } from '../store';
import { CodesAndModulesTab } from './CodesAndModulesTab';
import { ConnectionsTab } from './ConnectionsTab';
import { CostOptimizerBar } from './CostOptimizerBar';
import { GMatrixProTab } from './GMatrixProTab';
import { ModalTab } from './ModalTab';
import { NestingQuoteTab } from './NestingQuoteTab';
import { ValidationTab } from './ValidationTab';
import { WarehouseTab } from './WarehouseTab';

const Badge: React.FC<{ status: 'PASS' | 'FAIL' | 'WARN' }> = ({ status }) => {
  if (status === 'PASS') {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
        <CheckCircle2 className="w-3 h-3" /> PASS
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-red-500/15 text-red-400 border border-red-500/30">
      <XCircle className="w-3 h-3" /> FAIL
    </span>
  );
};

export const InspectorPanel: React.FC = () => {
  const {
    result,
    activeTab,
    setActiveTab,
    selectedStationId,
    setSelectedStationId,
    optimization,
    previousModel,
    undoOptimization,
  } = useAppStore();
  const [memberFilter, setMemberFilter] = useState<'all' | 'fail' | 'stiffener'>('all');
  const [showNotices, setShowNotices] = useState(false);

  const noticeTip = (msg: string): string => {
    const low = msg.toLowerCase();
    if (low.includes('sway-sensitive') || low.includes('alpha_cr')) {
      return 'Normal for slender PEB frames. P-Delta amplification is active. To stiffen the frame, deepen the column/haunch section, use Fixed bases, or run Optimize.';
    }
    if (low.includes('did not converge')) {
      return 'Try increasing column/rafter depths or switching base condition from Pinned to Fixed to improve lateral stiffness.';
    }
    if (low.includes('singular') || low.includes('buckling')) {
      return 'Frame is laterally unstable under factored loads — increase member sizes or add interior columns/bracing immediately.';
    }
    return 'Review governing load combinations and section capacities in Station Trace.';
  };

  if (!result) return null;

  const filteredMembers = result.member_summaries.filter((ms) => {
    if (memberFilter === 'fail') return ms.status === 'FAIL';
    if (memberFilter === 'stiffener') return ms.requires_web_stiffener;
    return true;
  });

  const selectedStation =
    result.station_results.find((s) => s.sub_element_id === selectedStationId) || result.station_results[0];

  const tabs: { id: typeof activeTab; label: string }[] = [
    { id: 'summary', label: 'Summary & Members' },
    { id: 'trace', label: `Station Trace (${selectedStation?.sub_element_id ?? ''})` },
    { id: 'connections', label: `Connections (${result.connections ? result.connections.status : '—'})` },
    { id: 'warehouse', label: `Bracing, Footings & Cost` },
    { id: 'pro', label: `3D Warping, LGSF & Batch` },
    { id: 'bom', label: `Plate BOM (${result.bom.total_primary_weight_kg > 0 ? (result.bom.total_primary_weight_kg / 1000).toFixed(2) + ' MT' : ''})` },
    { id: 'optimizer', label: 'Optimizer Log' },
    { id: 'modules', label: 'Codes, Purlins & Joists (11)' },
    { id: 'validation', label: 'Validation & STAAD' },
    { id: 'nesting', label: 'Nesting & Quote' },
    { id: 'modal', label: 'Modal & Modes' },
  ];

  return (
    <div className="h-64 shrink-0 bg-slate-900 border-t border-slate-800 flex flex-col">
      <div className="flex items-center justify-between border-b border-slate-800 px-3">
        <div className="flex items-center gap-1 overflow-x-auto whitespace-nowrap">
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              className={`px-3 py-2 text-xs font-medium border-b-2 transition ${
                activeTab === t.id ? 'border-sky-500 text-sky-300' : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
        {result.solver_warnings.length > 0 && (
          <div className="relative shrink-0">
            <button
              onClick={() => setShowNotices((v) => !v)}
              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/35 text-[11px] font-medium text-amber-300 transition"
            >
              <AlertTriangle className="w-3.5 h-3.5" /> {result.solver_warnings.length} notice(s)
            </button>
            {showNotices && (
              <div className="absolute right-0 bottom-full mb-1.5 w-80 max-h-56 overflow-y-auto bg-slate-950 border border-amber-500/40 rounded-lg shadow-2xl p-2.5 z-30 text-[11px] space-y-2">
                <div className="flex items-center justify-between border-b border-slate-800 pb-1">
                  <span className="font-semibold text-amber-300">Solver Engineering Notices</span>
                  <button onClick={() => setShowNotices(false)} className="text-slate-400 hover:text-white text-sm leading-none px-1">×</button>
                </div>
                {result.solver_warnings.map((w, i) => (
                  <div key={i} className="space-y-0.5 border-b border-slate-800/60 pb-1.5 last:border-0 last:pb-0">
                    <div className="text-amber-100 font-medium">{w}</div>
                    <div className="text-[10px] text-slate-400">{noticeTip(w)}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="flex-1 overflow-auto p-3 text-xs">
        {activeTab === 'summary' && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
            {/* Load & Buckling Meta */}
            <div className="space-y-2">
              <div className="bg-slate-950/60 border border-slate-800 rounded p-2.5 space-y-1 text-[11px]">
                <div className="font-semibold text-sky-300 mb-1">IS 875 Wind & IS 1893 Seismic</div>
                <div className="flex justify-between"><span className="text-slate-400">Design Wind Vz / pd:</span><span>{result.wind_summary.vz_mps} m/s | {result.wind_summary.pd_kpa} kPa</span></div>
                <div className="flex justify-between"><span className="text-slate-400">Cpi Values:</span><span>{result.wind_summary.cpi_values.join(', ')}</span></div>
                <div className="flex justify-between"><span className="text-slate-400">Seismic Zone / Ah:</span><span>{result.seismic_summary.zone} | {result.seismic_summary.ah}</span></div>
                <div className="flex justify-between"><span className="text-slate-400">Base Shear Vb:</span><span>{result.seismic_summary.base_shear_kn} kN</span></div>
                <div className="flex justify-between"><span className="text-slate-400">Buckling Factor α_cr:</span><span className="text-amber-300">{result.elastic_critical_factor ?? '—'}</span></div>
              </div>
              <div className="bg-slate-950/60 border border-slate-800 rounded p-2.5 space-y-1 text-[11px]">
                <div className="font-semibold text-emerald-300 mb-1">Serviceability (IS 800 Table 6)</div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Eave Sway:</span>
                  <span>{result.serviceability.eave_sway_mm} / {result.serviceability.allowable_sway_mm} mm ({(result.serviceability.sway_ratio * 100).toFixed(0)}%)</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Apex Defl.:</span>
                  <span>{result.serviceability.apex_deflection_mm} / {result.serviceability.allowable_roof_deflection_mm} mm ({(result.serviceability.roof_deflection_ratio * 100).toFixed(0)}%)</span>
                </div>
              </div>
            </div>

            {/* Member Summary Table with Filter + Check-Mode Review Sign-Off */}
            <div className="lg:col-span-2 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1 text-[10px]">
                  {[
                    { id: 'all', label: `All (${result.member_summaries.length})` },
                    { id: 'fail', label: `FAIL Only (${result.member_summaries.filter((m) => m.status === 'FAIL').length})` },
                    { id: 'stiffener', label: `Stiffener Check (${result.member_summaries.filter((m) => m.requires_web_stiffener).length})` },
                  ].map((f) => (
                    <button
                      key={f.id}
                      onClick={() => setMemberFilter(f.id as typeof memberFilter)}
                      className={`px-2 py-0.5 rounded border transition ${
                        memberFilter === f.id
                          ? f.id === 'fail'
                            ? 'bg-red-500/20 border-red-500/60 text-red-300'
                            : 'bg-sky-500/20 border-sky-500/60 text-sky-300'
                          : 'bg-slate-800/60 border-slate-700 text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="border border-slate-800 rounded overflow-hidden">
                <table className="w-full text-[11px]">
                  <thead className="bg-slate-800/80 text-slate-300">
                    <tr>
                      <th className="text-left px-2 py-1.5">Member</th>
                      <th className="text-left px-2 py-1.5">Role</th>
                      <th className="text-left px-2 py-1.5">Governing Combo</th>
                      <th className="text-left px-2 py-1.5">Check</th>
                      <th className="text-right px-2 py-1.5">D/C</th>
                      <th className="text-right px-2 py-1.5">Wt (kg)</th>
                      <th className="text-center px-2 py-1.5">Stiffener</th>
                      <th className="text-center px-2 py-1.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {filteredMembers.length === 0 ? (
                      <tr>
                        <td colSpan={8} className="px-3 py-4 text-center text-slate-400">
                          No members match the selected filter.
                        </td>
                      </tr>
                    ) : (
                      filteredMembers.map((ms) => (
                        <tr
                          key={ms.member_id}
                          onClick={() => {
                            const firstSt = result.station_results.find((s) => s.member_id === ms.member_id);
                            if (firstSt) setSelectedStationId(firstSt.sub_element_id);
                          }}
                          className="hover:bg-slate-800/50 cursor-pointer"
                        >
                          <td className="px-2 py-1.5 font-mono text-sky-300">{ms.member_id}</td>
                          <td className="px-2 py-1.5 text-slate-300">{ms.role}</td>
                          <td className="px-2 py-1.5 text-slate-400">{ms.governing_combo}</td>
                          <td className="px-2 py-1.5 text-slate-300">{ms.governing_check}</td>
                          <td className="px-2 py-1.5 text-right font-mono font-semibold">{ms.max_ratio.toFixed(3)}</td>
                          <td className="px-2 py-1.5 text-right font-mono text-slate-300">{ms.mass_kg.toFixed(1)}</td>
                          <td className="px-2 py-1.5 text-center text-amber-300">{ms.requires_web_stiffener ? 'Check' : '—'}</td>
                          <td className="px-2 py-1.5 text-center"><Badge status={ms.status} /></td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'trace' && selectedStation && (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-4 text-[11px] bg-slate-950/60 border border-slate-800 rounded px-3 py-1.5">
              <span><b>Station:</b> <span className="font-mono text-sky-300">{selectedStation.sub_element_id}</span> ({selectedStation.role})</span>
              <span><b>Web Depth:</b> {selectedStation.d_mid_mm} mm</span>
              <span><b>Class:</b> <span className="uppercase text-amber-300">{selectedStation.section_class}</span></span>
              <span><b>Governing:</b> {selectedStation.governing_combo}</span>
              <span><b>N:</b> {(selectedStation.axial_n / 1000).toFixed(1)} kN</span>
              <span><b>V:</b> {(selectedStation.shear_n / 1000).toFixed(1)} kN</span>
              <span><b>M:</b> {(selectedStation.moment_nmm / 1e6).toFixed(1)} kN·m</span>
            </div>
            <table className="w-full text-[11px] border border-slate-800 rounded overflow-hidden">
              <thead className="bg-slate-800/80 text-slate-300">
                <tr>
                  <th className="text-left px-2 py-1.5">Design Check</th>
                  <th className="text-left px-2 py-1.5">Code Clause</th>
                  <th className="text-right px-2 py-1.5">Demand</th>
                  <th className="text-right px-2 py-1.5">Capacity</th>
                  <th className="text-right px-2 py-1.5">D/C</th>
                  <th className="text-center px-2 py-1.5">Status</th>
                  <th className="text-left px-2 py-1.5">Trace / Taper Note</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {selectedStation.checks.map((c) => (
                  <tr key={c.check_name} className="hover:bg-slate-800/30">
                    <td className="px-2 py-1.5 font-medium text-slate-200">{c.check_name}</td>
                    <td className="px-2 py-1.5 font-mono text-sky-300">{c.clause}</td>
                    <td className="px-2 py-1.5 text-right font-mono">{c.demand} {c.unit}</td>
                    <td className="px-2 py-1.5 text-right font-mono">{c.capacity} {c.unit}</td>
                    <td className="px-2 py-1.5 text-right font-mono font-semibold">{c.ratio.toFixed(3)}</td>
                    <td className="px-2 py-1.5 text-center"><Badge status={c.status} /></td>
                    <td className="px-2 py-1.5 text-slate-400">{c.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {activeTab === 'bom' && (
          <div className="space-y-2">
            <div className="flex flex-wrap gap-4 text-[11px] text-slate-300">
              <span><b>Frames:</b> {result.bom.num_frames}</span>
              <span><b>Wt / Frame:</b> {result.bom.frame_weight_kg.toFixed(1)} kg</span>
              <span><b>Total Primary:</b> {(result.bom.total_primary_weight_kg / 1000).toFixed(2)} MT</span>
              <span><b>Steel Rate:</b> {result.bom.kg_per_m2_plan.toFixed(2)} kg/m² plan</span>
              <span><b>Paint Area:</b> {result.bom.total_surface_area_m2.toFixed(1)} m²</span>
            </div>
            <table className="w-full text-[11px] border border-slate-800">
              <thead className="bg-slate-800/80 text-slate-300">
                <tr>
                  <th className="text-left px-2 py-1">Mark</th>
                  <th className="text-left px-2 py-1">Role</th>
                  <th className="text-left px-2 py-1">Plate</th>
                  <th className="text-center px-2 py-1">Grade</th>
                  <th className="text-right px-2 py-1">Thk</th>
                  <th className="text-right px-2 py-1">W1/W2 (mm)</th>
                  <th className="text-right px-2 py-1">Len (mm)</th>
                  <th className="text-right px-2 py-1">Total Qty</th>
                  <th className="text-right px-2 py-1">Total Wt (kg)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {result.bom.items.map((it) => (
                  <tr key={it.mark} className="hover:bg-slate-800/40">
                    <td className="px-2 py-1 font-mono text-sky-300">{it.mark}</td>
                    <td className="px-2 py-1 text-slate-300">{it.member_role}</td>
                    <td className="px-2 py-1 text-slate-400">{it.plate_type}</td>
                    <td className="px-2 py-1 text-center">{it.grade}</td>
                    <td className="px-2 py-1 text-right font-mono">{it.thickness_mm}</td>
                    <td className="px-2 py-1 text-right font-mono">{it.width_start_mm}/{it.width_end_mm}</td>
                    <td className="px-2 py-1 text-right font-mono">{it.length_mm}</td>
                    <td className="px-2 py-1 text-right font-mono">{it.total_qty}</td>
                    <td className="px-2 py-1 text-right font-mono font-semibold">{it.total_weight_kg.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {activeTab === 'optimizer' && (
          <div className="space-y-2.5">
            <CostOptimizerBar />
            {!optimization ? (
              <div className="text-slate-400 py-3 text-center">
                Click <b className="text-sky-300">Optimize</b> in the top bar for fast frame-weight optimization, or <b className="text-emerald-300">Optimize Total Cost</b> above.
              </div>
            ) : (
              <>
                <div className="flex items-center justify-between bg-slate-950/60 border border-slate-800 rounded px-3 py-2 text-[11px]">
                  <div className="flex gap-5">
                    <span>Initial: <b>{optimization.initial_frame_weight_kg.toFixed(1)} kg</b></span>
                    <span>Optimized: <b className="text-emerald-400">{optimization.optimized_frame_weight_kg.toFixed(1)} kg</b></span>
                    <span>Savings: <b className="text-emerald-400">{optimization.savings_kg.toFixed(1)} kg ({optimization.savings_percent}%)</b></span>
                    <span>Iterations: <b>{optimization.iterations_run}</b></span>
                  </div>
                  {previousModel && (
                    <button
                      onClick={undoOptimization}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-600"
                    >
                      <Undo2 className="w-3 h-3" /> Revert
                    </button>
                  )}
                </div>
                <table className="w-full text-[11px] border border-slate-800">
                  <thead className="bg-slate-800/80 text-slate-300">
                    <tr>
                      <th className="text-center px-2 py-1">#</th>
                      <th className="text-left px-2 py-1">Action</th>
                      <th className="text-right px-2 py-1">Frame Wt (kg)</th>
                      <th className="text-right px-2 py-1">Strength D/C</th>
                      <th className="text-right px-2 py-1">Service D/C</th>
                      <th className="text-center px-2 py-1">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {optimization.history.map((h) => (
                      <tr key={h.iteration}>
                        <td className="px-2 py-1 text-center font-mono text-slate-400">{h.iteration}</td>
                        <td className="px-2 py-1 text-slate-200">{h.action}</td>
                        <td className="px-2 py-1 text-right font-mono">{h.frame_weight_kg.toFixed(1)}</td>
                        <td className="px-2 py-1 text-right font-mono">{h.max_strength_ratio.toFixed(3)}</td>
                        <td className="px-2 py-1 text-right font-mono">{h.max_serviceability_ratio.toFixed(3)}</td>
                        <td className="px-2 py-1 text-center"><Badge status={h.status} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </div>
        )}
        {activeTab === 'connections' && <ConnectionsTab />}
        {activeTab === 'warehouse' && <WarehouseTab />}
        {activeTab === 'pro' && <GMatrixProTab />}
        {activeTab === 'modules' && <CodesAndModulesTab />}
        {activeTab === 'validation' && <ValidationTab />}
        {activeTab === 'nesting' && <NestingQuoteTab />}
        {activeTab === 'modal' && <ModalTab />}
      </div>
    </div>
  );
};
