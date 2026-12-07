import React, { useEffect, useState } from "react";
import { BookMarked, ExternalLink, FileText, Globe, Search } from "lucide-react";
import { api } from "../api";
import type { ExamTopic, StudyMaterialItem } from "../types";
import { safeExternalUrl } from "../utils/safeUrl";

interface StudyMaterialPageProps {
  exams: ExamTopic[];
  initialType?: string;
  initialExamCategory?: string;
}

export const StudyMaterialPage: React.FC<StudyMaterialPageProps> = ({
  exams,
  initialType = "all",
  initialExamCategory = "all",
}) => {
  const [materials, setMaterials] = useState<StudyMaterialItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [typeFilter, setTypeFilter] = useState<string>(initialType || "all");
  const [examFilter, setExamFilter] = useState<string>(initialExamCategory || "all");
  const [search, setSearch] = useState("");

  useEffect(() => {
    setTypeFilter(initialType || "all");
  }, [initialType]);

  useEffect(() => {
    setExamFilter(initialExamCategory || "all");
  }, [initialExamCategory]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const res = await api.listStudyMaterials({
          type: typeFilter === "all" ? undefined : typeFilter,
          examCategory: examFilter === "all" ? undefined : examFilter,
          q: search.trim() || undefined,
        });
        if (active) setMaterials(res.materials);
      } catch {
        if (active) setMaterials([]);
      } finally {
        if (active) setLoading(false);
      }
    };
    const timer = setTimeout(() => void load(), 120);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [typeFilter, examFilter, search]);

  const categoryChoices = Array.from(
    new Set(["General", ...exams.map((e) => e.name), ...(examFilter !== "all" ? [examFilter] : [])])
  );

  return (
    <div className="space-y-6">
      <section className="glass-panel rounded-3xl p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="flex items-center gap-2.5 text-xl font-extrabold text-slate-900 dark:text-white">
              <BookMarked className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
              Study Material, Notes & PYQ Papers
            </h2>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              Free bilingual notes, daily/monthly current affairs, and previous year question PDFs.
            </p>
          </div>

          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500 dark:text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search notes, PYQ, PDF..."
              className="glass-input w-full rounded-2xl py-2.5 pl-10 pr-4 text-xs font-medium"
            />
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2">
          {[
            { id: "all", label: "All Resources" },
            { id: "PYQ", label: "PYQ Papers" },
            { id: "Notes", label: "Short Notes" },
            { id: "Current_Affairs", label: "Current Affairs" },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setTypeFilter(t.id)}
              className={`rounded-xl px-3.5 py-1.5 text-xs font-bold transition ${
                typeFilter === t.id
                  ? "glass-btn-primary"
                  : "glass-pill text-slate-700 hover:bg-white/60 dark:text-slate-200"
              }`}
            >
              {t.label}
            </button>
          ))}

          <select
            value={examFilter}
            onChange={(e) => setExamFilter(e.target.value)}
            className="glass-input ml-auto rounded-xl px-3 py-1.5 text-xs font-semibold"
          >
            <option value="all">All Exam Categories</option>
            {categoryChoices.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
      </section>

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="glass-card h-44 animate-pulse rounded-3xl p-5" />
          ))}
        </div>
      ) : materials.length === 0 ? (
        <div className="glass-card rounded-3xl p-10 text-center">
          <p className="text-sm font-bold text-slate-800 dark:text-slate-200">
            No study materials matched your filter.
          </p>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            Select "All Exam Categories" or check back for new PDFs.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {materials.map((mat) => {
            const pdfHref = safeExternalUrl(mat.pdf_url);
            return (
              <div
                key={mat.id}
                className="glass-card glass-card-hover flex flex-col justify-between gap-4 rounded-3xl p-5"
              >
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                        mat.type === "PYQ"
                          ? "bg-indigo-500/20 text-indigo-700 dark:text-indigo-300"
                          : mat.type === "Current_Affairs"
                            ? "bg-amber-500/20 text-amber-800 dark:text-amber-300"
                            : "bg-emerald-500/20 text-emerald-800 dark:text-emerald-300"
                      }`}
                    >
                      {mat.type.replace("_", " ")}
                    </span>
                    <span className="text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                      {mat.exam_category}
                    </span>
                  </div>

                  <h3 className="flex items-start gap-2 text-sm font-extrabold text-slate-900 dark:text-white">
                    <FileText className="mt-0.5 h-4 w-4 shrink-0 text-cyan-600 dark:text-cyan-400" />
                    <span>{mat.title}</span>
                  </h3>

                  {mat.description && (
                    <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                      {mat.description}
                    </p>
                  )}
                </div>

                <div className="space-y-3 border-t border-slate-300/60 pt-3 dark:border-white/10">
                  <p className="flex items-center gap-1.5 text-[11px] font-medium text-slate-600 dark:text-slate-400">
                    <Globe className="h-3.5 w-3.5" />
                    {mat.language}
                  </p>
                  {pdfHref ? (
                    <a
                      href={pdfHref}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="glass-btn-primary flex w-full items-center justify-center gap-1.5 rounded-2xl py-2 text-xs font-bold"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      Open / Download PDF
                    </a>
                  ) : (
                    <div className="glass-pill rounded-2xl py-2 text-center text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                      PDF Link Coming Soon
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
