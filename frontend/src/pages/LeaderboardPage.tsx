import React, { useEffect, useState } from "react";
import { Award, Clock, Crown, Medal, Target, Trophy } from "lucide-react";
import { api } from "../api";
import type { ExamTopic, LeaderboardEntry, TestSummary, User } from "../types";

interface LeaderboardPageProps {
  user: User | null;
  exams: ExamTopic[];
  tests: TestSummary[];
  initialTestId?: string;
  targetExamId?: string | null;
  onOpenAuth: () => void;
}

export const LeaderboardPage: React.FC<LeaderboardPageProps> = ({
  user,
  exams,
  tests,
  initialTestId,
  targetExamId,
  onOpenAuth,
}) => {
  const [scope, setScope] = useState<"global" | "exam" | "test">(
    initialTestId ? "test" : targetExamId ? "exam" : "global"
  );
  const [selectedExamId, setSelectedExamId] = useState<string>(
    (targetExamId && exams.some((e) => e.id === targetExamId) ? targetExamId : "") || exams[0]?.id || ""
  );
  const [selectedTestId, setSelectedTestId] = useState<string>(initialTestId || tests[0]?.id || "");
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [myRank, setMyRank] = useState<LeaderboardEntry | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (initialTestId) {
      setScope("test");
      setSelectedTestId(initialTestId);
    }
  }, [initialTestId]);

  useEffect(() => {
    if (!initialTestId && targetExamId && exams.some((e) => e.id === targetExamId)) {
      setSelectedExamId(targetExamId);
    }
  }, [targetExamId, exams, initialTestId]);

  useEffect(() => {
    if (!user) return;
    let active = true;
    setLoading(true);
    const params =
      scope === "exam" && selectedExamId
        ? { examId: selectedExamId }
        : scope === "test" && selectedTestId
          ? { testId: selectedTestId }
          : undefined;
    api
      .leaderboard(params)
      .then((res) => {
        if (!active) return;
        setEntries(res.entries);
        setMyRank(res.my_rank);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [user?.id, scope, selectedExamId, selectedTestId]);

  if (!user) {
    return (
      <div className="glass-panel rounded-3xl p-10 text-center">
        <Trophy className="mx-auto mb-3 h-10 w-10 text-amber-500 dark:text-amber-400" />
        <h2 className="text-xl font-extrabold text-slate-900 dark:text-white">Live Aspirant Leaderboard</h2>
        <p className="mx-auto mt-2 max-w-md text-xs text-slate-600 dark:text-slate-400">
          Sign in once to view live All-India style rankings, compare your accuracy with aspirants, and check exam-wise standings.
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

  const topThree = entries.slice(0, 3);

  return (
    <div className="space-y-6">
      <div className="glass-panel flex flex-col gap-4 rounded-3xl p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-extrabold text-slate-900 dark:text-white">
            <Trophy className="h-5 w-5 text-amber-600 dark:text-amber-400" />
            Live Aspirant Leaderboard
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Ranked by highest best-score, accuracy, and faster completion time.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="glass-pill grid grid-cols-3 rounded-2xl p-1 text-xs font-bold">
            {(["global", "exam", "test"] as const).map((s) => (
              <button
                key={s}
                onClick={() => setScope(s)}
                className={`rounded-xl px-3.5 py-1.5 capitalize transition ${
                  scope === s ? "bg-indigo-500 text-white" : "text-slate-700 dark:text-slate-300"
                }`}
              >
                {s}
              </button>
            ))}
          </div>

          {scope === "exam" && exams.length > 0 && (
            <select
              value={selectedExamId}
              onChange={(e) => setSelectedExamId(e.target.value)}
              className="glass-input rounded-2xl px-3 py-2 text-xs"
            >
              {exams.map((ex) => (
                <option key={ex.id} value={ex.id} className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
                  {ex.name}
                </option>
              ))}
            </select>
          )}

          {scope === "test" && tests.length > 0 && (
            <select
              value={selectedTestId}
              onChange={(e) => setSelectedTestId(e.target.value)}
              className="glass-input max-w-[240px] rounded-2xl px-3 py-2 text-xs"
            >
              {tests.map((t) => (
                <option key={t.id} value={t.id} className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
                  {t.title}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      {/* My Rank Highlight */}
      {myRank && (
        <div className="glass-card flex flex-wrap items-center justify-between gap-4 rounded-3xl border-indigo-400/50 bg-indigo-500/15 px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-indigo-500 font-extrabold text-white">
              #{myRank.rank}
            </div>
            <div>
              <p className="text-sm font-extrabold text-slate-900 dark:text-white">
                Your Standing ({myRank.display_name})
              </p>
              <p className="text-xs text-slate-700 dark:text-slate-300">
                {myRank.attempts_count} attempt(s) • {myRank.accuracy}% avg accuracy
              </p>
            </div>
          </div>
          <div className="text-right">
            <p className="text-xl font-extrabold text-cyan-700 dark:text-cyan-300">{myRank.score} pts</p>
            <p className="text-[11px] text-slate-600 dark:text-slate-400">Best Total</p>
          </div>
        </div>
      )}

      {/* Top 3 Podium */}
      {!loading && topThree.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-3">
          {topThree.map((entry) => {
            const isFirst = entry.rank === 1;
            return (
              <div
                key={entry.user_id}
                className={`glass-panel relative overflow-hidden rounded-3xl p-5 text-center ${
                  isFirst ? "border-amber-500/50 ring-1 ring-amber-400/40" : ""
                }`}
              >
                <div className="mb-3 flex justify-center">
                  <div
                    className="relative flex h-14 w-14 items-center justify-center rounded-2xl text-xl font-extrabold text-white shadow-lg"
                    style={{ backgroundColor: entry.avatar_color || "#6366f1" }}
                  >
                    {entry.display_name.slice(0, 1).toUpperCase()}
                    <span className="absolute -right-2 -top-2 flex h-7 w-7 items-center justify-center rounded-full bg-slate-900/90 ring-1 ring-white/20">
                      {entry.rank === 1 ? (
                        <Crown className="h-4 w-4 text-amber-400" />
                      ) : entry.rank === 2 ? (
                        <Medal className="h-4 w-4 text-slate-300" />
                      ) : (
                        <Award className="h-4 w-4 text-amber-500" />
                      )}
                    </span>
                  </div>
                </div>
                <p className="truncate text-base font-extrabold text-slate-900 dark:text-white">
                  {entry.display_name}
                </p>
                <p className="text-xs text-slate-600 dark:text-slate-400">@{entry.username}</p>
                <div className="mt-4 flex items-center justify-center gap-4 text-xs">
                  <span className="font-extrabold text-indigo-700 dark:text-indigo-300">{entry.score} pts</span>
                  <span className="font-bold text-emerald-700 dark:text-emerald-400">{entry.accuracy}%</span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Full Table */}
      <div className="glass-panel overflow-hidden rounded-3xl">
        {loading ? (
          <div className="p-10 text-center text-xs text-slate-600 dark:text-slate-400">
            Loading leaderboard...
          </div>
        ) : entries.length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-600 dark:text-slate-400">
            No completed attempts in this filter yet. Finish a test to claim Rank #1!
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-300/60 text-[11px] uppercase tracking-wider text-slate-600 dark:border-white/10 dark:text-slate-400">
                <tr>
                  <th className="px-5 py-3.5">Rank</th>
                  <th className="px-5 py-3.5">Aspirant</th>
                  <th className="px-5 py-3.5">Score</th>
                  <th className="px-5 py-3.5">Accuracy</th>
                  <th className="px-5 py-3.5">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200/70 dark:divide-white/5">
                {entries.map((entry) => (
                  <tr
                    key={entry.user_id}
                    className={`transition hover:bg-slate-900/[0.03] dark:hover:bg-white/[0.04] ${
                      entry.is_me ? "bg-indigo-500/15" : ""
                    }`}
                  >
                    <td className="px-5 py-3.5 font-extrabold text-slate-900 dark:text-white">
                      #{entry.rank}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-2.5">
                        <span
                          className="flex h-7 w-7 items-center justify-center rounded-xl text-[11px] font-bold text-white"
                          style={{ backgroundColor: entry.avatar_color || "#6366f1" }}
                        >
                          {entry.display_name.slice(0, 1).toUpperCase()}
                        </span>
                        <div>
                          <p className="font-bold text-slate-900 dark:text-white">
                            {entry.display_name}
                            {entry.is_me && (
                              <span className="ml-1.5 rounded bg-indigo-500/20 px-1.5 py-0.5 text-[10px] font-bold text-indigo-800 dark:bg-indigo-500/30 dark:text-indigo-200">
                                You
                              </span>
                            )}
                          </p>
                          <p className="text-[11px] text-slate-600 dark:text-slate-400">@{entry.username}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3.5 font-extrabold text-cyan-700 dark:text-cyan-300">
                      {entry.score}
                      <span className="font-normal text-slate-600 dark:text-slate-400">/{entry.max_score}</span>
                    </td>
                    <td className="px-5 py-3.5">
                      <span className="inline-flex items-center gap-1 font-semibold text-emerald-700 dark:text-emerald-400">
                        <Target className="h-3.5 w-3.5" /> {entry.accuracy}%
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-slate-700 dark:text-slate-300">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5 text-slate-500 dark:text-slate-400" />
                        {Math.floor(entry.time_taken_seconds / 60)}m {entry.time_taken_seconds % 60}s
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
