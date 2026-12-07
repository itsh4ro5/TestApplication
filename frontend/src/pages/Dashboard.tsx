import React, { useMemo, useState } from "react";
import {
  Activity,
  ArrowRight,
  Award,
  BookOpen,
  Briefcase,
  CheckCircle2,
  Clock,
  FileJson,
  Flame,
  GraduationCap,
  HeartHandshake,
  Play,
  RotateCcw,
  Shield,
  Ticket,
  Trophy,
  Zap,
} from "lucide-react";
import { BreakingTicker } from "../components/BreakingTicker";
import type { AttemptHistoryItem, ExamTopic, PortalSummary, TestSummary, User, UserStats } from "../types";
import type { NavTab } from "../components/GlassLayout";

interface DashboardProps {
  user: User | null;
  hasAdmin: boolean;
  exams: ExamTopic[];
  allTests: TestSummary[];
  portal: PortalSummary | null;
  counts: {
    exams: number;
    tests: number;
    questions: number;
    completed_attempts: number;
    aspirants: number;
    active_jobs?: number;
  };
  myStats: UserStats | null;
  recentAttempts: AttemptHistoryItem[];
  onStartTest: (testId: string, mode: "exam" | "practice") => void;
  onViewAttempt: (attemptId: string) => void;
  onOpenUpdate: (slugOrId: string) => void;
  onNavigate: (tab: NavTab) => void;
  onOpenAuth: () => void;
  onEditProfile: () => void;
  onOpenUpload: () => void;
}

export const Dashboard: React.FC<DashboardProps> = ({
  user,
  hasAdmin,
  exams,
  allTests,
  portal,
  counts,
  myStats,
  recentAttempts,
  onStartTest,
  onViewAttempt,
  onOpenUpdate,
  onNavigate,
  onOpenAuth,
  onEditProfile,
  onOpenUpload,
}) => {
  const isAdmin = user?.role === "admin";
  const targetExam = useMemo(
    () => (user?.target_exam_id ? exams.find((e) => e.id === user.target_exam_id) || null : null),
    [exams, user?.target_exam_id]
  );
  const [showAllExams, setShowAllExams] = useState(false);

  const displayTests = useMemo(() => {
    if (targetExam && !showAllExams) {
      const allowed = new Set(targetExam.descendant_ids || [targetExam.id]);
      return allTests.filter((t) => allowed.has(t.exam_id)).slice(0, 6);
    }
    return allTests.slice(0, 6);
  }, [allTests, targetExam, showAllExams]);

  return (
    <div className="space-y-6">
      {/* Breaking News Live Ticker */}
      <BreakingTicker items={portal?.ticker || []} onOpenUpdate={onOpenUpdate} />

      {/* First-Time Admin Onboarding Notice */}
      {!hasAdmin && (
        <div className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl border-amber-500/40 bg-amber-500/10 px-5 py-3.5 text-xs">
          <div className="flex items-center gap-2.5 text-amber-900 dark:text-amber-100">
            <Shield className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
            <span>
              <strong>Admin Setup:</strong> No admin account registered yet — the first real account you register becomes the Platform Admin!
            </span>
          </div>
          <button
            onClick={onOpenAuth}
            className="glass-btn-primary rounded-xl px-4 py-1.5 text-xs font-bold"
          >
            Claim Admin Account
          </button>
        </div>
      )}

      {/* Hero Banner */}
      <section className="glass-panel relative overflow-hidden rounded-3xl p-6 sm:p-8">
        <div className="pointer-events-none absolute -right-12 -top-12 h-48 w-48 rounded-full bg-indigo-500/20 blur-3xl" />
        <div className="pointer-events-none absolute bottom-0 right-1/3 h-36 w-36 rounded-full bg-cyan-400/15 blur-3xl" />

        <div className="relative flex flex-col justify-between gap-6 md:flex-row md:items-center">
          <div className="max-w-2xl space-y-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <div className="glass-pill inline-flex items-center gap-2 rounded-full px-3.5 py-1 text-xs font-bold text-emerald-700 dark:text-emerald-400">
                <HeartHandshake className="h-3.5 w-3.5" />
                100% Free Open Mock Tests & Live Leaderboards for Students
              </div>
              {user && (
                <button
                  onClick={onEditProfile}
                  className="glass-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold text-indigo-700 transition hover:border-indigo-500/50 dark:text-indigo-300"
                >
                  <GraduationCap className="h-3.5 w-3.5" />
                  {targetExam ? `Preparing: ${targetExam.name}` : "Set Target Exam"}
                </button>
              )}
            </div>
            <h2 className="text-2xl font-extrabold tracking-tight text-slate-900 dark:text-white sm:text-3xl">
              {user ? `Welcome back, ${user.display_name}` : "Practice Free. Compete Fairly."}
            </h2>
            <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300">
              {targetExam
                ? `Focused on ${targetExam.name} (${targetExam.test_count ?? 0} test${(targetExam.test_count ?? 0) === 1 ? "" : "s"}, ${targetExam.total_questions ?? 0} questions). Synced seamlessly across your PC and phone.`
                : "Real CBT Exam Mode, bilingual English + Hindi questions, instant Practice solutions, Mistake Vault, and live All-India style rankings — synced seamlessly across your PC and phone."}
            </p>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              onClick={() => onNavigate("exams")}
              className="glass-btn-primary flex items-center gap-2 rounded-2xl px-5 py-3 text-sm font-bold"
            >
              <Play className="h-4 w-4" />
              Explore Tests
            </button>
            <button
              onClick={() => onNavigate("jobs")}
              className="glass-card glass-card-hover flex items-center gap-2 rounded-2xl border-cyan-500/35 px-5 py-3 text-sm font-bold"
            >
              <Briefcase className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
              Latest Govt Jobs
            </button>
            {isAdmin && (
              <button
                onClick={onOpenUpload}
                className="glass-card glass-card-hover flex items-center gap-2 rounded-2xl px-4 py-3 text-sm font-bold"
              >
                <FileJson className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                Upload JSON
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Metrics Row (Clickable Quick Navigation Cards + Active Govt Jobs) */}
      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5 sm:gap-4">
        <button
          type="button"
          onClick={() => onNavigate("exams")}
          className="glass-card glass-card-hover rounded-3xl p-4 text-left sm:p-5"
        >
          <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-2xl bg-indigo-500/20 text-indigo-600 dark:text-indigo-400">
            <BookOpen className="h-5 w-5" />
          </div>
          <p className="text-2xl font-extrabold text-slate-900 dark:text-white">
            {targetExam ? targetExam.name : counts.exams}
          </p>
          <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
            {targetExam ? "Your Target Exam" : "Exam Categories"}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("exams")}
          className="glass-card glass-card-hover rounded-3xl p-4 text-left sm:p-5"
        >
          <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-2xl bg-cyan-500/20 text-cyan-700 dark:text-cyan-400">
            <FileJson className="h-5 w-5" />
          </div>
          <p className="text-2xl font-extrabold text-slate-900 dark:text-white">
            {targetExam ? (targetExam.test_count ?? 0) : counts.tests}
          </p>
          <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
            {targetExam
              ? `${targetExam.name} Tests (${targetExam.total_questions ?? 0} Qs)`
              : `Free Tests (${counts.questions} Qs)`}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("jobs")}
          className="glass-card glass-card-hover rounded-3xl border-amber-500/30 p-4 text-left sm:p-5"
        >
          <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-2xl bg-amber-500/20 text-amber-700 dark:text-amber-400">
            <Briefcase className="h-5 w-5" />
          </div>
          <p className="text-2xl font-extrabold text-slate-900 dark:text-white">
            {counts.active_jobs ?? portal?.counts?.active_jobs ?? 0}
          </p>
          <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
            Active Govt Jobs
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate(myStats ? "history" : "leaderboard")}
          className="glass-card glass-card-hover rounded-3xl p-4 text-left sm:p-5"
        >
          <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-500/20 text-emerald-700 dark:text-emerald-400">
            <CheckCircle2 className="h-5 w-5" />
          </div>
          <p className="text-2xl font-extrabold text-slate-900 dark:text-white">
            {myStats ? `${myStats.avg_accuracy}%` : counts.aspirants}
          </p>
          <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
            {myStats ? "Overall Accuracy (Unique)" : "Active Aspirants"}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("history")}
          className="glass-card glass-card-hover col-span-2 rounded-3xl p-4 text-left sm:col-span-1 sm:p-5"
        >
          <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-2xl bg-fuchsia-500/20 text-fuchsia-700 dark:text-fuchsia-400">
            <Trophy className="h-5 w-5" />
          </div>
          <p className="text-2xl font-extrabold text-slate-900 dark:text-white">
            {myStats ? myStats.completed_tests : counts.completed_attempts}
          </p>
          <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
            {myStats ? "Unique Tests Completed" : "Tests Attempted"}
          </p>
        </button>
      </section>

      {/* Sarkari Result Style 3-Column Portal Grid */}
      {portal && (
        <section className="grid gap-4 lg:grid-cols-3">
          {/* Column 1: Latest Jobs */}
          <div className="glass-panel flex flex-col justify-between rounded-3xl p-5">
            <div>
              <div className="flex items-center justify-between border-b border-slate-300/60 pb-3 dark:border-white/10">
                <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900 dark:text-white">
                  <Briefcase className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                  Latest Jobs
                </h3>
                <span className="rounded-full bg-indigo-500/20 px-2 py-0.5 text-[10px] font-extrabold text-indigo-700 dark:text-indigo-300">
                  {portal.counts.active_jobs} Live
                </span>
              </div>
              <div className="mt-3 space-y-2">
                {portal.latest_jobs.slice(0, 6).map((job, idx) => (
                  <button
                    key={job.id}
                    type="button"
                    onClick={() => onOpenUpdate(job.slug || job.id)}
                    className="glass-card glass-card-hover flex w-full items-start justify-between gap-2 rounded-2xl px-3.5 py-2.5 text-left"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-bold text-slate-900 dark:text-white">
                        {job.title}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-600 dark:text-slate-400">
                        {job.state_or_board}
                        {job.important_dates?.last_date ? ` • Last: ${job.important_dates.last_date}` : ""}
                      </p>
                    </div>
                    {idx < 2 && (
                      <span className="shrink-0 rounded-md bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-extrabold text-rose-700 dark:text-rose-300">
                        NEW
                      </span>
                    )}
                  </button>
                ))}
                {portal.latest_jobs.length === 0 && (
                  <p className="py-4 text-center text-xs text-slate-500 dark:text-slate-400">
                    No jobs posted yet.
                  </p>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("jobs")}
              className="mt-4 flex items-center justify-center gap-1.5 rounded-2xl bg-indigo-500/15 py-2 text-xs font-extrabold text-indigo-700 transition hover:bg-indigo-500/25 dark:text-indigo-300"
            >
              View All Jobs <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>

          {/* Column 2: Admit Cards */}
          <div className="glass-panel flex flex-col justify-between rounded-3xl p-5">
            <div>
              <div className="flex items-center justify-between border-b border-slate-300/60 pb-3 dark:border-white/10">
                <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900 dark:text-white">
                  <Ticket className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
                  Admit Cards
                </h3>
                <span className="rounded-full bg-cyan-500/20 px-2 py-0.5 text-[10px] font-extrabold text-cyan-800 dark:text-cyan-300">
                  {portal.counts.admit_cards} Live
                </span>
              </div>
              <div className="mt-3 space-y-2">
                {portal.admit_cards.slice(0, 6).map((ac) => (
                  <button
                    key={ac.id}
                    type="button"
                    onClick={() => onOpenUpdate(ac.slug || ac.id)}
                    className="glass-card glass-card-hover flex w-full items-start justify-between gap-2 rounded-2xl px-3.5 py-2.5 text-left"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-bold text-slate-900 dark:text-white">
                        {ac.title}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-600 dark:text-slate-400">
                        {ac.state_or_board}
                        {ac.important_dates?.exam_date ? ` • Exam: ${ac.important_dates.exam_date}` : ""}
                      </p>
                    </div>
                  </button>
                ))}
                {portal.admit_cards.length === 0 && (
                  <p className="py-4 text-center text-xs text-slate-500 dark:text-slate-400">
                    No admit card alerts yet.
                  </p>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("admit_results")}
              className="mt-4 flex items-center justify-center gap-1.5 rounded-2xl bg-cyan-500/15 py-2 text-xs font-extrabold text-cyan-800 transition hover:bg-cyan-500/25 dark:text-cyan-300"
            >
              View All Admit Cards <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>

          {/* Column 3: Results & Answer Keys */}
          <div className="glass-panel flex flex-col justify-between rounded-3xl p-5">
            <div>
              <div className="flex items-center justify-between border-b border-slate-300/60 pb-3 dark:border-white/10">
                <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900 dark:text-white">
                  <Award className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                  Results & Answer Keys
                </h3>
                <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 text-[10px] font-extrabold text-emerald-800 dark:text-emerald-300">
                  {portal.counts.results} Live
                </span>
              </div>
              <div className="mt-3 space-y-2">
                {portal.results_and_keys.slice(0, 6).map((rk) => (
                  <button
                    key={rk.id}
                    type="button"
                    onClick={() => onOpenUpdate(rk.slug || rk.id)}
                    className="glass-card glass-card-hover flex w-full items-start justify-between gap-2 rounded-2xl px-3.5 py-2.5 text-left"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-bold text-slate-900 dark:text-white">
                        {rk.title}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-600 dark:text-slate-400">
                        {rk.state_or_board}
                        {rk.important_dates?.declared_date
                          ? ` • Declared: ${rk.important_dates.declared_date}`
                          : ""}
                      </p>
                    </div>
                    <span className="shrink-0 rounded-md bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-bold text-emerald-700 dark:text-emerald-300">
                      {rk.category === "answer_key" ? "Key" : "Result"}
                    </span>
                  </button>
                ))}
                {portal.results_and_keys.length === 0 && (
                  <p className="py-4 text-center text-xs text-slate-500 dark:text-slate-400">
                    No results published yet.
                  </p>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("admit_results")}
              className="mt-4 flex items-center justify-center gap-1.5 rounded-2xl bg-emerald-500/15 py-2 text-xs font-extrabold text-emerald-800 transition hover:bg-emerald-500/25 dark:text-emerald-300"
            >
              View All Results <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </section>
      )}

      {/* Main Grid */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Featured Mock Tests */}
        <section className="space-y-4 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2 px-1">
            <h3 className="flex items-center gap-2 text-base font-extrabold text-slate-900 dark:text-white">
              <Flame className="h-4 w-4 text-amber-600 dark:text-amber-400" />
              {targetExam && !showAllExams ? `${targetExam.name} Mock Tests` : "Popular Mock Tests"}
            </h3>
            <div className="flex items-center gap-2">
              {targetExam && (
                <button
                  onClick={() => setShowAllExams((v) => !v)}
                  className="glass-pill rounded-xl px-3 py-1 text-[11px] font-bold text-slate-700 dark:text-slate-200"
                >
                  {showAllExams ? `Focus: ${targetExam.name}` : "Show All Exams"}
                </button>
              )}
              <button
                onClick={() => onNavigate("exams")}
                className="flex items-center gap-1 text-xs font-bold text-indigo-600 hover:underline dark:text-indigo-400"
              >
                Browse All <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {displayTests.length === 0 ? (
            <div className="glass-card rounded-3xl p-8 text-center">
              <p className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                {targetExam && !showAllExams
                  ? `No mock tests uploaded under ${targetExam.name} yet.`
                  : "No mock tests published yet."}
              </p>
              {targetExam && !showAllExams && (
                <button
                  onClick={() => setShowAllExams(true)}
                  className="glass-pill mt-3 rounded-xl px-4 py-1.5 text-xs font-bold text-indigo-700 dark:text-indigo-300"
                >
                  Browse All Exams
                </button>
              )}
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {displayTests.map((t) => (
                <div key={t.id} className="glass-card glass-card-hover flex flex-col justify-between rounded-3xl p-5">
                  <div>
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <span
                        className="rounded-full px-2.5 py-0.5 text-[11px] font-bold text-white"
                        style={{ backgroundColor: `${t.exam_color || "#6366f1"}cc` }}
                      >
                        {t.exam_name}
                      </span>
                      {t.difficulty && (
                        <span className="glass-pill rounded-full px-2.5 py-0.5 text-[10px] font-bold text-cyan-700 dark:text-cyan-300">
                          {t.difficulty}
                        </span>
                      )}
                    </div>
                    <h4 className="line-clamp-2 text-base font-bold text-slate-900 dark:text-white">
                      {t.title}
                    </h4>
                    <div className="mt-2.5 flex flex-wrap items-center gap-3 text-xs text-slate-600 dark:text-slate-400">
                      <span className="flex items-center gap-1">
                        <Activity className="h-3.5 w-3.5" /> {t.question_count} Qs
                      </span>
                      <span className="flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5" /> {t.duration_minutes}m
                      </span>
                      <span>
                        +{t.positive_marks} / -{t.negative_marks}
                      </span>
                    </div>
                  </div>

                  <div className="mt-5 grid grid-cols-2 gap-2">
                    <button
                      onClick={() => onStartTest(t.id, "exam")}
                      className="glass-btn-primary flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-bold"
                    >
                      <Play className="h-3.5 w-3.5" /> Exam Mode
                    </button>
                    <button
                      onClick={() => onStartTest(t.id, "practice")}
                      className="glass-pill flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-bold hover:bg-indigo-500/10"
                    >
                      <Zap className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" /> Practice
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Recent Activity */}
        <section className="space-y-4">
          <div className="flex items-center justify-between px-1">
            <h3 className="text-base font-extrabold text-slate-900 dark:text-white">
              Your Recent Activity
            </h3>
            <button
              onClick={() => onNavigate("history")}
              className="text-xs font-bold text-indigo-600 hover:underline dark:text-indigo-400"
            >
              View All
            </button>
          </div>

          <div className="glass-panel rounded-3xl p-4">
            {recentAttempts.length === 0 ? (
              <div className="py-8 text-center">
                <p className="text-xs font-semibold text-slate-600 dark:text-slate-400">
                  Attempt any test to track your scores, accuracy, and solutions here across all devices.
                </p>
              </div>
            ) : (
              <div className="space-y-2.5">
                {recentAttempts.map((a) => (
                  <button
                    key={a.id}
                    onClick={() => onViewAttempt(a.id)}
                    className="glass-card glass-card-hover flex w-full items-center justify-between rounded-2xl p-3 text-left"
                  >
                    <div className="min-w-0 pr-2">
                      <p className="truncate text-xs font-bold text-slate-900 dark:text-white">
                        {a.test_title}
                      </p>
                      <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-600 dark:text-slate-400">
                        <span>
                          {a.exam_name} • {a.mode.toUpperCase()}
                        </span>
                        {(a.attempt_number ?? 1) > 1 && (
                          <span className="inline-flex items-center gap-0.5 rounded-full bg-indigo-500/15 px-1.5 py-0.5 text-[9px] font-bold text-indigo-700 dark:text-indigo-300">
                            <RotateCcw className="h-2.5 w-2.5" /> #{a.attempt_number}
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="shrink-0 text-right">
                      {a.status === "completed" ? (
                        <>
                          <p className="text-xs font-extrabold text-emerald-700 dark:text-emerald-400">
                            {a.score}/{a.max_score}
                          </p>
                          <p className="text-[10px] text-slate-600 dark:text-slate-400">{a.accuracy}% acc</p>
                        </>
                      ) : (
                        <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[10px] font-bold text-amber-800 dark:text-amber-300">
                          Resume
                        </span>
                      )}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
};
