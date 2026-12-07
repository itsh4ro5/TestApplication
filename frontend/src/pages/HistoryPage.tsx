import React, { useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, History, PlayCircle, RotateCcw } from "lucide-react";
import { api } from "../api";
import type { AttemptHistoryItem, User } from "../types";

interface HistoryPageProps {
  user: User | null;
  onViewAttempt: (attemptId: string) => void;
  onOpenAuth: () => void;
}

function formatOrdinal(n: number): string {
  const mod100 = n % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${n}th Attempt`;
  const mod10 = n % 10;
  if (mod10 === 1) return `${n}st Attempt`;
  if (mod10 === 2) return `${n}nd Attempt`;
  if (mod10 === 3) return `${n}rd Attempt`;
  return `${n}th Attempt`;
}

export const HistoryPage: React.FC<HistoryPageProps> = ({
  user,
  onViewAttempt,
  onOpenAuth,
}) => {
  const [attempts, setAttempts] = useState<AttemptHistoryItem[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!user) return;
    setLoading(true);
    api
      .myHistory()
      .then((res) => setAttempts(res.attempts))
      .finally(() => setLoading(false));
  }, [user?.id]);

  if (!user) {
    return (
      <div className="glass-panel rounded-3xl p-10 text-center">
        <History className="mx-auto mb-3 h-10 w-10 text-indigo-600 dark:text-indigo-400" />
        <h2 className="text-xl font-extrabold text-slate-900 dark:text-white">Your Synced Attempt History</h2>
        <p className="mx-auto mt-2 max-w-md text-xs text-slate-600 dark:text-slate-400">
          Sign in once to view every test you attempted, resume unfinished tests from another device, and review full solutions anytime.
        </p>
        <button
          onClick={onOpenAuth}
          className="glass-btn-primary mt-5 rounded-2xl px-6 py-2.5 text-xs font-bold"
        >
          Sign In / Create Free Account
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="glass-panel rounded-3xl p-5">
        <h2 className="flex items-center gap-2 text-xl font-extrabold text-slate-900 dark:text-white">
          <History className="h-5 w-5 text-cyan-600 dark:text-cyan-400" />
          Attempt History & Scorecards
        </h2>
        <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
          Shows your latest attempt per test (repeated tests display their attempt badge cleanly).
        </p>
      </div>

      {loading ? (
        <div className="glass-card rounded-3xl p-8 text-center text-xs text-slate-600 dark:text-slate-400">
          Loading attempt history...
        </div>
      ) : attempts.length === 0 ? (
        <div className="glass-panel rounded-3xl p-10 text-center text-xs text-slate-600 dark:text-slate-400">
          You have not started any mock tests yet. Head to Exams to start practicing!
        </div>
      ) : (
        <div className="grid gap-3">
          {attempts.map((a) => {
            const attemptNum = a.attempt_number || 1;
            return (
              <button
                key={a.id}
                onClick={() => onViewAttempt(a.id)}
                className="glass-card glass-card-hover flex flex-wrap items-center justify-between gap-4 rounded-3xl p-5 text-left"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className="rounded-full px-2.5 py-0.5 text-[10px] font-bold text-white"
                      style={{ backgroundColor: `${a.exam_color || "#6366f1"}cc` }}
                    >
                      {a.exam_name}
                    </span>
                    <span className="glass-pill rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase text-slate-700 dark:text-slate-300">
                      {a.mode}
                    </span>
                    {attemptNum > 1 && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-indigo-500/15 px-2.5 py-0.5 text-[10px] font-bold text-indigo-700 ring-1 ring-indigo-500/30 dark:text-indigo-300">
                        <RotateCcw className="h-2.5 w-2.5" />
                        {formatOrdinal(attemptNum)}
                      </span>
                    )}
                    <span className="text-[11px] text-slate-600 dark:text-slate-400">
                      {new Date(a.completed_at || a.started_at).toLocaleString()}
                    </span>
                  </div>
                  <p className="truncate text-base font-extrabold text-slate-900 dark:text-white">
                    {a.test_title}
                  </p>
                </div>

                <div className="flex items-center gap-5">
                  {a.status === "completed" ? (
                    <>
                      <div className="text-right">
                        <p className="text-base font-extrabold text-emerald-700 dark:text-emerald-400">
                          {a.score}
                          <span className="text-xs font-normal text-slate-600 dark:text-slate-400">
                            /{a.max_score}
                          </span>
                        </p>
                        <p className="text-[11px] text-slate-600 dark:text-slate-400">
                          {a.accuracy}% acc • ✓ {a.correct_count} / ✕ {a.wrong_count}
                        </p>
                      </div>
                      <div className="glass-pill flex items-center gap-1 rounded-xl px-3 py-2 text-xs font-bold text-indigo-700 dark:text-indigo-300">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Review
                      </div>
                    </>
                  ) : (
                    <div className="glass-btn-primary flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-bold">
                      <PlayCircle className="h-3.5 w-3.5" /> Resume <ArrowRight className="h-3.5 w-3.5" />
                    </div>
                  )}
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};
