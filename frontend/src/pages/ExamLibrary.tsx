import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  ChevronRight,
  Clock,
  Download,
  Folder,
  FolderOpen,
  FolderPlus,
  Layers,
  Play,
  Plus,
  Search,
  Trash2,
  Users,
  Zap,
} from "lucide-react";
import { api } from "../api";
import type { ExamTopic, TestSummary } from "../types";

interface ExamLibraryProps {
  exams: ExamTopic[];
  tests: TestSummary[];
  targetExamId?: string | null;
  isAdmin: boolean;
  onRefresh: () => void;
  onStartTest: (testId: string, mode: "exam" | "practice") => void;
  onOpenUpload: (examId?: string) => void;
}

export const ExamLibrary: React.FC<ExamLibraryProps> = ({
  exams,
  tests,
  targetExamId,
  isAdmin,
  onRefresh,
  onStartTest,
  onOpenUpload,
}) => {
  const [currentFolderId, setCurrentFolderId] = useState<string | null>(() => {
    if (targetExamId && exams.some((e) => e.id === targetExamId)) return targetExamId;
    return null;
  });
  const [includeSubfolderTests, setIncludeSubfolderTests] = useState(true);
  const [search, setSearch] = useState("");
  const [showNewFolder, setShowNewFolder] = useState(false);
  const [parentFolderId, setParentFolderId] = useState<string>("");
  const [folderName, setFolderName] = useState("");
  const [folderDesc, setFolderDesc] = useState("");
  const [creating, setCreating] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (targetExamId && exams.some((e) => e.id === targetExamId)) {
      setCurrentFolderId(targetExamId);
    }
  }, [targetExamId, exams]);

  useEffect(() => {
    if (currentFolderId && !exams.some((e) => e.id === currentFolderId)) {
      setCurrentFolderId(null);
    }
  }, [exams, currentFolderId]);

  const examById = useMemo(() => {
    const map = new Map<string, ExamTopic>();
    exams.forEach((e) => map.set(e.id, e));
    return map;
  }, [exams]);

  const currentFolder = currentFolderId ? examById.get(currentFolderId) || null : null;

  const breadcrumbs = useMemo(() => {
    const chain: ExamTopic[] = [];
    const seen = new Set<string>();
    let cur: ExamTopic | null = currentFolder;
    while (cur && !seen.has(cur.id)) {
      seen.add(cur.id);
      chain.unshift(cur);
      cur = cur.parent_id ? examById.get(cur.parent_id) || null : null;
    }
    return chain;
  }, [currentFolder, examById]);

  const childFolders = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = exams.filter((e) => (e.parent_id || null) === currentFolderId);
    if (!q) return list;
    return list.filter(
      (e) =>
        e.name.toLowerCase().includes(q) ||
        (e.full_path || "").toLowerCase().includes(q) ||
        (e.description || "").toLowerCase().includes(q)
    );
  }, [exams, currentFolderId, search]);

  const filteredTests = useMemo(() => {
    const q = search.trim().toLowerCase();
    const allowedIds =
      currentFolder === null
        ? null
        : new Set(
            includeSubfolderTests || q
              ? currentFolder.descendant_ids || [currentFolder.id]
              : [currentFolder.id]
          );

    return tests.filter((t) => {
      if (allowedIds && !allowedIds.has(t.exam_id)) return false;
      if (!allowedIds && !includeSubfolderTests && !q) {
        const folder = examById.get(t.exam_id);
        if (folder?.parent_id) return false;
      }
      if (!q) return true;
      const folderPath = examById.get(t.exam_id)?.full_path || t.exam_name;
      return (
        t.title.toLowerCase().includes(q) ||
        t.exam_name.toLowerCase().includes(q) ||
        folderPath.toLowerCase().includes(q) ||
        (t.description || "").toLowerCase().includes(q)
      );
    });
  }, [tests, currentFolder, includeSubfolderTests, search, examById]);

  const openCreateSubfolder = (targetParentId: string | null) => {
    setParentFolderId(targetParentId || "");
    setFolderName("");
    setFolderDesc("");
    setShowNewFolder(true);
  };

  const handleCreateFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!folderName.trim()) return;
    setCreating(true);
    setMsg("");
    try {
      await api.createExam({
        name: folderName.trim(),
        description: folderDesc.trim(),
        parent_id: parentFolderId || null,
      });
      setFolderName("");
      setFolderDesc("");
      setShowNewFolder(false);
      onRefresh();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Could not create folder");
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteTest = async (id: string, title: string) => {
    if (!confirm(`Delete test "${title}" permanently?`)) return;
    await api.deleteTest(id);
    onRefresh();
  };

  const handleDeleteFolder = async (ex: ExamTopic) => {
    const subCount = ex.subfolder_count ?? 0;
    const testCount = ex.test_count ?? 0;
    const warnMsg =
      subCount > 0 || testCount > 0
        ? `Delete folder "${ex.name}" along with ALL ${subCount} subfolder(s) and ${testCount} test(s) inside it?`
        : `Delete folder "${ex.name}"?`;
    if (!confirm(warnMsg)) return;
    await api.deleteExam(ex.id);
    if (currentFolderId === ex.id) {
      setCurrentFolderId(ex.parent_id || null);
    }
    onRefresh();
  };

  return (
    <div className="space-y-6">
      {/* Header Controls */}
      <div className="glass-panel flex flex-col gap-4 rounded-3xl p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-extrabold text-slate-900 dark:text-white">
            Exam Folders & Mock Tests
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Browse exam folders, open subject subfolders, and launch CBT Exam or Practice Mode.
          </p>
        </div>

        {isAdmin && (
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              onClick={() => openCreateSubfolder(currentFolderId)}
              className="glass-card glass-card-hover flex items-center gap-1.5 rounded-2xl px-4 py-2.5 text-xs font-bold"
            >
              <FolderPlus className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
              {currentFolder ? "New Subfolder Here" : "New Exam Folder"}
            </button>
            <button
              onClick={() => onOpenUpload(currentFolderId || undefined)}
              className="glass-btn-primary flex items-center gap-1.5 rounded-2xl px-4 py-2.5 text-xs font-bold"
            >
              <Plus className="h-4 w-4" />
              {currentFolder ? "Upload Test Here" : "Upload Test"}
            </button>
          </div>
        )}
      </div>

      {msg && (
        <div className="glass-card rounded-2xl border-rose-400/40 bg-rose-500/15 px-4 py-3 text-xs font-medium text-rose-800 dark:text-rose-200">
          {msg}
        </div>
      )}

      {/* New Folder / Subfolder Form (Admin Only) */}
      {isAdmin && showNewFolder && (
        <form onSubmit={handleCreateFolder} className="glass-panel space-y-3 rounded-3xl p-5">
          <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900 dark:text-white">
            <FolderPlus className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
            {parentFolderId ? "Create Nested Subfolder" : "Create Exam Folder"}
          </h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                Inside Parent Folder
              </label>
              <select
                value={parentFolderId}
                onChange={(e) => setParentFolderId(e.target.value)}
                className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-xs font-semibold"
              >
                <option value="" className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
                  Top Level (Root Exam)
                </option>
                {exams.map((ex) => (
                  <option
                    key={ex.id}
                    value={ex.id}
                    className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white"
                  >
                    {ex.full_path || ex.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                Folder Name
              </label>
              <input
                type="text"
                required
                value={folderName}
                onChange={(e) => setFolderName(e.target.value)}
                placeholder={parentFolderId ? "e.g. Civil / Tier-1 / Subject Mocks" : "e.g. SSC JE"}
                className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-xs font-semibold"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                Short Description (Optional)
              </label>
              <input
                type="text"
                value={folderDesc}
                onChange={(e) => setFolderDesc(e.target.value)}
                placeholder="Notes / details..."
                className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-xs"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowNewFolder(false)}
              className="glass-pill rounded-xl px-4 py-2 text-xs font-bold"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={creating}
              className="glass-btn-primary rounded-xl px-5 py-2 text-xs font-bold"
            >
              {creating ? "Creating..." : "Create Folder"}
            </button>
          </div>
        </form>
      )}

      {/* Breadcrumb Bar + Search & Subfolder Toggle */}
      <div className="glass-card flex flex-col gap-3 rounded-3xl p-4 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          {currentFolder && (
            <button
              type="button"
              onClick={() => setCurrentFolderId(currentFolder.parent_id || null)}
              className="glass-pill mr-1 inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 font-bold text-slate-700 dark:text-slate-200"
              title="Go up one folder"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Up
            </button>
          )}
          <button
            type="button"
            onClick={() => setCurrentFolderId(null)}
            className={`rounded-xl px-3 py-1.5 font-bold transition ${
              currentFolderId === null
                ? "glass-btn-primary"
                : "glass-pill text-slate-700 hover:bg-white/60 dark:text-slate-200"
            }`}
          >
            All Exams ({exams.filter((e) => !e.parent_id).length})
          </button>

          {breadcrumbs.map((crumb, idx) => {
            const isLast = idx === breadcrumbs.length - 1;
            return (
              <React.Fragment key={crumb.id}>
                <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
                <button
                  type="button"
                  onClick={() => setCurrentFolderId(crumb.id)}
                  className={`flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-bold transition ${
                    isLast
                      ? "glass-btn-primary"
                      : "glass-pill text-slate-700 hover:bg-white/60 dark:text-slate-200"
                  }`}
                >
                  <FolderOpen className="h-3.5 w-3.5" />
                  {crumb.name}
                </button>
              </React.Fragment>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <label className="glass-pill flex cursor-pointer items-center gap-1.5 rounded-xl px-3 py-2 text-[11px] font-bold text-slate-700 dark:text-slate-200">
            <input
              type="checkbox"
              checked={includeSubfolderTests}
              onChange={(e) => setIncludeSubfolderTests(e.target.checked)}
              className="h-3.5 w-3.5 accent-indigo-500"
            />
            Show subfolder tests
          </label>
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3.5 top-2.5 h-4 w-4 text-slate-500 dark:text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search folders or tests..."
              className="glass-input w-full rounded-2xl py-2 pl-10 pr-4 text-xs"
            />
          </div>
        </div>
      </div>

      {/* Selected Folder Admin Bar */}
      {isAdmin && currentFolder && (
        <div className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Layers className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <span className="font-extrabold text-slate-900 dark:text-white">
              {currentFolder.full_path || currentFolder.name}
            </span>
            {currentFolder.description && (
              <span className="text-slate-600 dark:text-slate-400">• {currentFolder.description}</span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => openCreateSubfolder(currentFolder.id)}
              className="glass-pill flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-bold text-cyan-700 dark:text-cyan-300"
            >
              <FolderPlus className="h-3.5 w-3.5" /> Add Subfolder
            </button>
            <button
              onClick={() => handleDeleteFolder(currentFolder)}
              className="flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-xs font-semibold text-rose-600 hover:bg-rose-500/15 dark:text-rose-400"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete Folder
            </button>
          </div>
        </div>
      )}

      {/* Child Folders Grid */}
      {childFolders.length > 0 && (
        <section className="space-y-3">
          <h3 className="px-1 text-xs font-extrabold uppercase tracking-wider text-slate-600 dark:text-slate-400">
            {currentFolder ? `Subfolders inside ${currentFolder.name}` : "Exam Folders"} ({childFolders.length})
          </h3>
          <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {childFolders.map((folder) => {
              const subCnt = folder.subfolder_count ?? 0;
              const totTests = folder.test_count ?? 0;
              const totQs = folder.total_questions ?? 0;
              return (
                <div
                  key={folder.id}
                  onClick={() => setCurrentFolderId(folder.id)}
                  className="glass-card glass-card-hover group flex cursor-pointer flex-col justify-between gap-3 rounded-3xl p-4"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <div
                        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl text-white shadow-sm"
                        style={{ backgroundColor: folder.accent_color || "#6366f1" }}
                      >
                        <Folder className="h-5 w-5" />
                      </div>
                      <div className="min-w-0">
                        <h4 className="truncate text-sm font-extrabold text-slate-900 dark:text-white">
                          {folder.name}
                        </h4>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                          {subCnt > 0 && <span>{subCnt} subfolder{subCnt === 1 ? "" : "s"} •</span>}
                          <span>
                            {totTests} test{totTests === 1 ? "" : "s"} ({totQs} Qs)
                          </span>
                        </div>
                      </div>
                    </div>

                    {targetExamId === folder.id && (
                      <span className="shrink-0 rounded-full bg-indigo-500/20 px-2 py-0.5 text-[10px] font-bold text-indigo-700 dark:text-indigo-300">
                        Goal
                      </span>
                    )}
                  </div>

                  {folder.description && (
                    <p className="line-clamp-2 text-[11px] text-slate-600 dark:text-slate-400">
                      {folder.description}
                    </p>
                  )}

                  <div className="flex items-center justify-between border-t border-slate-300/60 pt-2.5 text-[11px] font-bold dark:border-white/10">
                    {isAdmin ? (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          openCreateSubfolder(folder.id);
                        }}
                        className="inline-flex items-center gap-1 text-cyan-700 hover:underline dark:text-cyan-300"
                      >
                        <FolderPlus className="h-3.5 w-3.5" /> + Subfolder
                      </button>
                    ) : (
                      <span className="text-slate-500 dark:text-slate-400">Open folder</span>
                    )}
                    <span className="text-indigo-600 group-hover:translate-x-0.5 transition dark:text-indigo-300">
                      Open →
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Tests Grid */}
      <section className="space-y-3">
        {(childFolders.length > 0 || filteredTests.length > 0) && (
          <h3 className="px-1 text-xs font-extrabold uppercase tracking-wider text-slate-600 dark:text-slate-400">
            Mock Tests ({filteredTests.length})
          </h3>
        )}

        {filteredTests.length === 0 ? (
          <div className="glass-panel rounded-3xl p-10 text-center">
            <p className="text-base font-bold text-slate-900 dark:text-white">
              {childFolders.length > 0
                ? "Open a subfolder above or click 'Upload Test Here' to add tests directly inside this folder."
                : "No tests match your filter"}
            </p>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              {isAdmin
                ? "Admins can create nested subfolders (e.g. SSC JE → Civil → Tier-1) and upload test files at any level."
                : "Try opening another folder or searching by test title."}
            </p>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {filteredTests.map((t) => {
              const pathLabel = examById.get(t.exam_id)?.full_path || t.exam_name;
              return (
                <div key={t.id} className="glass-card glass-card-hover flex flex-col justify-between rounded-3xl p-5">
                  <div>
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                        <span
                          className="max-w-[200px] truncate rounded-full px-2.5 py-0.5 text-[11px] font-bold text-white"
                          style={{ backgroundColor: `${t.exam_color || "#6366f1"}cc` }}
                          title={pathLabel}
                        >
                          {pathLabel}
                        </span>
                        {t.difficulty && (
                          <span className="glass-pill rounded-full px-2 py-0.5 text-[10px] font-semibold text-cyan-700 dark:text-cyan-300">
                            {t.difficulty}
                          </span>
                        )}
                      </div>
                      {isAdmin && (
                        <div className="flex shrink-0 items-center gap-1.5">
                          <a
                            href={`/api/tests/${t.id}/export-json`}
                            title="Download JSON"
                            className="glass-pill rounded-lg p-1.5 text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                          >
                            <Download className="h-3.5 w-3.5" />
                          </a>
                          <button
                            onClick={() => handleDeleteTest(t.id, t.title)}
                            title="Delete test"
                            className="glass-pill rounded-lg p-1.5 text-slate-600 hover:text-rose-600 dark:text-slate-400 dark:hover:text-rose-400"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      )}
                    </div>

                    <h3 className="text-base font-extrabold leading-snug text-slate-900 dark:text-white">
                      {t.title}
                    </h3>
                    {t.description && (
                      <p className="mt-1.5 line-clamp-2 text-xs text-slate-600 dark:text-slate-400">
                        {t.description}
                      </p>
                    )}

                    <div className="mt-3 flex flex-wrap gap-2 text-[11px] font-semibold text-slate-700 dark:text-slate-300">
                      <span className="glass-pill rounded-xl px-2.5 py-1">{t.question_count} Qs</span>
                      <span className="glass-pill flex items-center gap-1 rounded-xl px-2.5 py-1">
                        <Clock className="h-3 w-3" /> {t.duration_minutes}m
                      </span>
                      <span className="glass-pill rounded-xl px-2.5 py-1">
                        +{t.positive_marks} / -{t.negative_marks}
                      </span>
                      {typeof t.total_attempts === "number" && (
                        <span className="glass-pill flex items-center gap-1 rounded-xl px-2.5 py-1">
                          <Users className="h-3 w-3" /> {t.total_attempts}
                        </span>
                      )}
                    </div>

                    {t.my_stats && (
                      <div className="mt-3 rounded-2xl bg-emerald-500/15 px-3 py-2 text-[11px] font-semibold text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-400">
                        Your Best: {t.my_stats.best_score} pts ({t.my_stats.best_accuracy}% acc) •{" "}
                        {t.my_stats.my_attempts} attempt(s)
                      </div>
                    )}
                  </div>

                  <div className="mt-5 grid grid-cols-2 gap-2.5">
                    <button
                      onClick={() => onStartTest(t.id, "exam")}
                      className="glass-btn-primary flex items-center justify-center gap-1.5 rounded-2xl py-2.5 text-xs font-bold"
                    >
                      <Play className="h-3.5 w-3.5" /> Exam Mode
                    </button>
                    <button
                      onClick={() => onStartTest(t.id, "practice")}
                      className="glass-pill flex items-center justify-center gap-1.5 rounded-2xl py-2.5 text-xs font-bold hover:bg-indigo-500/10"
                    >
                      <Zap className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" /> Practice
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
};
