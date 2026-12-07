import React from "react";
import { Flame, Radio } from "lucide-react";
import type { PortalTickerItem } from "../types";

interface BreakingTickerProps {
  items: PortalTickerItem[];
  onOpenUpdate: (slugOrId: string) => void;
}

export const BreakingTicker: React.FC<BreakingTickerProps> = ({ items, onOpenUpdate }) => {
  if (!items || items.length === 0) return null;

  const doubled = [...items, ...items];

  return (
    <div className="glass-card flex items-center gap-3 overflow-hidden rounded-2xl border-indigo-500/25 px-3 py-2">
      <div className="flex shrink-0 items-center gap-1.5 rounded-xl bg-gradient-to-r from-rose-500 to-amber-500 px-2.5 py-1 text-[11px] font-extrabold tracking-wide text-white shadow-sm">
        <Radio className="h-3.5 w-3.5 animate-pulse" />
        LIVE
      </div>

      <div className="marquee-track min-w-0 flex-1">
        <div className="marquee-content">
          {doubled.map((item, idx) => (
            <button
              key={`${item.id}-${idx}`}
              type="button"
              onClick={() => onOpenUpdate(item.slug || item.id)}
              className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-800 transition hover:text-indigo-600 dark:text-slate-100 dark:hover:text-cyan-300"
            >
              <Flame className="h-3.5 w-3.5 shrink-0 text-amber-500" />
              <span>{item.title}</span>
              <span className="rounded-md bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700 dark:text-indigo-300">
                {item.state_or_board}
              </span>
              <span className="ml-3 text-slate-400 dark:text-slate-600">|</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
