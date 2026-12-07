import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Bookmark,
  CheckCircle2,
  Clock,
  Eraser,
  Flag,
  Grid,
  Languages,
  Send,
  X,
  XCircle,
} from "lucide-react";
import { api } from "../api";
import { MathText } from "../components/MathText";
import type { AttemptResult, QuestionItem, TestSummary } from "../types";

interface ExamPlayerProps {
  attemptId: string;
  mode: "exam" | "practice";
  test: TestSummary & { questions: QuestionItem[] };
  initialAnswers: Record<string, number>;
  initialMarked: string[];
  onSubmitted: (result: AttemptResult) => void;
  onExit: () => void;
}

type LangView = "en" | "hi" | "both";

function formatTimer(totalSec: number): string {
  const m = Math.floor(Math.max(0, totalSec) / 60);
  const s = Math.max(0, totalSec) % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export const ExamPlayer: React.FC<ExamPlayerProps> = ({
  attemptId,
  mode,
  test,
  initialAnswers,
  initialMarked,
  onSubmitted,
  onExit,
}) => {
  const questions = test.questions;
  const [currentIndex, setCurrentIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, number>>(initialAnswers || {});
  const [marked, setMarked] = useState<Set<string>>(() => new Set(initialMarked || []));
  const [visited, setVisited] = useState<Set<string>>(() => new Set(questions[0] ? [questions[0].id] : []));
  const [timings, setTimings] = useState<Record<string, number>>({});
  const [practiceFeedback, setPracticeFeedback] = useState<
    Record<string, { is_correct: boolean; correct_index: number; explanation: string; explanation_hi?: string }>
  >({});
  const [bookmarkedIds, setBookmarkedIds] = useState<Set<string>>(new Set());
  const [lang, setLang] = useState<LangView>("both");
  const [secondsLeft, setSecondsLeft] = useState(Math.max(60, test.duration_minutes * 60));
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const currentQ = questions[currentIndex];
  const sections = useMemo(() => {
    const names: string[] = [];
    for (const q of questions) {
      const s = q.section || "General";
      if (!names.includes(s)) names.push(s);
    }
    return names;
  }, [questions]);

  const hasBilingual = useMemo(
    () => questions.some((q) => Boolean(q.question_hi)),
    [questions]
  );

  // Tick timer + per-question timing
  useEffect(() => {
    const timer = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
      if (currentQ) {
        setTimings((prev) => ({
          ...prev,
          [currentQ.id]: (prev[currentQ.id] || 0) + 1,
        }));
      }
      if (mode === "exam") {
        setSecondsLeft((prev) => {
          if (prev <= 1) {
            window.clearInterval(timer);
            void handleSubmit(true);
            return 0;
          }
          return prev - 1;
        });
      }
    }, 1000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentQ?.id, mode]);

  const goToIndex = (idx: number) => {
    if (idx < 0 || idx >= questions.length) return;
    setCurrentIndex(idx);
    setVisited((prev) => new Set(prev).add(questions[idx].id));
    setPaletteOpen(false);
  };

  const handleSelectOption = async (optIndex: number) => {
    if (!currentQ) return;
    const qid = currentQ.id;
    setAnswers((prev) => ({ ...prev, [qid]: optIndex }));
    try {
      const res = await api.saveAnswer(attemptId, {
        question_id: qid,
        selected_index: optIndex,
        marked: marked.has(qid),
        time_spent_seconds: timings[qid] || 0,
      });
      if (res.feedback) {
        setPracticeFeedback((prev) => ({ ...prev, [qid]: res.feedback! }));
      }
    } catch {
      // keep local state even on transient glitch
    }
  };

  const handleClearResponse = async () => {
    if (!currentQ) return;
    const qid = currentQ.id;
    setAnswers((prev) => {
      const next = { ...prev };
      delete next[qid];
      return next;
    });
    setPracticeFeedback((prev) => {
      const next = { ...prev };
      delete next[qid];
      return next;
    });
    try {
      await api.saveAnswer(attemptId, {
        question_id: qid,
        selected_index: null,
        marked: marked.has(qid),
      });
    } catch {
      // ignore
    }
  };

  const handleToggleMark = async () => {
    if (!currentQ) return;
    const qid = currentQ.id;
    const nextMarked = new Set(marked);
    if (nextMarked.has(qid)) nextMarked.delete(qid);
    else nextMarked.add(qid);
    setMarked(nextMarked);
    try {
      await api.saveAnswer(attemptId, {
        question_id: qid,
        selected_index: answers[qid] ?? null,
        marked: nextMarked.has(qid),
      });
    } catch {
      // ignore
    }
  };

  const handleBookmark = async () => {
    if (!currentQ) return;
    try {
      const res = await api.toggleBookmark(test.id, currentQ.id);
      setBookmarkedIds((prev) => {
        const next = new Set(prev);
        if (res.bookmarked) next.add(currentQ.id);
        else next.delete(currentQ.id);
        return next;
      });
    } catch {
      // ignore
    }
  };

  const handleSubmit = async (auto = false) => {
    if (submitting) return;
    setSubmitting(true);
    try {
      const res = await api.submitAttempt(attemptId, {
        answers,
        marked: Array.from(marked),
        timings,
        time_taken_seconds: elapsedSeconds,
      });
      onSubmitted(res);
    } catch (err) {
      if (!auto) {
        alert(err instanceof Error ? err.message : "Failed to submit");
      }
      setSubmitting(false);
    }
  };

  if (!currentQ) return null;

  const selectedOpt = answers[currentQ.id];
  const fb = practiceFeedback[currentQ.id];
  const answeredCount = Object.keys(answers).length;

  return (
    <div className="min-h-screen bg-[#eef2ff] text-slate-900 dark:bg-[#060916] dark:text-slate-100">
      {/* Ambient background */}
      <div className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
        <div className="absolute -left-20 top-0 h-96 w-96 rounded-full bg-indigo-500/20 blur-[120px]" />
        <div className="absolute right-0 top-1/3 h-80 w-80 rounded-full bg-cyan-500/15 blur-[120px]" />
      </div>

      {/* Top Glass Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-300/60 bg-white/75 px-3 py-3 backdrop-blur-2xl dark:border-white/10 dark:bg-slate-950/60 sm:px-6">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3">
            <button
              onClick={() => {
                if (confirm("Leave this test? Your answers so far are saved.")) onExit();
              }}
              className="glass-pill rounded-xl p-2 text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
            >
              <ArrowLeft className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <p className="truncate text-sm font-extrabold text-slate-900 dark:text-white">
                {test.title}
              </p>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">
                {test.exam_name} • {mode === "exam" ? "CBT Exam Mode" : "Instant Practice Mode"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            {hasBilingual && (
              <button
                onClick={() =>
                  setLang((prev) => (prev === "both" ? "en" : prev === "en" ? "hi" : "both"))
                }
                className="glass-pill flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-bold text-cyan-700 dark:text-cyan-300"
                title="Switch Language Display"
              >
                <Languages className="h-3.5 w-3.5" />
                {lang.toUpperCase()}
              </button>
            )}

            <div
              className={`glass-pill flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-mono text-xs font-bold ${
                mode === "exam" && secondsLeft < 120
                  ? "border-rose-500/50 text-rose-700 dark:border-rose-400/50 dark:text-rose-300"
                  : "text-emerald-700 dark:text-emerald-300"
              }`}
            >
              <Clock className="h-3.5 w-3.5" />
              {mode === "exam" ? formatTimer(secondsLeft) : formatTimer(elapsedSeconds)}
            </div>

            <button
              onClick={() => setPaletteOpen(true)}
              className="glass-pill rounded-xl p-2 text-slate-700 dark:text-slate-200 lg:hidden"
              title="Question Palette"
            >
              <Grid className="h-4 w-4" />
            </button>

            <button
              onClick={() => setConfirmOpen(true)}
              className="glass-btn-primary flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-bold"
            >
              <Send className="h-3.5 w-3.5" />
              Submit
            </button>
          </div>
        </div>

        {/* Section Tabs */}
        {sections.length > 1 && (
          <div className="mx-auto mt-2.5 flex max-w-7xl gap-2 overflow-x-auto pb-1">
            {sections.map((sec) => {
              const firstIdx = questions.findIndex((q) => (q.section || "General") === sec);
              const isCurrent = (currentQ.section || "General") === sec;
              return (
                <button
                  key={sec}
                  onClick={() => goToIndex(firstIdx)}
                  className={`shrink-0 rounded-xl px-3 py-1 text-xs font-bold transition ${
                    isCurrent
                      ? "bg-indigo-500 text-white"
                      : "glass-pill text-slate-700 hover:bg-indigo-500/10 dark:text-slate-300 dark:hover:bg-white/10"
                  }`}
                >
                  {sec}
                </button>
              );
            })}
          </div>
        )}
      </header>

      {/* Main Content */}
      <div className="mx-auto grid max-w-7xl gap-6 px-3 py-6 sm:px-6 lg:grid-cols-12">
        {/* Question Card */}
        <div className="space-y-4 lg:col-span-8">
          <div className="glass-panel rounded-3xl p-5 sm:p-7">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-300/60 pb-3 dark:border-white/10">
              <div className="flex items-center gap-2">
                <span className="rounded-xl bg-indigo-500/20 px-3 py-1 text-xs font-extrabold text-indigo-700 dark:bg-indigo-500/25 dark:text-indigo-300">
                  Q {currentIndex + 1} / {questions.length}
                </span>
                <span className="glass-pill rounded-xl px-2.5 py-1 text-[11px] font-semibold text-slate-700 dark:text-slate-300">
                  {currentQ.section || "General"}
                </span>
                {currentQ.tag && (
                  <span className="glass-pill rounded-xl px-2.5 py-1 text-[11px] text-cyan-700 dark:text-cyan-300">
                    #{currentQ.tag}
                  </span>
                )}
              </div>

              <div className="flex items-center gap-2 text-xs">
                <span className="font-bold text-emerald-700 dark:text-emerald-400">+{currentQ.marks}</span>
                <span className="font-bold text-rose-700 dark:text-rose-400">-{currentQ.negative_marks}</span>
                <button
                  onClick={handleBookmark}
                  className={`glass-pill rounded-xl p-1.5 transition ${
                    bookmarkedIds.has(currentQ.id)
                      ? "text-amber-600 dark:text-amber-400"
                      : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                  }`}
                  title="Bookmark question"
                >
                  <Bookmark className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Question Stem */}
            <div className="space-y-3 text-base font-medium text-slate-900 dark:text-white">
              {(lang === "en" || lang === "both") && <MathText text={currentQ.question} />}
              {(lang === "hi" || lang === "both") && currentQ.question_hi && (
                <div className="rounded-2xl border border-slate-300/60 bg-white/60 px-4 py-3 text-[15px] text-indigo-900 dark:border-white/10 dark:bg-white/[0.03] dark:text-indigo-100">
                  <MathText text={currentQ.question_hi} />
                </div>
              )}
              {currentQ.image && (
                <img
                  src={currentQ.image}
                  alt="Question diagram"
                  className="max-h-72 rounded-2xl border border-slate-300/60 object-contain dark:border-white/15"
                />
              )}
            </div>

            {/* Options */}
            <div className="mt-6 space-y-3">
              {currentQ.options.map((opt, idx) => {
                const isSelected = selectedOpt === idx;
                const optHi = currentQ.options_hi?.[idx];
                const letter = String.fromCharCode(65 + idx);

                let stateStyles =
                  "border-slate-300/70 bg-white/70 text-slate-900 hover:border-indigo-500/60 hover:bg-white/95 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-100 dark:hover:border-indigo-400/50 dark:hover:bg-white/[0.08]";
                if (fb) {
                  if (idx === fb.correct_index) {
                    stateStyles =
                      "border-emerald-500/70 bg-emerald-500/15 text-emerald-950 dark:border-emerald-400/70 dark:bg-emerald-500/20 dark:text-emerald-100";
                  } else if (isSelected && !fb.is_correct) {
                    stateStyles =
                      "border-rose-500/70 bg-rose-500/15 text-rose-950 dark:border-rose-400/70 dark:bg-rose-500/20 dark:text-rose-100";
                  }
                } else if (isSelected) {
                  stateStyles =
                    "border-indigo-500 bg-indigo-500/20 text-slate-950 shadow-[0_0_24px_rgba(99,102,241,0.22)] dark:border-indigo-400 dark:bg-indigo-500/25 dark:text-white";
                }

                return (
                  <button
                    key={idx}
                    onClick={() => handleSelectOption(idx)}
                    className={`flex w-full items-start gap-3.5 rounded-2xl border p-4 text-left transition ${stateStyles}`}
                  >
                    <span
                      className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-xl text-xs font-extrabold ${
                        isSelected
                          ? "bg-indigo-500 text-white"
                          : "border border-slate-300/70 bg-slate-200/70 text-slate-700 dark:border-white/15 dark:bg-white/10 dark:text-slate-300"
                      }`}
                    >
                      {letter}
                    </span>
                    <div className="min-w-0 flex-1 text-sm">
                      {(lang === "en" || lang === "both") && <MathText text={opt} />}
                      {(lang === "hi" || lang === "both") && optHi && (
                        <div className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                          <MathText text={optHi} />
                        </div>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Instant Practice Feedback */}
            {fb && (
              <div
                className={`mt-5 rounded-2xl border p-4 ${
                  fb.is_correct
                    ? "border-emerald-500/40 bg-emerald-500/15"
                    : "border-rose-500/40 bg-rose-500/15"
                }`}
              >
                <div className="mb-1.5 flex items-center gap-2 text-xs font-extrabold">
                  {fb.is_correct ? (
                    <>
                      <CheckCircle2 className="h-4 w-4 text-emerald-700 dark:text-emerald-400" />
                      <span className="text-emerald-800 dark:text-emerald-300">Correct Answer!</span>
                    </>
                  ) : (
                    <>
                      <XCircle className="h-4 w-4 text-rose-700 dark:text-rose-400" />
                      <span className="text-rose-800 dark:text-rose-300">
                        Incorrect — Correct Option is {String.fromCharCode(65 + fb.correct_index)}
                      </span>
                    </>
                  )}
                </div>
                {fb.explanation && (
                  <div className="mt-2 text-xs text-slate-800 dark:text-slate-200">
                    <MathText text={fb.explanation} />
                  </div>
                )}
                {fb.explanation_hi && (
                  <div className="mt-2 text-xs text-indigo-800 dark:text-indigo-200">
                    <MathText text={fb.explanation_hi} />
                  </div>
                )}
              </div>
            )}

            {/* Action Controls */}
            <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-slate-300/60 pt-4 dark:border-white/10">
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={handleToggleMark}
                  className={`glass-pill flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-bold ${
                    marked.has(currentQ.id)
                      ? "border-violet-500/60 bg-violet-500/25 text-violet-900 dark:text-violet-200"
                      : ""
                  }`}
                >
                  <Flag className="h-3.5 w-3.5" />
                  {marked.has(currentQ.id) ? "Marked" : "Mark Review"}
                </button>
                <button
                  onClick={handleClearResponse}
                  disabled={selectedOpt === undefined}
                  className="glass-pill flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-bold disabled:opacity-40"
                >
                  <Eraser className="h-3.5 w-3.5" />
                  Clear
                </button>
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={() => goToIndex(currentIndex - 1)}
                  disabled={currentIndex === 0}
                  className="glass-pill flex items-center gap-1 rounded-xl px-4 py-2 text-xs font-bold disabled:opacity-40"
                >
                  <ArrowLeft className="h-3.5 w-3.5" /> Prev
                </button>
                {currentIndex < questions.length - 1 ? (
                  <button
                    onClick={() => goToIndex(currentIndex + 1)}
                    className="glass-btn-primary flex items-center gap-1 rounded-xl px-5 py-2 text-xs font-bold"
                  >
                    Next <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                ) : (
                  <button
                    onClick={() => setConfirmOpen(true)}
                    className="glass-btn-primary flex items-center gap-1 rounded-xl px-5 py-2 text-xs font-bold"
                  >
                    Finish Test
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Desktop Question Palette */}
        <aside className="hidden lg:col-span-4 lg:block">
          <div className="glass-panel sticky top-28 rounded-3xl p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-extrabold text-slate-900 dark:text-white">Question Palette</h3>
              <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">
                {answeredCount}/{questions.length} Answered
              </span>
            </div>

            <div className="grid grid-cols-5 gap-2">
              {questions.map((q, idx) => {
                const isAns = answers[q.id] !== undefined;
                const isMk = marked.has(q.id);
                const isVis = visited.has(q.id);
                let bg =
                  "bg-white/75 border-slate-300/70 text-slate-700 dark:bg-white/5 dark:border-white/10 dark:text-slate-400";
                if (isAns && isMk)
                  bg =
                    "bg-violet-500/30 border-violet-500 text-violet-950 dark:bg-violet-500/35 dark:border-violet-400 dark:text-white";
                else if (isAns)
                  bg =
                    "bg-emerald-500/25 border-emerald-500/70 text-emerald-950 dark:bg-emerald-500/30 dark:border-emerald-400/70 dark:text-emerald-100";
                else if (isMk)
                  bg =
                    "bg-fuchsia-500/25 border-fuchsia-500/60 text-fuchsia-950 dark:border-fuchsia-400/60 dark:text-fuchsia-100";
                else if (isVis)
                  bg =
                    "bg-rose-500/20 border-rose-500/50 text-rose-900 dark:border-rose-400/40 dark:text-rose-200";

                return (
                  <button
                    key={q.id}
                    onClick={() => goToIndex(idx)}
                    className={`relative flex h-10 items-center justify-center rounded-xl border text-xs font-bold transition ${bg} ${
                      idx === currentIndex ? "ring-2 ring-cyan-500" : ""
                    }`}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>

            <div className="mt-5 grid grid-cols-2 gap-2 border-t border-slate-300/60 pt-4 text-[11px] text-slate-700 dark:border-white/10 dark:text-slate-300">
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-emerald-500/50" /> Answered
              </span>
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-rose-500/40" /> Visited/Skipped
              </span>
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-violet-500/50" /> Marked
              </span>
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-slate-300 dark:bg-white/15" /> Not Visited
              </span>
            </div>
          </div>
        </aside>
      </div>

      {/* Mobile Palette Drawer */}
      {paletteOpen && (
        <div className="fixed inset-0 z-50 flex items-end bg-slate-950/70 backdrop-blur-sm lg:hidden">
          <div className="glass-panel w-full rounded-t-3xl p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-extrabold text-slate-900 dark:text-white">
                Questions ({answeredCount}/{questions.length})
              </h3>
              <button onClick={() => setPaletteOpen(false)} className="glass-pill rounded-xl p-2">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="grid max-h-64 grid-cols-6 gap-2 overflow-y-auto">
              {questions.map((q, idx) => {
                const isAns = answers[q.id] !== undefined;
                const isMk = marked.has(q.id);
                return (
                  <button
                    key={q.id}
                    onClick={() => goToIndex(idx)}
                    className={`h-10 rounded-xl border text-xs font-bold ${
                      isAns
                        ? "border-emerald-500/70 bg-emerald-500/25 text-emerald-950 dark:text-white"
                        : isMk
                          ? "border-violet-500/70 bg-violet-500/25 text-violet-950 dark:text-white"
                          : "border-slate-300/60 bg-white/70 text-slate-800 dark:border-white/10 dark:bg-white/5 dark:text-slate-200"
                    } ${idx === currentIndex ? "ring-2 ring-cyan-500" : ""}`}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Confirm Submit Modal */}
      {confirmOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-md">
          <div className="glass-panel w-full max-w-md rounded-3xl p-6">
            <h3 className="text-lg font-extrabold text-slate-900 dark:text-white">Submit Test?</h3>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
              Your score and rank will be calculated immediately and synced to the leaderboard.
            </p>
            <div className="my-5 grid grid-cols-3 gap-3 text-center">
              <div className="glass-card rounded-2xl p-3">
                <p className="text-lg font-extrabold text-emerald-700 dark:text-emerald-400">
                  {answeredCount}
                </p>
                <p className="text-[11px] text-slate-600 dark:text-slate-400">Answered</p>
              </div>
              <div className="glass-card rounded-2xl p-3">
                <p className="text-lg font-extrabold text-violet-700 dark:text-violet-400">
                  {marked.size}
                </p>
                <p className="text-[11px] text-slate-600 dark:text-slate-400">Marked</p>
              </div>
              <div className="glass-card rounded-2xl p-3">
                <p className="text-lg font-extrabold text-slate-800 dark:text-slate-300">
                  {questions.length - answeredCount}
                </p>
                <p className="text-[11px] text-slate-600 dark:text-slate-400">Unanswered</p>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setConfirmOpen(false)}
                className="glass-pill rounded-2xl px-4 py-2.5 text-xs font-bold"
              >
                Resume Test
              </button>
              <button
                onClick={() => handleSubmit(false)}
                disabled={submitting}
                className="glass-btn-primary rounded-2xl px-5 py-2.5 text-xs font-bold"
              >
                {submitting ? "Grading..." : "Confirm & Submit"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
