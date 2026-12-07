import React, { useEffect, useState } from "react";
import {
  BellRing,
  BookMarked,
  Bot,
  Check,
  Edit3,
  FilePlus2,
  MessageSquare,
  Play,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api";
import type { AutoFetchConfig, ExamTopic, StudyMaterialItem, UpdateCategory, UpdateItem } from "../types";

interface AdminPortalManagerProps {
  exams: ExamTopic[];
  section: "posts" | "autofetch";
  onChangedGlobal: () => void;
}

const EMPTY_UPDATE_FORM = {
  id: "",
  title: "",
  category: "latest_job" as UpdateCategory,
  state_or_board: "Central / SSC",
  qualification: "Graduate",
  total_posts: "",
  short_info: "",
  apply_start: "",
  last_date: "",
  fee_last_date: "",
  exam_date: "",
  declared_date: "",
  general_obc: "₹100/-",
  sc_st_female: "₹0/-",
  age_limit: "",
  apply_online: "",
  notification_pdf: "",
  official_website: "",
  linked_quiz_category: "",
  syllabus_summary: "",
  is_featured_ticker: false,
  status: "published" as "published" | "draft",
};

export const AdminPortalManager: React.FC<AdminPortalManagerProps> = ({
  exams,
  section,
  onChangedGlobal,
}) => {
  const [updates, setUpdates] = useState<UpdateItem[]>([]);
  const [materials, setMaterials] = useState<StudyMaterialItem[]>([]);
  const [autoCfg, setAutoCfg] = useState<AutoFetchConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  // Post form state
  const [form, setForm] = useState(EMPTY_UPDATE_FORM);
  const [savingPost, setSavingPost] = useState(false);

  // Material form state
  const [matTitle, setMatTitle] = useState("");
  const [matType, setMatType] = useState<"PYQ" | "Notes" | "Current_Affairs">("PYQ");
  const [matCategory, setMatCategory] = useState("SSC CGL");
  const [matLanguage, setMatLanguage] = useState("Bilingual (Hindi + English)");
  const [matPdfUrl, setMatPdfUrl] = useState("");
  const [matDesc, setMatDesc] = useState("");
  const [savingMat, setSavingMat] = useState(false);

  // Auto-fetch form state
  const [afEnabled, setAfEnabled] = useState(false);
  const [afInterval, setAfInterval] = useState(60);
  const [afFeedsText, setAfFeedsText] = useState("");
  const [afGeminiKey, setAfGeminiKey] = useState("");
  const [afGeminiModel, setAfGeminiModel] = useState("gemini-2.5-flash");
  const [afWaProvider, setAfWaProvider] = useState<"none" | "callmebot" | "meta_cloud" | "webhook">("callmebot");
  const [afWaPhone, setAfWaPhone] = useState("");
  const [afCallMeBotKey, setAfCallMeBotKey] = useState("");
  const [afCloudToken, setAfCloudToken] = useState("");
  const [afPhoneId, setAfPhoneId] = useState("");
  const [afWebhookUrl, setAfWebhookUrl] = useState("");
  const [fetchingNow, setFetchingNow] = useState(false);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [updRes, matRes, cfgRes] = await Promise.all([
        api.listUpdates({ includeDrafts: true }),
        api.listStudyMaterials({}),
        api.getAutoFetchConfig(),
      ]);
      setUpdates(updRes.updates);
      setMaterials(matRes.materials);
      setAutoCfg(cfgRes.config);
      setAfEnabled(cfgRes.config.enabled);
      setAfInterval(cfgRes.config.interval_minutes);
      setAfFeedsText(cfgRes.config.feeds.join("\n"));
      setAfGeminiModel(cfgRes.config.gemini_model || "gemini-2.5-flash");
      setAfWaProvider(cfgRes.config.whatsapp_provider || "callmebot");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load portal admin data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const drafts = updates.filter((u) => u.status === "draft");
  const published = updates.filter((u) => u.status === "published");

  const startEditing = (u: UpdateItem) => {
    setForm({
      id: u.id,
      title: u.title,
      category: u.category,
      state_or_board: u.state_or_board,
      qualification: u.qualification.join(", "),
      total_posts: u.total_posts || "",
      short_info: u.short_info || "",
      apply_start: u.important_dates?.apply_start || "",
      last_date: u.important_dates?.last_date || "",
      fee_last_date: u.important_dates?.fee_last_date || "",
      exam_date: u.important_dates?.exam_date || "",
      declared_date: u.important_dates?.declared_date || "",
      general_obc: u.application_fee?.general_obc || "",
      sc_st_female: u.application_fee?.sc_st_female || "",
      age_limit: u.age_limit || "",
      apply_online: u.links?.apply_online || "",
      notification_pdf: u.links?.notification_pdf || "",
      official_website: u.links?.official_website || "",
      linked_quiz_category: u.linked_quiz_category || "",
      syllabus_summary: u.syllabus_summary || "",
      is_featured_ticker: Boolean(u.is_featured_ticker),
      status: u.status,
    });
    setMsg(`Loaded "${u.title}" into editor below.`);
    setErr("");
  };

  const handleSavePost = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingPost(true);
    setMsg("");
    setErr("");
    const payload: Partial<UpdateItem> = {
      title: form.title,
      category: form.category,
      state_or_board: form.state_or_board,
      qualification: form.qualification
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean),
      total_posts: form.total_posts,
      short_info: form.short_info,
      important_dates: {
        apply_start: form.apply_start,
        last_date: form.last_date,
        fee_last_date: form.fee_last_date,
        exam_date: form.exam_date,
        declared_date: form.declared_date,
      },
      application_fee: {
        general_obc: form.general_obc,
        sc_st_female: form.sc_st_female,
      },
      age_limit: form.age_limit,
      links: {
        apply_online: form.apply_online,
        notification_pdf: form.notification_pdf,
        official_website: form.official_website,
      },
      linked_quiz_category: form.linked_quiz_category,
      syllabus_summary: form.syllabus_summary,
      is_featured_ticker: form.is_featured_ticker,
      status: form.status,
    };

    try {
      if (form.id) {
        await api.patchUpdate(form.id, payload);
        setMsg(`Updated "${form.title}".`);
      } else {
        await api.createUpdate(payload);
        setMsg(`Published "${form.title}".`);
      }
      setForm(EMPTY_UPDATE_FORM);
      await loadAll();
      onChangedGlobal();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed saving post");
    } finally {
      setSavingPost(false);
    }
  };

  const handlePublishDraft = async (u: UpdateItem) => {
    setMsg("");
    setErr("");
    try {
      await api.publishUpdate(u.id);
      setMsg(`Approved & Published "${u.title}".`);
      await loadAll();
      onChangedGlobal();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Publish failed");
    }
  };

  const handleDeleteUpdate = async (u: UpdateItem) => {
    if (!confirm(`Delete "${u.title}"?`)) return;
    setMsg("");
    setErr("");
    try {
      await api.deleteUpdate(u.id);
      setMsg(`Deleted "${u.title}".`);
      await loadAll();
      onChangedGlobal();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Delete failed");
    }
  };

  const handleCreateMaterial = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingMat(true);
    setMsg("");
    setErr("");
    try {
      await api.createStudyMaterial({
        title: matTitle,
        type: matType,
        exam_category: matCategory,
        language: matLanguage,
        pdf_url: matPdfUrl,
        description: matDesc,
        status: "published",
      });
      setMatTitle("");
      setMatPdfUrl("");
      setMatDesc("");
      setMsg("Study Material / PYQ added successfully.");
      await loadAll();
      onChangedGlobal();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed creating study material");
    } finally {
      setSavingMat(false);
    }
  };

  const handleDeleteMaterial = async (m: StudyMaterialItem) => {
    if (!confirm(`Delete "${m.title}"?`)) return;
    await api.deleteStudyMaterial(m.id);
    await loadAll();
    onChangedGlobal();
  };

  const handleSaveAutoFetch = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    const feeds = afFeedsText
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
    const body: Record<string, unknown> = {
      enabled: afEnabled,
      interval_minutes: Number(afInterval) || 60,
      feeds,
      gemini_model: afGeminiModel,
      whatsapp_provider: afWaProvider,
    };
    if (afGeminiKey.trim()) body.gemini_api_key = afGeminiKey.trim();
    if (afWaPhone.trim()) body.whatsapp_phone = afWaPhone.trim();
    if (afCallMeBotKey.trim()) body.callmebot_apikey = afCallMeBotKey.trim();
    if (afCloudToken.trim()) body.whatsapp_cloud_token = afCloudToken.trim();
    if (afPhoneId.trim()) body.whatsapp_phone_number_id = afPhoneId.trim();
    if (afWebhookUrl.trim()) body.whatsapp_webhook_url = afWebhookUrl.trim();

    try {
      const res = await api.saveAutoFetchConfig(body);
      setAutoCfg(res.config);
      setAfGeminiKey("");
      setAfCallMeBotKey("");
      setAfCloudToken("");
      setMsg("Auto-Updater & WhatsApp settings saved.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed saving settings");
    }
  };

  const handleRunFetchNow = async () => {
    setFetchingNow(true);
    setMsg("");
    setErr("");
    try {
      const res = await api.runAutoFetchNow();
      setAutoCfg(res.config);
      setMsg(
        `Fetch done: ${res.result.created_drafts} new draft(s), ${res.result.skipped_duplicates} duplicate(s) skipped. ${res.result.whatsapp_status || ""}`
      );
      if (res.result.errors?.length) {
        setErr(res.result.errors.join(" | "));
      }
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Auto-fetch failed");
    } finally {
      setFetchingNow(false);
    }
  };

  const handleTestWhatsapp = async () => {
    setMsg("");
    setErr("");
    try {
      const res = await api.testWhatsappAlert();
      setMsg(res.detail);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "WhatsApp test failed");
    }
  };

  return (
    <div className="space-y-6">
      {msg && (
        <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/15 px-4 py-3 text-xs font-semibold text-emerald-800 dark:text-emerald-200">
          {msg}
        </div>
      )}
      {err && (
        <div className="rounded-2xl border border-rose-500/40 bg-rose-500/15 px-4 py-3 text-xs font-semibold text-rose-800 dark:text-rose-200">
          {err}
        </div>
      )}

      {section === "posts" ? (
        <>
          {/* Pending Auto-Fetched Drafts */}
          <section className="glass-panel rounded-3xl p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="flex items-center gap-2 text-base font-extrabold text-slate-900 dark:text-white">
                  <BellRing className="h-4 w-4 text-amber-500" />
                  Auto-Fetched Drafts Queue ({drafts.length})
                </h3>
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  Verify and publish AI-parsed drafts here before students see them live.
                </p>
              </div>
              <button
                onClick={loadAll}
                className="glass-pill flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-bold"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
                Refresh
              </button>
            </div>

            {drafts.length === 0 ? (
              <p className="mt-4 text-xs text-slate-600 dark:text-slate-400">
                No pending drafts right now. Configure feeds in Auto-Updater & WhatsApp or add posts manually below.
              </p>
            ) : (
              <div className="mt-4 space-y-2.5">
                {drafts.map((d) => (
                  <div
                    key={d.id}
                    className="glass-card flex flex-col justify-between gap-3 rounded-2xl p-4 sm:flex-row sm:items-center"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-slate-900 dark:text-white">{d.title}</p>
                      <p className="text-[11px] text-slate-600 dark:text-slate-400">
                        {d.category} • {d.state_or_board} • Last Date: {d.important_dates?.last_date || "-"}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        onClick={() => handlePublishDraft(d)}
                        className="glass-btn-primary flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-bold"
                      >
                        <Check className="h-3.5 w-3.5" /> Approve & Publish
                      </button>
                      <button
                        onClick={() => startEditing(d)}
                        className="glass-pill flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-bold"
                      >
                        <Edit3 className="h-3.5 w-3.5" /> Edit
                      </button>
                      <button
                        onClick={() => handleDeleteUpdate(d)}
                        className="rounded-xl bg-rose-500/15 p-2 text-rose-700 dark:text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Add / Edit Update Form */}
          <section className="glass-panel rounded-3xl p-6">
            <div className="flex items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-base font-extrabold text-slate-900 dark:text-white">
                <FilePlus2 className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                {form.id ? "Edit Job / Result Notification" : "Add Job / Admit Card / Result (/admin/add-post)"}
              </h3>
              {form.id && (
                <button
                  type="button"
                  onClick={() => setForm(EMPTY_UPDATE_FORM)}
                  className="glass-pill rounded-xl px-3 py-1 text-xs font-bold"
                >
                  Cancel Edit
                </button>
              )}
            </div>

            <form onSubmit={handleSavePost} className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <input
                required
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                placeholder="Post Title (e.g. SSC CGL 2026 Online Form)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs font-semibold sm:col-span-2"
              />
              <select
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value as UpdateCategory })}
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs font-semibold"
              >
                <option value="latest_job">Latest Job</option>
                <option value="admit_card">Admit Card</option>
                <option value="result">Result</option>
                <option value="answer_key">Answer Key</option>
              </select>

              <input
                value={form.state_or_board}
                onChange={(e) => setForm({ ...form, state_or_board: e.target.value })}
                placeholder="State / Board (e.g. Central / SSC)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={form.qualification}
                onChange={(e) => setForm({ ...form, qualification: e.target.value })}
                placeholder="Qualifications (e.g. 12th Pass, Graduate)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={form.total_posts}
                onChange={(e) => setForm({ ...form, total_posts: e.target.value })}
                placeholder="Total Posts (e.g. 14,500+)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />

              <input
                value={form.apply_start}
                onChange={(e) => setForm({ ...form, apply_start: e.target.value })}
                placeholder="Apply Start Date (e.g. 2026-12-01)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={form.last_date}
                onChange={(e) => setForm({ ...form, last_date: e.target.value })}
                placeholder="Last Date (e.g. 2026-12-30)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={form.exam_date}
                onChange={(e) => setForm({ ...form, exam_date: e.target.value })}
                placeholder="Exam / Declared Date (e.g. Feb 2027)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />

              <input
                value={form.general_obc}
                onChange={(e) => setForm({ ...form, general_obc: e.target.value })}
                placeholder="Fee General/OBC (e.g. ₹100/-)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={form.sc_st_female}
                onChange={(e) => setForm({ ...form, sc_st_female: e.target.value })}
                placeholder="Fee SC/ST/Female (e.g. ₹0/-)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={form.age_limit}
                onChange={(e) => setForm({ ...form, age_limit: e.target.value })}
                placeholder="Age Limit (e.g. 18-30 Years)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />

              <input
                value={form.apply_online}
                onChange={(e) => setForm({ ...form, apply_online: e.target.value })}
                placeholder="Apply / Download Link (https://...)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={form.notification_pdf}
                onChange={(e) => setForm({ ...form, notification_pdf: e.target.value })}
                placeholder="Notification PDF URL (https://...)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={form.official_website}
                onChange={(e) => setForm({ ...form, official_website: e.target.value })}
                placeholder="Official Website (https://...)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />

              <input
                list="exam-category-suggestions"
                value={form.linked_quiz_category}
                onChange={(e) => setForm({ ...form, linked_quiz_category: e.target.value })}
                placeholder="Linked Mock Test Category (e.g. SSC CGL)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <datalist id="exam-category-suggestions">
                {exams.map((ex) => (
                  <option key={ex.id} value={ex.name} />
                ))}
              </datalist>

              <select
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value as "published" | "draft" })}
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs font-semibold"
              >
                <option value="published">Published (Live)</option>
                <option value="draft">Save as Draft</option>
              </select>

              <label className="flex items-center gap-2 px-2 text-xs font-bold text-slate-700 dark:text-slate-200">
                <input
                  type="checkbox"
                  checked={form.is_featured_ticker}
                  onChange={(e) => setForm({ ...form, is_featured_ticker: e.target.checked })}
                  className="h-4 w-4 accent-indigo-500"
                />
                Show in Top Breaking Ticker
              </label>

              <textarea
                rows={2}
                value={form.short_info}
                onChange={(e) => setForm({ ...form, short_info: e.target.value })}
                placeholder="Short Summary / Overview for Detail Page..."
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs sm:col-span-2 lg:col-span-3"
              />
              <textarea
                rows={2}
                value={form.syllabus_summary}
                onChange={(e) => setForm({ ...form, syllabus_summary: e.target.value })}
                placeholder="Syllabus & Exam Pattern Summary (for View Syllabus button)..."
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs sm:col-span-2 lg:col-span-3"
              />

              <div className="sm:col-span-2 lg:col-span-3">
                <button
                  disabled={savingPost}
                  type="submit"
                  className="glass-btn-primary inline-flex items-center gap-2 rounded-2xl px-5 py-2.5 text-xs font-bold"
                >
                  <Plus className="h-4 w-4" />
                  {savingPost ? "Saving..." : form.id ? "Update Post" : "Publish Post"}
                </button>
              </div>
            </form>
          </section>

          {/* Existing Published Updates List */}
          <section className="glass-panel rounded-3xl p-6">
            <h3 className="text-sm font-extrabold text-slate-900 dark:text-white">
              Published Updates ({published.length})
            </h3>
            <div className="mt-3 max-h-72 space-y-2 overflow-y-auto pr-1">
              {published.map((u) => (
                <div
                  key={u.id}
                  className="glass-card flex items-center justify-between gap-3 rounded-2xl px-4 py-2.5 text-xs"
                >
                  <div className="min-w-0">
                    <p className="truncate font-bold text-slate-900 dark:text-white">{u.title}</p>
                    <p className="text-[11px] text-slate-600 dark:text-slate-400">
                      {u.category} • {u.state_or_board}
                      {u.is_featured_ticker ? " • LIVE TICKER" : ""}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <button
                      onClick={() => startEditing(u)}
                      className="glass-pill rounded-xl px-2.5 py-1 text-[11px] font-bold"
                    >
                      Edit
                    </button>
                    <button
                      onClick={() => handleDeleteUpdate(u)}
                      className="rounded-xl bg-rose-500/15 p-1.5 text-rose-700 dark:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* Study Material & PYQ Manager */}
          <section className="glass-panel rounded-3xl p-6">
            <h3 className="flex items-center gap-2 text-base font-extrabold text-slate-900 dark:text-white">
              <BookMarked className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              Add Study Material / PYQ PDF
            </h3>

            <form onSubmit={handleCreateMaterial} className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <input
                required
                value={matTitle}
                onChange={(e) => setMatTitle(e.target.value)}
                placeholder="Material Title (e.g. SSC CGL 2025 Tier-1 PYQ PDF)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs font-semibold sm:col-span-2"
              />
              <select
                value={matType}
                onChange={(e) => setMatType(e.target.value as "PYQ" | "Notes" | "Current_Affairs")}
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs font-semibold"
              >
                <option value="PYQ">PYQ</option>
                <option value="Notes">Notes</option>
                <option value="Current_Affairs">Current Affairs</option>
              </select>
              <input
                value={matCategory}
                onChange={(e) => setMatCategory(e.target.value)}
                placeholder="Exam Category (e.g. SSC CGL)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={matLanguage}
                onChange={(e) => setMatLanguage(e.target.value)}
                placeholder="Language (Bilingual / Hindi / English)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                required
                value={matPdfUrl}
                onChange={(e) => setMatPdfUrl(e.target.value)}
                placeholder="PDF Link (https://...)"
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
              />
              <input
                value={matDesc}
                onChange={(e) => setMatDesc(e.target.value)}
                placeholder="Short description..."
                className="glass-input rounded-2xl px-3.5 py-2.5 text-xs sm:col-span-2 lg:col-span-3"
              />
              <div>
                <button
                  disabled={savingMat}
                  type="submit"
                  className="glass-btn-primary rounded-2xl px-5 py-2.5 text-xs font-bold"
                >
                  {savingMat ? "Saving..." : "Add Study Material"}
                </button>
              </div>
            </form>

            <div className="mt-4 max-h-56 space-y-2 overflow-y-auto pr-1">
              {materials.map((m) => (
                <div
                  key={m.id}
                  className="glass-card flex items-center justify-between gap-3 rounded-2xl px-4 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="truncate font-bold text-slate-900 dark:text-white">{m.title}</p>
                    <p className="text-[11px] text-slate-600 dark:text-slate-400">
                      {m.type} • {m.exam_category} • {m.language}
                    </p>
                  </div>
                  <button
                    onClick={() => handleDeleteMaterial(m)}
                    className="rounded-xl bg-rose-500/15 p-1.5 text-rose-700 dark:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </section>
        </>
      ) : (
        /* Auto-Updater & WhatsApp Section */
        <section className="glass-panel rounded-3xl p-6">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
            <div>
              <h3 className="flex items-center gap-2 text-base font-extrabold text-slate-900 dark:text-white">
                <Bot className="h-5 w-5 text-cyan-600 dark:text-cyan-400" />
                Auto-Update Worker (RSS + Gemini AI + WhatsApp Alerts)
              </h3>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                Polls Google Alerts RSS & official commission notices, parses JSON via Gemini AI as{" "}
                <code>draft</code>, and pings your WhatsApp for 1-click verification.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleTestWhatsapp}
                className="glass-pill flex items-center gap-1.5 rounded-2xl px-4 py-2 text-xs font-bold"
              >
                <Send className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                Test WhatsApp
              </button>
              <button
                type="button"
                disabled={fetchingNow}
                onClick={handleRunFetchNow}
                className="glass-btn-primary flex items-center gap-1.5 rounded-2xl px-4 py-2 text-xs font-bold"
              >
                <Play className="h-3.5 w-3.5" />
                {fetchingNow ? "Fetching..." : "Fetch Updates Now"}
              </button>
            </div>
          </div>

          {autoCfg?.last_run_at && (
            <div className="glass-card mt-4 rounded-2xl px-4 py-2.5 text-xs text-slate-700 dark:text-slate-300">
              <strong>Last Run ({autoCfg.last_run_at}):</strong> {autoCfg.last_run_summary}
            </div>
          )}

          <form onSubmit={handleSaveAutoFetch} className="mt-5 space-y-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="glass-card flex items-center gap-2.5 rounded-2xl px-4 py-3 text-xs font-bold">
                <input
                  type="checkbox"
                  checked={afEnabled}
                  onChange={(e) => setAfEnabled(e.target.checked)}
                  className="h-4 w-4 accent-indigo-500"
                />
                Enable Hourly Background Auto-Fetcher
              </label>
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Interval (mins):
                </span>
                <input
                  type="number"
                  min={15}
                  max={1440}
                  value={afInterval}
                  onChange={(e) => setAfInterval(Number(e.target.value))}
                  className="glass-input w-28 rounded-2xl px-3 py-2 text-xs font-bold"
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-bold text-slate-800 dark:text-slate-200">
                Google Alerts RSS / Official Notice Feed URLs (One HTTPS URL per line)
              </label>
              <textarea
                rows={4}
                value={afFeedsText}
                onChange={(e) => setAfFeedsText(e.target.value)}
                placeholder={"https://www.google.com/alerts/feeds/...\nhttps://ssc.gov.in/..."}
                className="glass-input w-full rounded-2xl px-4 py-3 font-mono text-xs"
              />
            </div>

            <div className="glass-card space-y-3 rounded-2xl p-4">
              <h4 className="flex items-center gap-1.5 text-xs font-extrabold text-indigo-700 dark:text-indigo-300">
                <Sparkles className="h-3.5 w-3.5" /> Gemini AI Structured Parser{" "}
                {autoCfg?.gemini_configured ? "(Configured)" : "(Optional — Fallback active)"}
              </h4>
              <div className="grid gap-3 sm:grid-cols-2">
                <input
                  type="password"
                  value={afGeminiKey}
                  onChange={(e) => setAfGeminiKey(e.target.value)}
                  placeholder={
                    autoCfg?.gemini_configured
                      ? "Leave blank to keep existing Gemini API Key"
                      : "Enter Gemini API Key (optional)"
                  }
                  className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
                />
                <input
                  value={afGeminiModel}
                  onChange={(e) => setAfGeminiModel(e.target.value)}
                  placeholder="Gemini Model (gemini-2.5-flash)"
                  className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
                />
              </div>
            </div>

            <div className="glass-card space-y-3 rounded-2xl p-4">
              <h4 className="flex items-center gap-1.5 text-xs font-extrabold text-emerald-700 dark:text-emerald-300">
                <MessageSquare className="h-3.5 w-3.5" /> WhatsApp Draft Notification Setup{" "}
                {autoCfg?.whatsapp_configured
                  ? `(${autoCfg.whatsapp_provider} • ${autoCfg.whatsapp_phone_masked})`
                  : ""}
              </h4>

              <div className="grid gap-3 sm:grid-cols-2">
                <select
                  value={afWaProvider}
                  onChange={(e) =>
                    setAfWaProvider(
                      e.target.value as "none" | "callmebot" | "meta_cloud" | "webhook"
                    )
                  }
                  className="glass-input rounded-2xl px-3.5 py-2.5 text-xs font-semibold"
                >
                  <option value="callmebot">CallMeBot (100% Free Personal WhatsApp)</option>
                  <option value="meta_cloud">Meta WhatsApp Cloud API</option>
                  <option value="webhook">Custom Webhook URL</option>
                  <option value="none">Disabled</option>
                </select>
                <input
                  value={afWaPhone}
                  onChange={(e) => setAfWaPhone(e.target.value)}
                  placeholder="Your WhatsApp Number with code (e.g. +919876543210)"
                  className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
                />
              </div>

              {afWaProvider === "callmebot" && (
                <div className="space-y-2">
                  <input
                    type="password"
                    value={afCallMeBotKey}
                    onChange={(e) => setAfCallMeBotKey(e.target.value)}
                    placeholder="CallMeBot API Key (leave blank to keep existing)"
                    className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-xs"
                  />
                  <p className="text-[11px] text-slate-600 dark:text-slate-400">
                    Free Setup: Save <code>+34 644 51 95 23</code> on WhatsApp & send{" "}
                    <code>I allow callmebot to send me messages</code> to receive your free API key.
                  </p>
                </div>
              )}

              {afWaProvider === "meta_cloud" && (
                <div className="grid gap-3 sm:grid-cols-2">
                  <input
                    type="password"
                    value={afCloudToken}
                    onChange={(e) => setAfCloudToken(e.target.value)}
                    placeholder="Meta Permanent / System User Access Token"
                    className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
                  />
                  <input
                    value={afPhoneId}
                    onChange={(e) => setAfPhoneId(e.target.value)}
                    placeholder="WhatsApp Phone Number ID"
                    className="glass-input rounded-2xl px-3.5 py-2.5 text-xs"
                  />
                </div>
              )}

              {afWaProvider === "webhook" && (
                <input
                  value={afWebhookUrl}
                  onChange={(e) => setAfWebhookUrl(e.target.value)}
                  placeholder="https://your-whatsapp-gateway.example/send"
                  className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-xs"
                />
              )}
            </div>

            <button
              type="submit"
              className="glass-btn-primary rounded-2xl px-6 py-2.5 text-xs font-bold"
            >
              Save Auto-Updater Settings
            </button>
          </form>
        </section>
      )}
    </div>
  );
};
