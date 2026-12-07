import React, { useEffect, useState } from "react";
import {
  ArrowLeft,
  BookOpen,
  Calendar,
  ExternalLink,
  FileDown,
  Flame,
  IndianRupee,
  Play,
  Sparkles,
  Users,
} from "lucide-react";
import { api } from "../api";
import type { ExamTopic, TestSummary, UpdateItem } from "../types";
import { categoryLabel, safeExternalUrl } from "../utils/safeUrl";

interface JobDetailPageProps {
  idOrSlug: string;
  exams: ExamTopic[];
  tests: TestSummary[];
  onBack: () => void;
  onStartQuizForExam: (examId?: string, matchedTestId?: string) => void;
  onOpenPyqMaterials: (examCategory?: string) => void;
}

export const JobDetailPage: React.FC<JobDetailPageProps> = ({
  idOrSlug,
  exams,
  tests,
  onBack,
  onStartQuizForExam,
  onOpenPyqMaterials,
}) => {
  const [item, setItem] = useState<UpdateItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showSyllabus, setShowSyllabus] = useState(false);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setError("");
      try {
        const res = await api.getUpdate(idOrSlug);
        if (active) setItem(res.update);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Could not load update details");
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [idOrSlug]);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="glass-card h-36 animate-pulse rounded-3xl p-6" />
        <div className="glass-card h-56 animate-pulse rounded-3xl p-6" />
      </div>
    );
  }

  if (error || !item) {
    return (
      <div className="glass-panel rounded-3xl p-8 text-center">
        <p className="text-sm font-bold text-rose-700 dark:text-rose-300">
          {error || "Notification not found."}
        </p>
        <button
          onClick={onBack}
          className="glass-btn-primary mt-4 inline-flex items-center gap-2 rounded-2xl px-4 py-2 text-xs font-bold"
        >
          <ArrowLeft className="h-4 w-4" />
          Go Back
        </button>
      </div>
    );
  }

  const matchedExam = item.linked_quiz_category
    ? exams.find(
        (e) =>
          e.name.toLowerCase().includes(item.linked_quiz_category.toLowerCase()) ||
          item.linked_quiz_category.toLowerCase().includes(e.name.toLowerCase())
      )
    : undefined;
  const matchedTest = matchedExam
    ? tests.find((t) => t.exam_id === matchedExam.id)
    : tests.find((t) =>
        item.linked_quiz_category
          ? t.title.toLowerCase().includes(item.linked_quiz_category.toLowerCase())
          : false
      );

  const applyUrl = safeExternalUrl(item.links?.apply_online);
  const pdfUrl = safeExternalUrl(item.links?.notification_pdf);
  const webUrl = safeExternalUrl(item.links?.official_website);

  const datesRows = [
    { label: "Application Begin", value: item.important_dates?.apply_start || "Notified Soon" },
    { label: "Last Date for Apply Online", value: item.important_dates?.last_date || "Check Notification", highlight: true },
    { label: "Fee Payment Last Date", value: item.important_dates?.fee_last_date || item.important_dates?.last_date || "-" },
    { label: "Exam Date", value: item.important_dates?.exam_date || "As per Schedule" },
    ...(item.important_dates?.declared_date
      ? [{ label: "Result / Key Declared Date", value: item.important_dates.declared_date, highlight: true }]
      : []),
  ];

  const vacancyRows =
    item.vacancies && item.vacancies.length > 0
      ? item.vacancies
      : [
          {
            post_name: item.title,
            total_posts: item.total_posts || "Various Posts",
            qualification: item.qualification.join(", ") || "See Official PDF",
          },
        ];

  return (
    <div className="space-y-6">
      <button
        onClick={onBack}
        className="glass-pill inline-flex items-center gap-1.5 rounded-2xl px-4 py-2 text-xs font-bold text-slate-800 dark:text-slate-100"
      >
        <ArrowLeft className="h-4 w-4" />
        Back
      </button>

      {/* Header */}
      <section className="glass-panel rounded-3xl p-6 sm:p-7">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-indigo-500/20 px-3 py-1 text-xs font-extrabold text-indigo-700 dark:text-indigo-300">
            {categoryLabel(item.category)}
          </span>
          <span className="glass-pill rounded-full px-3 py-1 text-xs font-bold">
            {item.state_or_board}
          </span>
          {item.total_posts && (
            <span className="rounded-full bg-emerald-500/20 px-3 py-1 text-xs font-bold text-emerald-800 dark:text-emerald-300">
              Vacancies: {item.total_posts}
            </span>
          )}
        </div>

        <h1 className="mt-3 text-2xl font-extrabold tracking-tight text-slate-900 dark:text-white sm:text-3xl">
          {item.title}
        </h1>
        {item.short_info && (
          <p className="mt-2.5 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
            {item.short_info}
          </p>
        )}
      </section>

      {/* 2-Column Info Box: Important Dates | Application Fee & Age Limit */}
      <div className="grid gap-5 md:grid-cols-2">
        <section className="glass-card rounded-3xl p-5 sm:p-6">
          <h2 className="flex items-center gap-2 border-b border-slate-300/60 pb-3 text-base font-extrabold text-slate-900 dark:border-white/10 dark:text-white">
            <Calendar className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
            Important Dates
          </h2>
          <dl className="mt-3.5 space-y-2.5 text-xs">
            {datesRows.map((row) => (
              <div key={row.label} className="flex items-center justify-between gap-3">
                <dt className="font-medium text-slate-600 dark:text-slate-400">{row.label}</dt>
                <dd
                  className={`font-bold ${
                    row.highlight ? "text-rose-700 dark:text-rose-300" : "text-slate-900 dark:text-white"
                  }`}
                >
                  {row.value}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="glass-card rounded-3xl p-5 sm:p-6">
          <h2 className="flex items-center gap-2 border-b border-slate-300/60 pb-3 text-base font-extrabold text-slate-900 dark:border-white/10 dark:text-white">
            <IndianRupee className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            Application Fee & Age Limit
          </h2>
          <dl className="mt-3.5 space-y-2.5 text-xs">
            <div className="flex items-center justify-between gap-3">
              <dt className="font-medium text-slate-600 dark:text-slate-400">General / OBC / EWS</dt>
              <dd className="font-bold text-slate-900 dark:text-white">
                {item.application_fee?.general_obc || "Refer Official Notice"}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="font-medium text-slate-600 dark:text-slate-400">SC / ST / Female / PH</dt>
              <dd className="font-bold text-slate-900 dark:text-white">
                {item.application_fee?.sc_st_female || "Refer Official Notice"}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3 border-t border-slate-300/60 pt-2.5 dark:border-white/10">
              <dt className="font-medium text-slate-600 dark:text-slate-400">Age Limit</dt>
              <dd className="font-bold text-indigo-700 dark:text-indigo-300">
                {item.age_limit || "As per Official Rules"}
              </dd>
            </div>
            {item.application_fee?.note && (
              <p className="pt-1 text-[11px] text-slate-600 dark:text-slate-400">
                {item.application_fee.note}
              </p>
            )}
          </dl>
        </section>
      </div>

      {/* Vacancy & Eligibility Table */}
      <section className="glass-panel overflow-hidden rounded-3xl">
        <div className="border-b border-slate-300/60 px-6 py-4 dark:border-white/10">
          <h2 className="flex items-center gap-2 text-base font-extrabold text-slate-900 dark:text-white">
            <Users className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            Vacancy & Eligibility Details
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-300/60 text-[11px] uppercase tracking-wider text-slate-600 dark:border-white/10 dark:text-slate-400">
              <tr>
                <th className="px-6 py-3">Post Name</th>
                <th className="px-4 py-3">Total Posts</th>
                <th className="px-6 py-3">Eligibility / Qualification</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200/70 dark:divide-white/5">
              {vacancyRows.map((v, idx) => (
                <tr key={`${v.post_name}-${idx}`}>
                  <td className="px-6 py-3.5 font-bold text-slate-900 dark:text-white">{v.post_name}</td>
                  <td className="px-4 py-3.5 font-extrabold text-emerald-700 dark:text-emerald-300">
                    {v.total_posts || "-"}
                  </td>
                  <td className="px-6 py-3.5 text-slate-700 dark:text-slate-300">{v.qualification}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Important Links Table */}
      <section className="glass-panel overflow-hidden rounded-3xl">
        <div className="border-b border-slate-300/60 px-6 py-4 dark:border-white/10">
          <h2 className="text-base font-extrabold text-slate-900 dark:text-white">Some Useful Important Links</h2>
        </div>
        <div className="divide-y divide-slate-200/70 text-xs dark:divide-white/5">
          <div className="flex items-center justify-between px-6 py-3.5">
            <span className="font-bold text-slate-800 dark:text-slate-200">
              {item.category === "admit_card"
                ? "Download Admit Card"
                : item.category === "result"
                  ? "Download Result / Scorecard"
                  : item.category === "answer_key"
                    ? "Download Answer Key"
                    : "Apply Online / Candidate Portal"}
            </span>
            {applyUrl ? (
              <a
                href={applyUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="glass-btn-primary inline-flex items-center gap-1.5 rounded-xl px-4 py-1.5 font-bold"
              >
                Click Here <ExternalLink className="h-3.5 w-3.5" />
              </a>
            ) : (
              <span className="text-slate-500 dark:text-slate-400">Link Soon</span>
            )}
          </div>

          <div className="flex items-center justify-between px-6 py-3.5">
            <span className="font-bold text-slate-800 dark:text-slate-200">
              Download Official Notification PDF
            </span>
            {pdfUrl ? (
              <a
                href={pdfUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="glass-pill inline-flex items-center gap-1.5 rounded-xl px-4 py-1.5 font-bold text-cyan-800 dark:text-cyan-300"
              >
                Open PDF <ExternalLink className="h-3.5 w-3.5" />
              </a>
            ) : (
              <span className="text-slate-500 dark:text-slate-400">Unavailable</span>
            )}
          </div>

          <div className="flex items-center justify-between px-6 py-3.5">
            <span className="font-bold text-slate-800 dark:text-slate-200">Official Board Website</span>
            {webUrl ? (
              <a
                href={webUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="glass-pill inline-flex items-center gap-1.5 rounded-xl px-4 py-1.5 font-bold text-indigo-700 dark:text-indigo-300"
              >
                Visit Site <ExternalLink className="h-3.5 w-3.5" />
              </a>
            ) : (
              <span className="text-slate-500 dark:text-slate-400">Unavailable</span>
            )}
          </div>
        </div>
      </section>

      {/* 🔥 Cross-Integration USP Box */}
      <section className="glass-panel relative overflow-hidden rounded-3xl border-amber-500/40 bg-gradient-to-br from-indigo-500/15 via-violet-500/10 to-cyan-500/15 p-6">
        <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/20 px-3 py-1 text-[11px] font-extrabold text-amber-800 dark:text-amber-300">
              <Flame className="h-3.5 w-3.5" />
              TESTAPP PREPARATION HUB
            </div>
            <h2 className="text-xl font-extrabold text-slate-900 dark:text-white">
              Is Exam ki Taiyari Karein!
            </h2>
            <p className="text-xs text-slate-700 dark:text-slate-300">
              {item.linked_quiz_category
                ? `Practice ${item.linked_quiz_category} CBT Mock Tests, download Bilingual PYQs, and track your All-India rank right here.`
                : "Jump straight into our CBT Exam Simulator, Previous Year Question PDFs, and Exam Syllabus."}
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <button
              onClick={() => onStartQuizForExam(matchedExam?.id, matchedTest?.id)}
              className="glass-btn-primary flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-bold"
            >
              <Play className="h-4 w-4" />
              Start Free Mock Test
            </button>
            <button
              onClick={() => onOpenPyqMaterials(item.linked_quiz_category || matchedExam?.name || "all")}
              className="glass-card glass-card-hover flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-bold"
            >
              <FileDown className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              Download Previous Year Paper
            </button>
            <button
              onClick={() => setShowSyllabus((s) => !s)}
              className="glass-card glass-card-hover flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-bold"
            >
              <BookOpen className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
              {showSyllabus ? "Hide Syllabus" : "View Syllabus"}
            </button>
          </div>
        </div>

        {showSyllabus && (
          <div className="mt-4 rounded-2xl border border-slate-300/60 bg-white/50 p-4 text-xs leading-relaxed text-slate-800 dark:border-white/10 dark:bg-slate-900/50 dark:text-slate-200">
            <p className="mb-1 flex items-center gap-1.5 font-extrabold text-indigo-700 dark:text-indigo-300">
              <Sparkles className="h-3.5 w-3.5" /> Exam Pattern & Syllabus Overview
            </p>
            <p>
              {item.syllabus_summary ||
                (matchedTest
                  ? `Linked Test "${matchedTest.title}" covers: ${matchedTest.sections.map((s) => s.name).join(", ") || "Full Syllabus"} (${matchedTest.question_count} Questions, ${matchedTest.duration_minutes} Minutes).`
                  : "Detailed syllabus follows the official commission notification PDF above.")}
            </p>
          </div>
        )}
      </section>
    </div>
  );
};
