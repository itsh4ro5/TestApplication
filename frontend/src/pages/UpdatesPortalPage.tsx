import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  Award,
  Briefcase,
  Calendar,
  FileCheck2,
  MapPin,
  Search,
  Sparkles,
  Ticket,
} from "lucide-react";
import { api } from "../api";
import type { UpdateItem } from "../types";
import { categoryLabel } from "../utils/safeUrl";

interface UpdatesPortalPageProps {
  mode: "jobs" | "admit_results";
  onOpenUpdate: (slugOrId: string) => void;
}

export const UpdatesPortalPage: React.FC<UpdatesPortalPageProps> = ({ mode, onOpenUpdate }) => {
  const [items, setItems] = useState<UpdateItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [boardFilter, setBoardFilter] = useState<"all" | "central" | "state">("all");
  const [qualFilter, setQualFilter] = useState<string>("all");
  const [subCategory, setSubCategory] = useState<"all" | "admit_card" | "result" | "answer_key">("all");

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const res = await api.listUpdates({
          category: mode === "jobs" ? "latest_job" : subCategory === "all" ? undefined : subCategory,
          stateOrBoard: mode === "jobs" ? boardFilter : undefined,
          qualification: mode === "jobs" && qualFilter !== "all" ? qualFilter : undefined,
          q: search.trim() || undefined,
        });
        if (!active) return;
        const filtered =
          mode === "admit_results" && subCategory === "all"
            ? res.updates.filter((u) => u.category !== "latest_job")
            : res.updates;
        setItems(filtered);
      } catch {
        if (active) setItems([]);
      } finally {
        if (active) setLoading(false);
      }
    };
    const timer = setTimeout(() => void load(), 120);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [mode, search, boardFilter, qualFilter, subCategory]);

  return (
    <div className="space-y-6">
      <section className="glass-panel rounded-3xl p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="flex items-center gap-2.5 text-xl font-extrabold text-slate-900 dark:text-white">
              {mode === "jobs" ? (
                <Briefcase className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              ) : (
                <Ticket className="h-5 w-5 text-cyan-600 dark:text-cyan-400" />
              )}
              {mode === "jobs" ? "Latest Govt Jobs & Vacancies" : "Admit Cards, Results & Answer Keys"}
            </h2>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              {mode === "jobs"
                ? "Verified recruitment notifications with apply links, eligibility & free connected mock tests."
                : "Direct hall ticket, score card, and official answer key updates at one place."}
            </p>
          </div>

          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500 dark:text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={mode === "jobs" ? "Search SSC, RRB, BPSC..." : "Search admit card / result..."}
              className="glass-input w-full rounded-2xl py-2.5 pl-10 pr-4 text-xs font-medium"
            />
          </div>
        </div>

        {/* Filters */}
        {mode === "jobs" ? (
          <div className="mt-4 flex flex-wrap items-center gap-2">
            {(["all", "central", "state"] as const).map((b) => (
              <button
                key={b}
                onClick={() => setBoardFilter(b)}
                className={`rounded-xl px-3.5 py-1.5 text-xs font-bold transition ${
                  boardFilter === b
                    ? "glass-btn-primary"
                    : "glass-pill text-slate-700 hover:bg-white/60 dark:text-slate-200"
                }`}
              >
                {b === "all" ? "All Boards" : b === "central" ? "Central Govt" : "State Govt"}
              </button>
            ))}

            <span className="mx-1 text-slate-400">|</span>

            {["all", "10th", "12th", "Graduate"].map((q) => (
              <button
                key={q}
                onClick={() => setQualFilter(q)}
                className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                  qualFilter === q
                    ? "bg-cyan-500/25 text-cyan-800 ring-1 ring-cyan-500/50 dark:text-cyan-200"
                    : "glass-pill text-slate-700 dark:text-slate-300"
                }`}
              >
                {q === "all" ? "Any Qualification" : q}
              </button>
            ))}
          </div>
        ) : (
          <div className="mt-4 flex flex-wrap gap-2">
            {(
              [
                { id: "all", label: "All Updates" },
                { id: "admit_card", label: "Admit Cards" },
                { id: "result", label: "Results" },
                { id: "answer_key", label: "Answer Keys" },
              ] as const
            ).map((t) => (
              <button
                key={t.id}
                onClick={() => setSubCategory(t.id)}
                className={`rounded-xl px-3.5 py-1.5 text-xs font-bold transition ${
                  subCategory === t.id
                    ? "glass-btn-primary"
                    : "glass-pill text-slate-700 hover:bg-white/60 dark:text-slate-200"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        )}
      </section>

      {loading ? (
        <div className="grid gap-4 md:grid-cols-2">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="glass-card h-36 animate-pulse rounded-3xl p-5" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="glass-card rounded-3xl p-10 text-center">
          <p className="text-sm font-bold text-slate-800 dark:text-slate-200">
            No matching notifications found.
          </p>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            Try clearing search filters or check back soon for new updates.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {items.map((item) => {
            const keyDate =
              item.category === "latest_job"
                ? item.important_dates?.last_date
                  ? `Last Date: ${item.important_dates.last_date}`
                  : ""
                : item.category === "admit_card"
                  ? item.important_dates?.exam_date
                    ? `Exam: ${item.important_dates.exam_date}`
                    : ""
                  : item.important_dates?.declared_date
                    ? `Declared: ${item.important_dates.declared_date}`
                    : "";

            return (
              <div
                key={item.id}
                onClick={() => onOpenUpdate(item.slug || item.id)}
                className="glass-card glass-card-hover flex cursor-pointer flex-col justify-between gap-4 rounded-3xl p-5"
              >
                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                        item.category === "latest_job"
                          ? "bg-indigo-500/20 text-indigo-700 dark:text-indigo-300"
                          : item.category === "admit_card"
                            ? "bg-cyan-500/20 text-cyan-800 dark:text-cyan-300"
                            : item.category === "result"
                              ? "bg-emerald-500/20 text-emerald-800 dark:text-emerald-300"
                              : "bg-amber-500/20 text-amber-800 dark:text-amber-300"
                      }`}
                    >
                      {item.category === "result" ? (
                        <Award className="h-3 w-3" />
                      ) : (
                        <FileCheck2 className="h-3 w-3" />
                      )}
                      {categoryLabel(item.category)}
                    </span>

                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                      <MapPin className="h-3 w-3" />
                      {item.state_or_board}
                    </span>
                  </div>

                  <h3 className="text-base font-extrabold text-slate-900 dark:text-white">{item.title}</h3>
                  {item.short_info && (
                    <p className="line-clamp-2 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                      {item.short_info}
                    </p>
                  )}

                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {item.total_posts && (
                      <span className="glass-pill rounded-lg px-2.5 py-0.5 text-[11px] font-bold text-emerald-700 dark:text-emerald-300">
                        Posts: {item.total_posts}
                      </span>
                    )}
                    {item.qualification.map((q) => (
                      <span
                        key={q}
                        className="glass-pill rounded-lg px-2.5 py-0.5 text-[11px] font-semibold text-slate-700 dark:text-slate-300"
                      >
                        {q}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="flex items-center justify-between border-t border-slate-300/60 pt-3 dark:border-white/10">
                  <div className="flex items-center gap-3 text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                    {keyDate && (
                      <span className="flex items-center gap-1 text-rose-700 dark:text-rose-300">
                        <Calendar className="h-3.5 w-3.5" />
                        {keyDate}
                      </span>
                    )}
                    {item.linked_quiz_category && (
                      <span className="hidden items-center gap-1 text-indigo-700 dark:text-indigo-300 sm:inline-flex">
                        <Sparkles className="h-3 w-3" />
                        Free Mock Linked
                      </span>
                    )}
                  </div>
                  <span className="inline-flex items-center gap-1 text-xs font-extrabold text-indigo-600 dark:text-cyan-300">
                    Details <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
