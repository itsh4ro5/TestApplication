import React, { useEffect, useState } from "react";
import { BookmarkCheck, CheckCircle2, Eye, EyeOff, Trash2 } from "lucide-react";
import { api } from "../api";
import { MathText } from "../components/MathText";
import type { BookmarkItem, User } from "../types";

interface MistakeVaultProps {
  user: User | null;
  onOpenAuth: () => void;
}

export const MistakeVault: React.FC<MistakeVaultProps> = ({ user, onOpenAuth }) => {
  const [mistakesOnly, setMistakesOnly] = useState(false);
  const [items, setItems] = useState<BookmarkItem[]>([]);
  const [revealed, setRevealed] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(false);

  const load = () => {
    if (!user) return;
    setLoading(true);
    api
      .listBookmarks(mistakesOnly)
      .then((res) => setItems(res.bookmarks))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id, mistakesOnly]);

  const removeBookmark = async (item: BookmarkItem) => {
    await api.toggleBookmark(item.test_id, item.question_id);
    setItems((prev) => prev.filter((x) => x.id !== item.id));
  };

  if (!user) {
    return (
      <div className="glass-panel rounded-3xl p-10 text-center">
        <BookmarkCheck className="mx-auto mb-3 h-10 w-10 text-indigo-600 dark:text-indigo-400" />
        <h2 className="text-xl font-extrabold text-slate-900 dark:text-white">
          Your Cross-Device Mistake & Bookmark Vault
        </h2>
        <p className="mx-auto mt-2 max-w-md text-xs text-slate-600 dark:text-slate-400">
          Sign in once across your PC & mobiles to automatically save wrong answers and tricky bookmarked questions for quick revision.
        </p>
        <button
          onClick={onOpenAuth}
          className="glass-btn-primary mt-5 rounded-2xl px-6 py-2.5 text-xs font-bold"
        >
          Sign In / Create Account
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="glass-panel flex flex-wrap items-center justify-between gap-4 rounded-3xl p-5">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-extrabold text-slate-900 dark:text-white">
            <BookmarkCheck className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
            Mistake & Bookmark Vault
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Manual bookmarks stay permanently. Auto-saved wrong answers auto-clean after 7 days to save storage.
          </p>
        </div>

        <div className="glass-pill grid grid-cols-2 rounded-2xl p-1 text-xs font-bold">
          <button
            onClick={() => setMistakesOnly(false)}
            className={`rounded-xl px-4 py-1.5 ${
              !mistakesOnly ? "bg-indigo-500 text-white" : "text-slate-700 dark:text-slate-400"
            }`}
          >
            All Saved
          </button>
          <button
            onClick={() => setMistakesOnly(true)}
            className={`rounded-xl px-4 py-1.5 ${
              mistakesOnly ? "bg-rose-500 text-white" : "text-slate-700 dark:text-slate-400"
            }`}
          >
            Mistakes Only
          </button>
        </div>
      </div>

      {loading ? (
        <div className="glass-card rounded-3xl p-8 text-center text-xs text-slate-600 dark:text-slate-400">
          Loading saved questions...
        </div>
      ) : items.length === 0 ? (
        <div className="glass-panel rounded-3xl p-10 text-center text-xs text-slate-600 dark:text-slate-400">
          No saved questions yet. Bookmark questions during a test or complete an exam to track mistakes.
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => {
            const isOpen = revealed.has(item.id);
            const q = item.question;
            return (
              <div key={item.id} className="glass-card rounded-3xl p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs">
                    <span className="rounded-xl bg-indigo-500/15 px-2.5 py-1 font-bold text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300">
                      {item.exam_name}
                    </span>
                    <span className="text-slate-600 dark:text-slate-400">{item.test_title}</span>
                    {item.is_mistake && (
                      <span className="rounded-xl bg-rose-500/15 px-2 py-0.5 text-[11px] font-bold text-rose-700 dark:bg-rose-500/20 dark:text-rose-300">
                        Auto-Wrong (7d)
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() =>
                        setRevealed((prev) => {
                          const next = new Set(prev);
                          if (next.has(item.id)) next.delete(item.id);
                          else next.add(item.id);
                          return next;
                        })
                      }
                      className="glass-pill flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-bold text-cyan-700 dark:text-cyan-300"
                    >
                      {isOpen ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                      {isOpen ? "Hide Answer" : "Reveal Answer"}
                    </button>
                    <button
                      onClick={() => removeBookmark(item)}
                      className="glass-pill rounded-xl p-1.5 text-slate-600 hover:text-rose-600 dark:text-slate-400 dark:hover:text-rose-400"
                      title="Remove from vault"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                <MathText text={q.question} className="text-sm font-semibold text-slate-900 dark:text-white" />
                {q.question_hi && (
                  <MathText text={q.question_hi} className="mt-1.5 text-xs text-indigo-800 dark:text-indigo-200" />
                )}

                <div className="mt-4 grid gap-2 sm:grid-cols-2">
                  {q.options.map((opt, idx) => {
                    const isCorrect = isOpen && idx === q.correct_index;
                    return (
                      <div
                        key={idx}
                        className={`flex items-start gap-2 rounded-2xl border p-3 text-xs ${
                          isCorrect
                            ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-900 dark:border-emerald-400/70 dark:bg-emerald-500/20 dark:text-emerald-100"
                            : "border-slate-300/60 bg-white/60 text-slate-800 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-100"
                        }`}
                      >
                        <span className="font-extrabold">{String.fromCharCode(65 + idx)}.</span>
                        <MathText text={opt} />
                        {isCorrect && (
                          <CheckCircle2 className="ml-auto h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                        )}
                      </div>
                    );
                  })}
                </div>

                {isOpen && q.explanation && (
                  <div className="mt-3 rounded-2xl border border-indigo-400/30 bg-indigo-500/10 p-3 text-xs text-slate-800 dark:text-slate-100">
                    <MathText text={q.explanation} />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
