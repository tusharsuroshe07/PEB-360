import React, { useState } from 'react';
import { CheckCircle2, Download, RefreshCw, XCircle } from 'lucide-react';
import { useAppStore } from '../store';
import type { ConnectionJointResult } from '../types';

const Badge: React.FC<{ status: 'PASS' | 'FAIL' | 'WARN' }> = ({ status }) => {
  if (status === 'PASS') {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
        <CheckCircle2 className="w-3 h-3" /> PASS
      </span>
    );
  }
  if (status === 'WARN') {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-500/15 text-amber-300 border border-amber-500/35">
        WARN
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-red-500/15 text-red-400 border border-red-500/30">
      <XCircle className="w-3 h-3" /> FAIL
    </span>
  );
};

/** Scaled 2D SVG engineering sketch of end-plate, base-plate, gusset, or crane bracket. */
const ConnectionSketch: React.FC<{ joint: ConnectionJointResult }> = ({ joint }) => {
  if (joint.joint_type === 'gusset_bracing') {
    return (
      <svg viewBox="0 0 200 172" className="w-full h-44 bg-slate-950 border border-slate-800 rounded">
        <text x={100} y={14} textAnchor="middle" fill="#7dd3fc" fontSize="9" fontWeight="bold">
          Gusset PL {joint.plate_width_mm.toFixed(0)}×{joint.plate_height_mm.toFixed(0)}×{joint.plate_thickness_mm.toFixed(0)} mm
        </text>
        {/* Column flange */}
        <rect x={30} y={24} width={16} height={124} fill="#334155" stroke="#64748b" />
        {/* Triangular/Chamfered Gusset */}
        <polygon points="46,42 152,118 46,138" fill="#0f172a" stroke="#38bdf8" strokeWidth={1.6} />
        {/* Diagonal bracing rod */}
        <line x1={120} y1={105} x2={182} y2={38} stroke="#f59e0b" strokeWidth={5} strokeLinecap="round" />
        {/* Clevis pin */}
        <circle cx={120} cy={105} r={6} fill="#090e1a" stroke="#10b981" strokeWidth={2} />
        {/* Fillet weld ticks */}
        <line x1={46} y1={42} x2={46} y2={138} stroke="#ef4444" strokeWidth={3} strokeDasharray="4 3" />
        <text x={100} y={160} textAnchor="middle" fill="#94a3b8" fontSize="8.5" fontFamily="monospace">
          Pin Ø{joint.bolt_diameter_mm} · Weld {joint.flange_weld_mm.toFixed(0)} mm dbl fillet
        </text>
      </svg>
    );
  }

  if (joint.joint_type === 'crane_bracket') {
    return (
      <svg viewBox="0 0 200 172" className="w-full h-44 bg-slate-950 border border-slate-800 rounded">
        <text x={100} y={14} textAnchor="middle" fill="#7dd3fc" fontSize="9" fontWeight="bold">
          Crane Corbel ({joint.plate_height_mm.toFixed(0)} mm deep)
        </text>
        {/* Main column */}
        <rect x={28} y={24} width={22} height={126} fill="#334155" stroke="#64748b" />
        {/* Horizontal stiffeners */}
        <rect x={28} y={56} width={22} height={4} fill="#f59e0b" />
        <rect x={28} y={120} width={22} height={4} fill="#f59e0b" />
        {/* Tapered corbel web */}
        <polygon points="50,56 150,56 150,78 50,124" fill="#0f172a" stroke="#38bdf8" strokeWidth={1.6} />
        {/* Top flange & crane seat */}
        <rect x={50} y={52} width={104} height={6} fill="#f59e0b" />
        <rect x={112} y={36} width={14} height={16} fill="#cbd5e1" stroke="#64748b" />
        {/* Root weld */}
        <line x1={50} y1={52} x2={50} y2={124} stroke="#ef4444" strokeWidth={3} strokeDasharray="4 3" />
        <text x={100} y={160} textAnchor="middle" fill="#94a3b8" fontSize="8.5" fontFamily="monospace">
          PL {joint.plate_width_mm.toFixed(0)}×{joint.plate_thickness_mm.toFixed(0)} · Weld {joint.flange_weld_mm.toFixed(0)} mm
        </text>
      </svg>
    );
  }
  const maxDim = Math.max(joint.plate_width_mm, joint.plate_height_mm, 1);
  const scale = 128 / maxDim;
  const pw = joint.plate_width_mm * scale;
  const ph = joint.plate_height_mm * scale;
  const cx = 100;
  const cy = 84;
  const x0 = cx - pw / 2;
  const y0 = cy - ph / 2;

  const isBase = joint.joint_type === 'base_plate';
  const rows = Math.max(2, joint.bolt_rows || Math.ceil(joint.bolt_count / 2));
  const gx = (joint.gauge_mm * scale) / 2;
  const boltYs: number[] = [];
  if (rows === 2) {
    boltYs.push(y0 + ph * 0.22, y0 + ph * 0.78);
  } else {
    for (let i = 0; i < rows; i++) {
      boltYs.push(y0 + 10 + ((ph - 20) * i) / (rows - 1));
    }
  }
  const boltR = Math.max(3, Math.min(5.5, joint.bolt_diameter_mm * scale * 0.7));

  return (
    <svg viewBox="0 0 200 172" className="w-full h-44 bg-slate-950 border border-slate-800 rounded">
      {/* Plate */}
      <rect
        x={x0}
        y={y0}
        width={pw}
        height={ph}
        fill={isBase ? '#1e293b' : '#0f172a'}
        stroke="#38bdf8"
        strokeWidth={1.5}
      />
      {/* I-section footprint */}
      <rect
        x={cx - pw * 0.36}
        y={isBase ? y0 + ph * 0.16 : y0 + ph * 0.14}
        width={pw * 0.72}
        height={5}
        fill="#f59e0b"
      />
      <rect
        x={cx - pw * 0.36}
        y={isBase ? y0 + ph * 0.84 - 5 : y0 + ph * 0.86 - 5}
        width={pw * 0.72}
        height={5}
        fill="#f59e0b"
      />
      <rect
        x={cx - 2.5}
        y={isBase ? y0 + ph * 0.16 : y0 + ph * 0.14}
        width={5}
        height={isBase ? ph * 0.68 : ph * 0.72}
        fill="#fbbf24"
      />
      {/* Bolts / Anchor bolts */}
      {boltYs.map((by, i) => (
        <g key={i}>
          <circle cx={cx - Math.max(gx, pw * 0.28)} cy={by} r={boltR} fill="#090e1a" stroke="#10b981" strokeWidth={1.4} />
          <circle cx={cx + Math.max(gx, pw * 0.28)} cy={by} r={boltR} fill="#090e1a" stroke="#10b981" strokeWidth={1.4} />
        </g>
      ))}
      {/* Dimension labels */}
      <text x={cx} y={y0 + ph + 14} textAnchor="middle" fill="#94a3b8" fontSize="9" fontFamily="monospace">
        W = {joint.plate_width_mm.toFixed(0)} mm × t = {joint.plate_thickness_mm.toFixed(0)} mm
      </text>
      <text x={cx} y={12} textAnchor="middle" fill="#7dd3fc" fontSize="9" fontWeight="bold">
        {joint.bolt_count}×M{joint.bolt_diameter_mm} Gr.{joint.bolt_grade} ({isBase ? 'Anchors' : 'HSFG'})
      </text>
      <text x={x0 - 6} y={cy} textAnchor="end" fill="#94a3b8" fontSize="8" fontFamily="monospace" transform={`rotate(-90 ${x0 - 6} ${cy})`}>
        H={joint.plate_height_mm.toFixed(0)}
      </text>
    </svg>
  );
};

export const ConnectionsTab: React.FC = () => {
  const { result, model, updateModel, runAnalyze, loading } = useAppStore();
  const conn = result?.connections;
  const [selectedId, setSelectedId] = useState<string>('J_KNEE');

  if (!conn || !model) {
    return (
      <div className="text-slate-400 py-6 text-center text-xs">
        Run <b>Analyze</b> to generate bolted end-plate, weld, base-plate, and anchor-bolt designs.
      </div>
    );
  }

  const joint = conn.joints.find((j) => j.joint_id === selectedId) || conn.joints[0];
  const cfg = model.connection_config ?? {
    bolt_grade: '8.8' as const,
    anchor_grade: '5.6' as const,
    concrete_fck_mpa: 25,
    plate_fy_mpa: 250,
    weld_fu_mpa: 410,
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 text-[11px]">
      {/* Left: Joint selector + hardware settings */}
      <div className="lg:col-span-4 space-y-2">
        <div className="flex flex-wrap items-center gap-2 bg-slate-950/70 border border-slate-800 rounded p-2">
          <Badge status={conn.status} />
          <span className="text-slate-300">
            Conn Wt: <b className="font-mono text-sky-300">{conn.total_connection_steel_per_frame_kg.toFixed(0)} kg/frame</b>
          </span>
          <span className="text-slate-400">
            {conn.total_bolts_per_frame} bolts · {conn.total_anchors_per_frame} anchors
          </span>
        </div>

        <div className="space-y-1">
          {conn.joints.map((j) => (
            <button
              key={j.joint_id}
              onClick={() => setSelectedId(j.joint_id)}
              className={`w-full text-left px-2.5 py-1.5 rounded border transition flex items-center justify-between ${
                j.joint_id === joint.joint_id
                  ? 'bg-sky-500/15 border-sky-500/60 text-white'
                  : 'bg-slate-950/50 border-slate-800 text-slate-300 hover:bg-slate-800/50'
              }`}
            >
              <div>
                <div className="font-medium leading-tight">{j.label}</div>
                <div className="text-[10px] text-slate-400 font-mono">
                  PL {j.plate_width_mm.toFixed(0)}×{j.plate_height_mm.toFixed(0)}×{j.plate_thickness_mm.toFixed(0)} · {j.bolt_count}×M{j.bolt_diameter_mm}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <span className="font-mono font-semibold">{j.max_ratio.toFixed(2)}</span>
                <Badge status={j.status} />
              </div>
            </button>
          ))}
        </div>

        {/* Bolt / anchor / concrete overrides */}
        <div className="bg-slate-950/60 border border-slate-800 rounded p-2 grid grid-cols-3 gap-1.5">
          <label className="flex flex-col gap-0.5 text-[10px]">
            <span className="text-slate-400">Bolt Grade</span>
            <select
              value={cfg.bolt_grade}
              onChange={(e) =>
                updateModel((m) => ({
                  ...m,
                  connection_config: { ...cfg, bolt_grade: e.target.value as '8.8' | '10.9' | 'A325' | 'A490' },
                }))
              }
              className="bg-slate-800 border border-slate-700 rounded px-1 py-0.5 text-[11px]"
            >
              <option value="8.8">8.8</option>
              <option value="10.9">10.9</option>
              <option value="A325">A325</option>
              <option value="A490">A490</option>
            </select>
          </label>
          <label className="flex flex-col gap-0.5 text-[10px]">
            <span className="text-slate-400">Anchor</span>
            <select
              value={cfg.anchor_grade}
              onChange={(e) =>
                updateModel((m) => ({
                  ...m,
                  connection_config: { ...cfg, anchor_grade: e.target.value as '4.6' | '5.6' | '8.8' },
                }))
              }
              className="bg-slate-800 border border-slate-700 rounded px-1 py-0.5 text-[11px]"
            >
              <option value="4.6">4.6</option>
              <option value="5.6">5.6</option>
              <option value="8.8">8.8</option>
            </select>
          </label>
          <label className="flex flex-col gap-0.5 text-[10px]">
            <span className="text-slate-400">Concrete</span>
            <select
              value={cfg.concrete_fck_mpa}
              onChange={(e) =>
                updateModel((m) => ({
                  ...m,
                  connection_config: { ...cfg, concrete_fck_mpa: Number(e.target.value) },
                }))
              }
              className="bg-slate-800 border border-slate-700 rounded px-1 py-0.5 text-[11px]"
            >
              <option value={20}>M20</option>
              <option value={25}>M25</option>
              <option value={30}>M30</option>
              <option value={35}>M35</option>
            </select>
          </label>
          <button
            onClick={() => void runAnalyze()}
            disabled={loading}
            className="col-span-2 inline-flex items-center justify-center gap-1 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white font-semibold text-[11px] disabled:opacity-50"
          >
            <RefreshCw className="w-3 h-3" /> Re-design
          </button>
          <button
            onClick={async () => {
              const res = await fetch('/api/v1/exports/shop-dxf', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(model),
              });
              if (!res.ok) return;
              const blob = await res.blob();
              const url = URL.createObjectURL(blob);
              const a = document.createElement('a');
              a.href = url;
              a.download = `${model.meta.name.replace(/[^a-zA-Z0-9_-]+/g, '_')}_ShopConnections.dxf`;
              a.click();
              URL.revokeObjectURL(url);
            }}
            title="Download Fabrication Shop Detail DXF (bolt-hole patterns & welds)"
            className="col-span-1 inline-flex items-center justify-center gap-1 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-[10px]"
          >
            <Download className="w-3 h-3" /> Shop
          </button>
        </div>
      </div>

      {/* Middle: SVG sketch */}
      <div className="lg:col-span-3 space-y-1.5">
        <ConnectionSketch joint={joint} />
        <div className="text-[10px] text-slate-400 space-y-0.5 px-1">
          <div>
            <b>Gov:</b> {joint.governing_combo}
          </div>
          <div>
            <b>M:</b> {joint.moment_knm} kN·m · <b>V:</b> {joint.shear_kn} kN · <b>N:</b> {joint.axial_kn} kN
          </div>
          {joint.embedment_mm > 0 && (
            <div>
              <b>Embedment:</b> {joint.embedment_mm} mm · <b>Uplift:</b> {joint.uplift_kn} kN
            </div>
          )}
          {(joint.requires_stiffener || joint.requires_shear_key) && (
            <div className="text-amber-300">
              {joint.requires_stiffener ? '• Web continuity stiffener required ' : ''}
              {joint.requires_shear_key ? '• Base shear key/lug recommended' : ''}
            </div>
          )}
        </div>
      </div>

      {/* Right: Check audit table */}
      <div className="lg:col-span-5 border border-slate-800 rounded overflow-hidden">
        <table className="w-full text-[11px]">
          <thead className="bg-slate-800/80 text-slate-300">
            <tr>
              <th className="text-left px-2 py-1.5">Check</th>
              <th className="text-right px-2 py-1.5">Demand</th>
              <th className="text-right px-2 py-1.5">Capacity</th>
              <th className="text-right px-2 py-1.5">D/C</th>
              <th className="text-center px-2 py-1.5">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {joint.checks.map((c) => (
              <tr key={c.check_name} className="hover:bg-slate-800/30" title={`${c.clause}\n${c.notes}`}>
                <td className="px-2 py-1.5">
                  <div className="font-medium text-slate-200">{c.check_name}</div>
                  <div className="text-[10px] text-slate-500">{c.notes}</div>
                </td>
                <td className="px-2 py-1.5 text-right font-mono">{c.demand} {c.unit}</td>
                <td className="px-2 py-1.5 text-right font-mono">{c.capacity} {c.unit}</td>
                <td className="px-2 py-1.5 text-right font-mono font-semibold">{c.ratio.toFixed(3)}</td>
                <td className="px-2 py-1.5 text-center"><Badge status={c.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
