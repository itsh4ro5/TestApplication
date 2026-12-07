import React, { useEffect, useState } from "react";
import { Download, FileJson, FileText, UploadCloud, X } from "lucide-react";
import { api } from "../api";
import type { ExamTopic } from "../types";

interface UploadModalProps {
  open: boolean;
  exams: ExamTopic[];
  defaultExamId?: string;
  onClose: () => void;
  onUploaded: () => void;
}

const SAMPLE_JSON = {
  title: "Polity Quick Mock 01",
  duration_minutes: 10,
  positive_marks: 2,
  negative_marks: 0.5,
  questions: [
    {
      section: "Polity",
      question: "Who is the ex-officio Chairman of the **Rajya Sabha**?",
      question_hi: "**राज्यसभा** का पदेन सभापति कौन होता है?",
      options: ["President", "Vice President", "Prime Minister", "Speaker"],
      options_hi: ["राष्ट्रपति", "उपराष्ट्रपति", "प्रधानमंत्री", "लोकसभा अध्यक्ष"],
      correct_index: 1,
      explanation: "Under Article 64, the Vice President of India is the ex-officio Chairman of the Rajya Sabha.",
    },
  ],
};

const SAMPLE_BULK_TEXT = `Q1) What is the SI unit of electrical resistance?
HI) विद्युत प्रतिरोध का SI मात्रक क्या है?
A) Volt
B) Ampere
C) Ohm ✅
D) Watt
Sol: Resistance is measured in Ohms (Ω).
Tag: Physics
---
Q2) If $a + b = 10$ and $ab = 21$, find $a^2 + b^2$.
A) 58 ✅
B) 62
C) 79
D) 100
Sol: $(a+b)^2 - 2ab = 100 - 42 = 58$.`;

export const UploadModal: React.FC<UploadModalProps> = ({
  open,
  exams,
  defaultExamId,
  onClose,
  onUploaded,
}) => {
  const [inputMode, setInputMode] = useState<"file" | "paste">("file");
  const [examId, setExamId] = useState<string>(defaultExamId || exams[0]?.id || "__new__");
  const [parentFolderId, setParentFolderId] = useState<string>(defaultExamId || "");
  const [newExamName, setNewExamName] = useState("");
  const [title, setTitle] = useState("");
  const [difficulty, setDifficulty] = useState("Standard");
  const [file, setFile] = useState<File | null>(null);
  const [rawContent, setRawContent] = useState("");
  const [duration, setDuration] = useState("");
  const [posMarks, setPosMarks] = useState("2");
  const [negMarks, setNegMarks] = useState("0.5");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setExamId(defaultExamId || exams[0]?.id || "__new__");
    setParentFolderId(defaultExamId || "");
    setError("");
  }, [open, defaultExamId, exams]);

  if (!open) return null;

  const downloadSampleJson = () => {
    const blob = new Blob([JSON.stringify(SAMPLE_JSON, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "sample_exam_test.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);

    try {
      const fd = new FormData();
      if (examId && examId !== "__new__") {
        fd.append("exam_id", examId);
      } else {
        if (!newExamName.trim()) {
          throw new Error("Please enter a new Folder / Exam Category name.");
        }
        fd.append("exam_name", newExamName.trim());
        if (parentFolderId) {
          fd.append("parent_exam_id", parentFolderId);
        }
      }
      if (title.trim()) fd.append("title", title.trim());
      fd.append("difficulty", difficulty);
      if (duration.trim()) fd.append("duration_minutes", duration.trim());
      if (posMarks.trim()) fd.append("positive_marks", posMarks.trim());
      if (negMarks.trim()) fd.append("negative_marks", negMarks.trim());

      if (inputMode === "file") {
        if (!file) throw new Error("Please choose a .json or .txt file.");
        fd.append("file", file);
      } else {
        if (!rawContent.trim()) throw new Error("Please paste JSON or bulk question text.");
        fd.append("raw_content", rawContent);
      }

      await api.uploadTest(fd);
      onUploaded();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/65 p-4 backdrop-blur-md">
      <div className="glass-panel relative my-8 w-full max-w-2xl rounded-3xl p-6 sm:p-7">
        <button
          onClick={onClose}
          className="glass-pill absolute right-4 top-4 rounded-xl p-2 text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 pr-10">
          <div>
            <h2 className="text-xl font-extrabold text-slate-900 dark:text-white">
              Publish Mock Test to Database
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Supports JSON files, Quizbot JSON, or Bulk Plain-Text (Q1 / A-D / Ans).
            </p>
          </div>
          <button
            type="button"
            onClick={downloadSampleJson}
            className="glass-pill flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-500/15 dark:text-indigo-400"
          >
            <Download className="h-3.5 w-3.5" />
            Sample JSON
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-500 dark:text-slate-300">
                Exam Category
              </label>
              <select
                value={examId}
                onChange={(e) => setExamId(e.target.value)}
                className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-sm"
              >
                {exams.map((ex) => (
                  <option
                    key={ex.id}
                    value={ex.id}
                    className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white"
                  >
                    {ex.full_path || ex.name}
                  </option>
                ))}
                <option
                  value="__new__"
                  className="bg-white font-semibold text-indigo-700 dark:bg-slate-900 dark:text-indigo-300"
                >
                  + Create New Folder / Subfolder...
                </option>
              </select>
            </div>

            {examId === "__new__" ? (
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-600 dark:text-slate-300">
                  New Folder / Subfolder Name
                </label>
                <input
                  type="text"
                  value={newExamName}
                  onChange={(e) => setNewExamName(e.target.value)}
                  placeholder="e.g. Civil Engineering or Tier-1 Mocks"
                  className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-sm"
                />
              </div>
            ) : (
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-600 dark:text-slate-300">
                  Test Title (Optional Override)
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Auto-detected from file if blank"
                  className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-sm"
                />
              </div>
            )}
          </div>

          {examId === "__new__" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-600 dark:text-slate-300">
                  Inside Parent Folder
                </label>
                <select
                  value={parentFolderId}
                  onChange={(e) => setParentFolderId(e.target.value)}
                  className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-sm"
                >
                  <option value="" className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
                    Top Level (Root Folder)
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
                <label className="mb-1.5 block text-xs font-semibold text-slate-600 dark:text-slate-300">
                  Test Title (Optional)
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Full Mock Test 01"
                  className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>
          )}

          {/* Mode Tabs */}
          <div className="glass-pill grid grid-cols-2 rounded-2xl p-1">
            <button
              type="button"
              onClick={() => setInputMode("file")}
              className={`flex items-center justify-center gap-2 rounded-xl py-2 text-xs font-bold transition ${
                inputMode === "file"
                  ? "bg-indigo-500 text-white shadow"
                  : "text-slate-500 dark:text-slate-300"
              }`}
            >
              <FileJson className="h-3.5 w-3.5" />
              Upload .JSON / .TXT
            </button>
            <button
              type="button"
              onClick={() => setInputMode("paste")}
              className={`flex items-center justify-center gap-2 rounded-xl py-2 text-xs font-bold transition ${
                inputMode === "paste"
                  ? "bg-indigo-500 text-white shadow"
                  : "text-slate-500 dark:text-slate-300"
              }`}
            >
              <FileText className="h-3.5 w-3.5" />
              Paste JSON / Bulk Text
            </button>
          </div>

          {inputMode === "file" ? (
            <label className="glass-card flex cursor-pointer flex-col items-center justify-center rounded-2xl border-dashed border-indigo-400/40 px-4 py-8 text-center transition hover:border-indigo-400">
              <UploadCloud className="mb-2 h-8 w-8 text-indigo-400" />
              <p className="text-sm font-bold">
                {file ? file.name : "Drop or click to choose a .json / .txt / .md test file"}
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Published instantly for all aspirants in the library
              </p>
              <input
                type="file"
                accept=".json,.txt,.md,application/json,text/plain"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </label>
          ) : (
            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500 dark:text-slate-300">
                  Paste JSON or Plain Questions
                </span>
                <button
                  type="button"
                  onClick={() => setRawContent(SAMPLE_BULK_TEXT)}
                  className="text-xs font-semibold text-indigo-400 hover:underline"
                >
                  Insert Bulk Text Example
                </button>
              </div>
              <textarea
                rows={7}
                value={rawContent}
                onChange={(e) => setRawContent(e.target.value)}
                placeholder={SAMPLE_BULK_TEXT}
                className="glass-input w-full rounded-2xl p-3.5 font-mono text-xs"
              />
            </div>
          )}

          {/* Marking Scheme & Difficulty */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                Difficulty
              </label>
              <select
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value)}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              >
                {["Easy", "Standard", "Hard", "PYQ"].map((d) => (
                  <option key={d} value={d} className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
                    {d}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                Duration (min)
              </label>
              <input
                type="number"
                min={1}
                value={duration}
                onChange={(e) => setDuration(e.target.value)}
                placeholder="Auto"
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                + Marks
              </label>
              <input
                type="number"
                step="0.25"
                value={posMarks}
                onChange={(e) => setPosMarks(e.target.value)}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                - Negative
              </label>
              <input
                type="number"
                step="0.25"
                min={0}
                value={negMarks}
                onChange={(e) => setNegMarks(e.target.value)}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
          </div>

          {error && (
            <div className="rounded-2xl border border-rose-500/40 bg-rose-500/15 px-3.5 py-2.5 text-xs font-medium text-rose-800 dark:text-rose-300">
              {error}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="glass-pill rounded-2xl px-5 py-2.5 text-xs font-bold"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="glass-btn-primary rounded-2xl px-6 py-2.5 text-xs font-bold disabled:opacity-60"
            >
              {submitting ? "Publishing..." : "Publish Test"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
