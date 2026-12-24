import React from 'react';
import type { SelectedObjectInfo } from '../../types';

export const PropertyCard: React.FC<{
  obj: SelectedObjectInfo;
  onClose: () => void;
  onJump: (tab: NonNullable<SelectedObjectInfo['jumpTab']>, stationId?: string) => void;
}> = ({ obj, onClose, onJump }) => {
  return (
    <div
      className="absolute bottom-11 right-3 w-72 max-h-[62%] overflow-y-auto bg-slate-900/95 backdrop-blur-md border border-slate-700/90 rounded-lg shadow-2xl p-3 text-xs text-slate-200 z-10"
      data-testid="property-inspector-card"
    >
      <div className="flex items-start justify-between gap-2 mb-1.5">
        <span className="inline-block px-1.5 py-0.5 rounded bg-slate-800 border border-slate-700 text-[10px] font-medium uppercase tracking-wide text-sky-300">
          {obj.category}
        </span>
        <button
          onClick={onClose}
          aria-label="Close properties"
          className="text-slate-400 hover:text-white leading-none px-1 text-sm"
        >
          ×
        </button>
      </div>
      <div className="flex items-center justify-between gap-2 mb-2 pb-2 border-b border-slate-800">
        <h3 className="font-semibold text-white leading-snug">{obj.name}</h3>
        {obj.status && (
          <span
            className={`shrink-0 px-1.5 py-0.5 rounded text-[10px] font-bold ${
              obj.status === 'PASS'
                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                : obj.status === 'FAIL'
                  ? 'bg-red-500/20 text-red-300 border border-red-500/40'
                  : 'bg-sky-500/20 text-sky-300 border border-sky-500/40'
            }`}
          >
            {obj.status}
            {obj.dc !== undefined ? ` ${obj.dc.toFixed(2)}` : ''}
          </span>
        )}
      </div>
      <dl className="space-y-1">
        {obj.props.map((p, idx) => (
          <div key={idx} className="flex items-baseline justify-between gap-2 text-[11px]">
            <dt className="text-slate-400 shrink-0">{p.label}</dt>
            <dd className="text-slate-100 text-right font-mono">{p.value}</dd>
          </div>
        ))}
      </dl>
      {obj.jumpTab && (
        <button
          onClick={() => onJump(obj.jumpTab!, obj.stationId)}
          className="mt-3 w-full py-1.5 rounded bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/40 text-sky-300 font-medium text-[11px] transition"
        >
          Open Detailed Checks →
        </button>
      )}
    </div>
  );
};
