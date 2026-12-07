import React, { useMemo, useState } from "react";
import {
  ArrowLeft,
  Award,
  Bookmark,
  CheckCircle2,
  Clock,
  MinusCircle,
  Trophy,
  XCircle,
} from "lucide-react";
import { api } from "../api";
import { MathText } from "../components/MathText";
import type { AttemptResult } from "../types";

interface ResultsViewProps {
  result: AttemptResult;
  onBack: () => void;
  onOpenLeaderboard: (testId: string) => void;
}

export const ResultsView: React.FC<ResultsViewProps> = ({
  result,
  onBack,
  onOpenLeaderboard,
}) => {
  const [filter, setFilter] = useState<"all" | "correct" | "wrong" | "skipped">("all");
  const [bookmarked, setBookmarked] = useState<Set<string>>(new Set());

  const filteredQuestions = useMemo(() => {
    if (filter === "all") return result.review;
    return result.review.filter((q) => q.status === filter);
  }, [result.review, filter]);

  const mins = Math.floor(result.time_taken_seconds / 60);
  const secs = result.time_taken_seconds % 60;

  const toggleBookmark = async (qid: string) => {
    try {
      const res = await api.toggleBookmark(result.test_id, qid);
      setBookmarked((prev) => {
        const next = new Set(prev);
        if (res.bookmarked) next.add(qid);
        else next.delete(qid);
        return next;
      });
    } catch {
      // ignore
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          onClick={onBack}
          className="glass-pill flex items-center gap-2 rounded-2xl px-4 py-2 text-xs font-bold"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Dashboard
        </button>
        <button
          onClick={() => onOpenLeaderboard(result.test_id)}
          className="glass-btn-primary flex items-center gap-2 rounded-2xl px-5 py-2.5 text-xs font-bold"
        >
          <Trophy className="h-4 w-4" /> View Test Leaderboard
        </button>
      </div>

      {/* Scorecard Hero */}
      <section className="glass-panel rounded-3xl p-6 sm:p-8">
        <div className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
          <div>
            <span className="glass-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold text-indigo-700 dark:text-indigo-400">
              <Award className="h-3.5 w-3.5" /> {result.exam_name}
            </span>
            <h2 className="mt-2.5 text-2xl font-extrabold text-slate-900 dark:text-white">
              {result.test_title}
            </h2>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              Completed in {mins}m {secs}s •{" "}
              {result.rank ? `Rank #${result.rank} of ${result.total_participants}` : "Graded"}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="glass-card rounded-2xl px-4 py-3 text-center">
              <p className="text-xl font-extrabold text-indigo-700 dark:text-indigo-400">
                {result.score}
                <span className="text-xs font-normal text-slate-600 dark:text-slate-400">/{result.max_score}</span>
              </p>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">Score</p>
            </div>
            <div className="glass-card rounded-2xl px-4 py-3 text-center">
              <p className="text-xl font-extrabold text-cyan-700 dark:text-cyan-400">{result.accuracy}%</p>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">Accuracy</p>
            </div>
            <div className="glass-card rounded-2xl px-4 py-3 text-center">
              <p className="text-xl font-extrabold text-emerald-700 dark:text-emerald-400">
                {result.correct_count}
              </p>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">Correct</p>
            </div>
            <div className="glass-card rounded-2xl px-4 py-3 text-center">
              <p className="text-xl font-extrabold text-rose-700 dark:text-rose-400">{result.wrong_count}</p>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">Wrong ({result.skipped_count} skip)</p>
            </div>
          </div>
        </div>

        {/* Section Breakdown */}
        {result.sections && result.sections.length > 0 && (
          <div className="mt-6 grid gap-3 border-t border-slate-300/60 pt-5 dark:border-white/10 sm:grid-cols-2 lg:grid-cols-3">
            {result.sections.map((sec) => {
              const pct = sec.max_score > 0 ? Math.max(0, Math.round((sec.score / sec.max_score) * 100)) : 0;
              return (
                <div key={sec.section} className="glass-card rounded-2xl p-3.5">
                  <div className="flex items-center justify-between text-xs font-bold">
                    <span className="text-slate-900 dark:text-white">{sec.section}</span>
                    <span className="text-indigo-700 dark:text-indigo-300">
                      {sec.score}/{sec.max_score}
                    </span>
                  </div>
                  <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-300/70 dark:bg-white/10">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-cyan-400"
                      style={{ width: `${Math.min(100, pct)}%` }}
                    />
                  </div>
                  <p className="mt-2 text-[11px] text-slate-600 dark:text-slate-400">
                    ✓ {sec.correct} • ✕ {sec.wrong} • − {sec.skipped}
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Filter Pills */}
      <div className="flex flex-wrap gap-2">
        {(
          [
            ["all", `All (${result.review.length})`],
            ["correct", `Correct (${result.correct_count})`],
            ["wrong", `Wrong (${result.wrong_count})`],
            ["skipped", `Skipped (${result.skipped_count})`],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setFilter(key)}
            className={`rounded-2xl px-4 py-2 text-xs font-bold transition ${
              filter === key ? "glass-btn-primary" : "glass-pill text-slate-700 dark:text-slate-300"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Detailed Solutions */}
      <div className="space-y-4">
        {filteredQuestions.map((q, idx) => (
          <div key={q.id} className="glass-card rounded-3xl p-5 sm:p-6">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="glass-pill rounded-xl px-2.5 py-1 text-xs font-bold">#{idx + 1}</span>
                {q.status === "correct" && (
                  <span className="flex items-center gap-1 rounded-xl bg-emerald-500/20 px-2.5 py-1 text-xs font-bold text-emerald-800 dark:text-emerald-300">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Correct
                  </span>
                )}
                {q.status === "wrong" && (
                  <span className="flex items-center gap-1 rounded-xl bg-rose-500/20 px-2.5 py-1 text-xs font-bold text-rose-800 dark:text-rose-300">
                    <XCircle className="h-3.5 w-3.5" /> Wrong
                  </span>
                )}
                {q.status === "skipped" && (
                  <span className="flex items-center gap-1 rounded-xl bg-slate-500/20 px-2.5 py-1 text-xs font-bold text-slate-700 dark:text-slate-300">
                    <MinusCircle className="h-3.5 w-3.5" /> Skipped
                  </span>
                )}
                {q.time_spent ? (
                  <span className="flex items-center gap-1 text-[11px] text-slate-600 dark:text-slate-400">
                    <Clock className="h-3 w-3" /> {q.time_spent}s
                  </span>
                ) : null}
              </div>

              <button
                onClick={() => toggleBookmark(q.id)}
                className={`glass-pill rounded-xl p-1.5 ${
                  bookmarked.has(q.id)
                    ? "text-amber-600 dark:text-amber-400"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                }`}
                title="Bookmark question"
              >
                <Bookmark className="h-4 w-4" />
              </button>
            </div>

            <div className="text-sm font-semibold text-slate-900 dark:text-white">
              <MathText text={q.question} />
              {q.question_hi && (
                <div className="mt-1.5 text-xs font-normal text-indigo-800 dark:text-indigo-200">
                  <MathText text={q.question_hi} />
                </div>
              )}
            </div>

            <div className="mt-4 grid gap-2 sm:grid-cols-2">
              {q.options.map((opt, optIdx) => {
                const isCorrect = optIdx === q.correct_index;
                const isSelected = optIdx === q.selected_index;
                let cls =
                  "border-slate-300/60 bg-white/65 text-slate-800 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-100";
                if (isCorrect)
                  cls =
                    "border-emerald-500/70 bg-emerald-500/15 text-emerald-900 dark:border-emerald-400/70 dark:bg-emerald-500/20 dark:text-emerald-100";
                else if (isSelected)
                  cls =
                    "border-rose-500/70 bg-rose-500/15 text-rose-900 dark:border-rose-400/70 dark:bg-rose-500/20 dark:text-rose-100";
                return (
                  <div key={optIdx} className={`flex items-start gap-2.5 rounded-2xl border p-3 text-xs ${cls}`}>
                    <span className="font-extrabold">{String.fromCharCode(65 + optIdx)}.</span>
                    <MathText text={opt} />
                  </div>
                );
              })}
            </div>

            {(q.explanation || q.explanation_hi) && (
              <div className="mt-4 rounded-2xl border border-indigo-400/30 bg-indigo-500/10 p-3.5 text-xs text-slate-800 dark:text-slate-100">
                <p className="mb-1 font-extrabold text-indigo-700 dark:text-indigo-300">Solution</p>
                {q.explanation && <MathText text={q.explanation} />}
                {q.explanation_hi && (
                  <div className="mt-1.5 text-indigo-800 dark:text-indigo-200">
                    <MathText text={q.explanation_hi} />
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};
