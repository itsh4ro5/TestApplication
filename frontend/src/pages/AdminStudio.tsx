import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Database,
  Download,
  Eye,
  FileJson,
  GraduationCap,
  RefreshCw,
  Shield,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
  UserCheck,
  Users,
  X,
} from "lucide-react";
import { api } from "../api";
import { AdminPortalManager } from "../components/AdminPortalManager";
import type { AdminDbStatus, AdminUserDetail, AdminUserItem, ExamTopic, User } from "../types";

interface AdminStudioProps {
  currentUser: User | null;
  exams: ExamTopic[];
  initialSection?: "overview" | "posts" | "autofetch";
  onRefreshGlobal: () => void;
  onOpenUpload: () => void;
}

export const AdminStudio: React.FC<AdminStudioProps> = ({
  currentUser,
  exams,
  initialSection = "overview",
  onRefreshGlobal,
  onOpenUpload,
}) => {
  const [adminSubTab, setAdminSubTab] = useState<"overview" | "posts" | "autofetch">(initialSection);
  const [dbStatus, setDbStatus] = useState<AdminDbStatus | null>(null);
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const [selectedDetail, setSelectedDetail] = useState<AdminUserDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [moderationPrompt, setModerationPrompt] = useState<{
    user: AdminUserItem;
    action: "warn" | "ban";
  } | null>(null);
  const [reasonText, setReasonText] = useState("");
  const [actionBusy, setActionBusy] = useState(false);

  const loadAdminData = async () => {
    setLoading(true);
    setError("");
    try {
      const [statusRes, usersRes] = await Promise.all([api.adminStatus(), api.adminUsers()]);
      setDbStatus(statusRes);
      setUsers(usersRes.users);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed loading admin info");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setAdminSubTab(initialSection);
  }, [initialSection]);

  useEffect(() => {
    void loadAdminData();
  }, []);

  const openUserDetail = async (userId: string) => {
    setDetailLoading(true);
    setError("");
    try {
      const detail = await api.adminUserDetail(userId);
      setSelectedDetail(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed loading user profile");
    } finally {
      setDetailLoading(false);
    }
  };

  const syncUpdatedUser = (updated: AdminUserItem) => {
    setUsers((prev) =>
      prev.map((x) =>
        x.id === updated.id
          ? {
              ...x,
              ...updated,
            }
          : x
      )
    );
    setSelectedDetail((prev) =>
      prev && prev.user.id === updated.id ? { ...prev, user: { ...prev.user, ...updated } } : prev
    );
  };

  const handleToggleRole = async (u: AdminUserItem) => {
    const nextRole = u.role === "admin" ? "member" : "admin";
    setMessage("");
    setError("");
    try {
      await api.updateUserRole(u.id, nextRole);
      syncUpdatedUser({ ...u, role: nextRole });
      setMessage(`Updated @${u.username} role to ${nextRole}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Role update failed");
    }
  };

  const handleUnban = async (u: AdminUserItem) => {
    setMessage("");
    setError("");
    try {
      const res = await api.banUser(u.id, false, "");
      syncUpdatedUser(res.user);
      setMessage(`Unbanned @${u.username}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unban failed");
    }
  };

  const submitModeration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!moderationPrompt) return;
    const reason = reasonText.trim();
    if (!reason) return;
    setActionBusy(true);
    setMessage("");
    setError("");
    try {
      if (moderationPrompt.action === "warn") {
        const res = await api.warnUser(moderationPrompt.user.id, reason);
        syncUpdatedUser(res.user);
        setMessage(`Warning sent to @${moderationPrompt.user.username}.`);
      } else {
        const res = await api.banUser(moderationPrompt.user.id, true, reason);
        syncUpdatedUser(res.user);
        setMessage(`Banned @${moderationPrompt.user.username}.`);
      }
      setModerationPrompt(null);
      setReasonText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setActionBusy(false);
    }
  };

  const handleCleanupMistakes = async () => {
    setMessage("");
    setError("");
    try {
      const res = await api.cleanupMistakes();
      setMessage(`Auto-clean finished: removed ${res.removed} expired (>7d) mistake record(s).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cleanup failed");
    }
  };

  const handleRestore = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setMessage("");
    setError("");
    try {
      const res = await api.restoreBackup(f);
      setMessage(
        `Restored ${res.restored_exams} exam(s), ${res.restored_tests} test(s), and ${res.restored_attempts} attempt(s)!`
      );
      await loadAdminData();
      onRefreshGlobal();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Restore failed");
    }
  };

  const testDb = dbStatus?.test_db;
  const userDb = dbStatus?.user_db;
  const firebaseInfo = dbStatus?.firebase;

  return (
    <div className="space-y-6">
      {/* Admin Sub-Navigation */}
      <div className="glass-panel flex flex-wrap gap-2 rounded-3xl p-3">
        {[
          { id: "overview" as const, label: "Students & Multi-DB Control" },
          { id: "posts" as const, label: "Jobs, Drafts & Study PDFs (/admin/add-post)" },
          { id: "autofetch" as const, label: "Auto-Updater & WhatsApp" },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setAdminSubTab(tab.id)}
            className={`rounded-2xl px-4 py-2 text-xs font-extrabold transition ${
              adminSubTab === tab.id
                ? "glass-btn-primary"
                : "glass-pill text-slate-700 hover:bg-white/60 dark:text-slate-200"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {adminSubTab !== "overview" ? (
        <AdminPortalManager exams={exams} section={adminSubTab} onChangedGlobal={onRefreshGlobal} />
      ) : (
        <>
          {/* Admin Header & Multi-DB Status */}
      <div className="glass-panel rounded-3xl p-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <h2 className="flex items-center gap-2 text-xl font-extrabold text-slate-900 dark:text-white">
              <Shield className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              Admin Studio — Multi-Database Control
            </h2>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              Turso stores Exam Categories & Test JSONs (5 GB) • MongoDB stores Users, Attempts & Leaderboards.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              onClick={loadAdminData}
              className="glass-card glass-card-hover flex items-center gap-1.5 rounded-2xl px-4 py-2 text-xs font-bold"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 text-cyan-600 dark:text-cyan-400 ${loading ? "animate-spin" : ""}`}
              />
              Ping DBs
            </button>
            <button
              onClick={onOpenUpload}
              className="glass-btn-primary flex items-center gap-1.5 rounded-2xl px-4 py-2 text-xs font-bold"
            >
              <FileJson className="h-3.5 w-3.5" />
              Publish Test JSON
            </button>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="glass-card rounded-2xl p-3.5">
            <p className="text-[11px] text-slate-600 dark:text-slate-400">Exam & Test JSON Store</p>
            <p className="mt-1 flex items-center gap-1.5 text-sm font-extrabold text-slate-900 dark:text-white">
              <Database className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
              {(testDb?.engine || dbStatus?.engine) === "turso" ? "Turso Cloud" : "Local SQLite"}
            </p>
            <p className="mt-0.5 truncate text-[11px] text-slate-600 dark:text-slate-400">
              {testDb?.connected
                ? `Live (${testDb.latency_ms} ms)`
                : dbStatus?.connected
                  ? `Live (${dbStatus.latency_ms} ms)`
                  : "Offline"}
            </p>
          </div>

          <div className="glass-card rounded-2xl p-3.5">
            <p className="text-[11px] text-slate-600 dark:text-slate-400">Users & Leaderboard Store</p>
            <p className="mt-1 flex items-center gap-1.5 text-sm font-extrabold text-slate-900 dark:text-white">
              <Database className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              {userDb?.engine === "mongodb"
                ? "MongoDB Atlas"
                : userDb?.engine === "firestore"
                  ? "Cloud Firestore"
                  : userDb?.engine === "turso"
                    ? "Turso Fallback"
                    : "Local SQLite"}
            </p>
            <p className="mt-0.5 truncate text-[11px] text-slate-600 dark:text-slate-400">
              {userDb?.connected
                ? `Live (${userDb.latency_ms ?? 0} ms)`
                : userDb?.configured
                  ? "Error"
                  : "Using SQL fallback"}
            </p>
          </div>

          <div className="glass-card rounded-2xl p-3.5">
            <p className="text-[11px] text-slate-600 dark:text-slate-400">Firebase Auth & Firestore</p>
            <p className="mt-1 flex items-center gap-1.5 text-sm font-extrabold text-amber-700 dark:text-amber-300">
              {firebaseInfo?.connected
                ? "Firestore Live"
                : firebaseInfo?.auth_ready
                  ? "Auth Ready"
                  : "Not Connected"}
            </p>
            <p className="mt-0.5 truncate font-mono text-[11px] text-slate-600 dark:text-slate-400">
              {firebaseInfo?.project_id
                ? `${firebaseInfo.project_id}${firebaseInfo.latency_ms ? ` (${firebaseInfo.latency_ms} ms)` : ""}`
                : "Add FIREBASE_* in .env"}
            </p>
          </div>

          <div className="glass-card rounded-2xl p-3.5">
            <p className="text-[11px] text-slate-600 dark:text-slate-400">Registered Students</p>
            <p className="mt-1 text-lg font-extrabold text-indigo-700 dark:text-indigo-300">{users.length}</p>
            <p className="text-[11px] text-slate-600 dark:text-slate-400">
              {dbStatus?.counts?.tests ?? 0} tests published
            </p>
          </div>
        </div>
      </div>

      {message && (
        <div className="flex items-center gap-2 rounded-2xl border border-emerald-500/40 bg-emerald-500/15 px-4 py-3 text-xs font-semibold text-emerald-800 dark:text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {message}
        </div>
      )}
      {(error || dbStatus?.error || userDb?.error) && (
        <div className="flex items-center gap-2 rounded-2xl border border-rose-500/40 bg-rose-500/15 px-4 py-3 text-xs font-semibold text-rose-800 dark:text-rose-200">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          {error || dbStatus?.error || userDb?.error}
        </div>
      )}

      {/* Backup & Storage Auto-Clean */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="glass-panel space-y-4 rounded-3xl p-6">
          <h3 className="text-base font-extrabold text-slate-900 dark:text-white">
            Unified Multi-DB Backup & Storage Clean
          </h3>
          <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            Exports exams & test JSONs (Turso) plus users, attempts & Mistake Vault (MongoDB). Auto-saved wrong answers also purge automatically after 7 days.
          </p>
          <div className="flex flex-wrap gap-2.5">
            <a
              href="/api/admin/backup"
              className="glass-btn-primary flex items-center gap-1.5 rounded-2xl px-4 py-2.5 text-xs font-bold"
            >
              <Download className="h-3.5 w-3.5" /> Download Backup
            </a>
            <label className="glass-pill flex cursor-pointer items-center gap-1.5 rounded-2xl px-4 py-2.5 text-xs font-bold">
              <Upload className="h-3.5 w-3.5" /> Restore JSON
              <input type="file" accept=".json" className="hidden" onChange={handleRestore} />
            </label>
            <button
              onClick={handleCleanupMistakes}
              className="glass-pill flex items-center gap-1.5 rounded-2xl px-4 py-2.5 text-xs font-bold text-amber-800 dark:text-amber-300"
            >
              <Trash2 className="h-3.5 w-3.5" /> Clean 7d Mistakes
            </button>
          </div>
        </div>

        <div className="glass-panel space-y-3 rounded-3xl p-6">
          <h3 className="text-base font-extrabold text-slate-900 dark:text-white">
            Multi-Database Stack
          </h3>
          <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
            Environment keys in <code>.env</code> connect Turso, MongoDB Atlas, and Firebase Auth + Firestore:
          </p>
          <div className="glass-card rounded-2xl p-3 font-mono text-[11px] text-cyan-800 dark:text-cyan-200">
            TURSO_DATABASE_URL=libsql://your-db.turso.io
            <br />
            TURSO_AUTH_TOKEN=...
            <br />
            MONGODB_URI=mongodb+srv://...
            <br />
            FIREBASE_WEB_CONFIG=&#123;&quot;apiKey&quot;:&quot;...&quot;,&quot;projectId&quot;:&quot;...&quot;&#125;
            <br />
            FIREBASE_SERVICE_ACCOUNT_JSON=&#123;&quot;type&quot;:&quot;service_account&quot;,...&#125;
          </div>
        </div>
      </div>

      {/* Users Table */}
      <div className="glass-panel overflow-hidden rounded-3xl">
        <div className="flex items-center justify-between border-b border-slate-300/60 px-6 py-4 dark:border-white/10">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900 dark:text-white">
              <Users className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
              Registered Students & Admins
            </h3>
            <p className="text-[11px] text-slate-600 dark:text-slate-400">
              Click any student profile to view full stats, exam preparation, and recent attempts.
            </p>
          </div>
          <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">{users.length} total</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-300/60 text-[11px] uppercase tracking-wider text-slate-600 dark:border-white/10 dark:text-slate-400">
              <tr>
                <th className="px-6 py-3">User (Click for Profile)</th>
                <th className="px-4 py-3">Exam Goal</th>
                <th className="px-4 py-3">Performance</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-6 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200/70 dark:divide-white/5">
              {users.map((u) => {
                const isSelf = currentUser?.id === u.id;
                return (
                  <tr
                    key={u.id}
                    className="transition hover:bg-slate-900/[0.03] dark:hover:bg-white/[0.03]"
                  >
                    <td className="px-6 py-3.5">
                      <button
                        onClick={() => openUserDetail(u.id)}
                        className="flex items-center gap-2.5 text-left hover:underline"
                      >
                        <span
                          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl text-xs font-bold text-white"
                          style={{ backgroundColor: u.avatar_color || "#6366f1" }}
                        >
                          {u.display_name.slice(0, 1).toUpperCase()}
                        </span>
                        <div>
                          <p className="font-bold text-slate-900 dark:text-white">{u.display_name}</p>
                          <p className="text-[11px] text-slate-600 dark:text-slate-400">
                            @{u.username} • {u.role === "admin" ? "Admin" : "Student"}
                          </p>
                        </div>
                      </button>
                    </td>
                    <td className="px-4 py-3.5 text-slate-700 dark:text-slate-300">
                      {u.target_exam_name ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-indigo-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700 dark:text-indigo-300">
                          <GraduationCap className="h-3 w-3" /> {u.target_exam_name}
                        </span>
                      ) : (
                        <span className="text-slate-500 dark:text-slate-400">General</span>
                      )}
                    </td>
                    <td className="px-4 py-3.5 font-semibold text-slate-800 dark:text-slate-200">
                      {u.completed_tests} tests • {u.avg_accuracy ?? 0}% acc
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-wrap gap-1.5">
                        {u.is_banned ? (
                          <span className="rounded-full bg-rose-500/20 px-2.5 py-0.5 text-[10px] font-bold text-rose-800 dark:text-rose-300">
                            Banned
                          </span>
                        ) : (u.warnings_count ?? 0) > 0 ? (
                          <span className="rounded-full bg-amber-500/20 px-2.5 py-0.5 text-[10px] font-bold text-amber-800 dark:text-amber-300">
                            Warned ({u.warnings_count})
                          </span>
                        ) : (
                          <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[10px] font-bold text-emerald-800 dark:text-emerald-300">
                            Active
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-3.5 text-right">
                      <div className="flex flex-wrap justify-end gap-1.5">
                        <button
                          onClick={() => openUserDetail(u.id)}
                          className="glass-pill inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-[11px] font-bold text-indigo-700 dark:text-indigo-300"
                          title="Inspect profile"
                        >
                          <Eye className="h-3.5 w-3.5" /> Details
                        </button>
                        {!isSelf && (
                          <>
                            <button
                              onClick={() => handleToggleRole(u)}
                              className="glass-pill inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-[11px] font-bold"
                            >
                              <UserCheck className="h-3.5 w-3.5" />
                              {u.role === "admin" ? "Student" : "Admin"}
                            </button>
                            <button
                              onClick={() => {
                                setModerationPrompt({ user: u, action: "warn" });
                                setReasonText("");
                              }}
                              className="glass-pill inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-[11px] font-bold text-amber-800 hover:bg-amber-500/15 dark:text-amber-300"
                            >
                              <AlertTriangle className="h-3.5 w-3.5" /> Warn
                            </button>
                            {u.is_banned ? (
                              <button
                                onClick={() => handleUnban(u)}
                                className="glass-pill inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-[11px] font-bold text-emerald-800 hover:bg-emerald-500/15 dark:text-emerald-300"
                              >
                                Unban
                              </button>
                            ) : (
                              <button
                                onClick={() => {
                                  setModerationPrompt({ user: u, action: "ban" });
                                  setReasonText("");
                                }}
                                className="glass-pill inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-[11px] font-bold text-rose-700 hover:bg-rose-500/15 dark:text-rose-300"
                              >
                                <Ban className="h-3.5 w-3.5" /> Ban
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* User Detail Modal */}
      {(selectedDetail || detailLoading) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/65 p-4 backdrop-blur-md">
          <div className="glass-panel relative my-8 w-full max-w-xl rounded-3xl p-6">
            <button
              onClick={() => setSelectedDetail(null)}
              className="glass-pill absolute right-4 top-4 rounded-xl p-2 text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>

            {detailLoading && !selectedDetail ? (
              <p className="py-8 text-center text-xs text-slate-600 dark:text-slate-400">
                Loading student details...
              </p>
            ) : selectedDetail ? (
              <div className="space-y-5">
                <div className="flex items-center gap-3.5 pr-8">
                  <div
                    className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl text-lg font-extrabold text-white"
                    style={{ backgroundColor: selectedDetail.user.avatar_color || "#6366f1" }}
                  >
                    {selectedDetail.user.display_name.slice(0, 1).toUpperCase()}
                  </div>
                  <div className="min-w-0">
                    <h3 className="truncate text-lg font-extrabold text-slate-900 dark:text-white">
                      {selectedDetail.user.display_name}
                    </h3>
                    <p className="truncate text-xs text-slate-600 dark:text-slate-400">
                      @{selectedDetail.user.username}
                      {selectedDetail.user.email ? ` • ${selectedDetail.user.email}` : ""} •{" "}
                      {selectedDetail.user.role === "admin" ? "Admin" : "Student"}
                    </p>
                    <p className="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-indigo-700 dark:text-indigo-300">
                      <Sparkles className="h-3.5 w-3.5" />
                      Exam Preparation:{" "}
                      {selectedDetail.user.target_exam_name || "All Exams / Not set"}
                    </p>
                  </div>
                </div>

                {(selectedDetail.user.is_banned || (selectedDetail.user.warnings_count ?? 0) > 0) && (
                  <div className="rounded-2xl border border-amber-500/40 bg-amber-500/15 px-4 py-3 text-xs text-amber-900 dark:text-amber-200">
                    {selectedDetail.user.is_banned && (
                      <p className="font-bold text-rose-800 dark:text-rose-300">
                        Banned: {selectedDetail.user.ban_reason || "No reason specified"}
                      </p>
                    )}
                    {(selectedDetail.user.warnings_count ?? 0) > 0 && (
                      <p>
                        Warnings ({selectedDetail.user.warnings_count}):{" "}
                        {selectedDetail.user.last_warning_reason}
                      </p>
                    )}
                  </div>
                )}

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="glass-card rounded-2xl p-3 text-center">
                    <p className="text-lg font-extrabold text-slate-900 dark:text-white">
                      {selectedDetail.stats.completed_tests}
                    </p>
                    <p className="text-[11px] text-slate-600 dark:text-slate-400">Unique Tests</p>
                  </div>
                  <div className="glass-card rounded-2xl p-3 text-center">
                    <p className="text-lg font-extrabold text-cyan-700 dark:text-cyan-300">
                      {selectedDetail.stats.avg_accuracy}%
                    </p>
                    <p className="text-[11px] text-slate-600 dark:text-slate-400">Overall Accuracy</p>
                  </div>
                  <div className="glass-card rounded-2xl p-3 text-center">
                    <p className="text-lg font-extrabold text-emerald-700 dark:text-emerald-300">
                      {selectedDetail.stats.total_score}
                    </p>
                    <p className="text-[11px] text-slate-600 dark:text-slate-400">Total Score</p>
                  </div>
                  <div className="glass-card rounded-2xl p-3 text-center">
                    <p className="text-lg font-extrabold text-indigo-700 dark:text-indigo-300">
                      {selectedDetail.stats.total_attempts ?? selectedDetail.stats.completed_tests}
                    </p>
                    <p className="text-[11px] text-slate-600 dark:text-slate-400">Total Attempts</p>
                  </div>
                </div>

                <div>
                  <h4 className="mb-2 text-xs font-extrabold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                    Recent Tests (Latest per test)
                  </h4>
                  {selectedDetail.recent_attempts.length === 0 ? (
                    <p className="text-xs text-slate-600 dark:text-slate-400">No test attempts yet.</p>
                  ) : (
                    <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                      {selectedDetail.recent_attempts.map((a) => (
                        <div
                          key={a.id}
                          className="glass-card flex items-center justify-between rounded-2xl px-3.5 py-2.5 text-xs"
                        >
                          <div className="min-w-0 pr-2">
                            <p className="truncate font-bold text-slate-900 dark:text-white">
                              {a.test_title}
                            </p>
                            <p className="text-[11px] text-slate-600 dark:text-slate-400">
                              {a.exam_name} • {(a.attempt_number ?? 1) > 1 ? `Attempt #${a.attempt_number}` : "1st Attempt"}
                            </p>
                          </div>
                          <div className="shrink-0 text-right">
                            <p className="font-extrabold text-emerald-700 dark:text-emerald-300">
                              {a.score}/{a.max_score}
                            </p>
                            <p className="text-[10px] text-slate-600 dark:text-slate-400">
                              {a.accuracy}% acc
                            </p>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}

      {/* Warn / Ban Reason Modal */}
      {moderationPrompt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/65 p-4 backdrop-blur-md">
          <form onSubmit={submitModeration} className="glass-panel w-full max-w-md space-y-4 rounded-3xl p-6">
            <h3 className="text-lg font-extrabold text-slate-900 dark:text-white">
              {moderationPrompt.action === "warn"
                ? `Send Warning to @${moderationPrompt.user.username}`
                : `Ban Account @${moderationPrompt.user.username}`}
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {moderationPrompt.action === "warn"
                ? "This warning banner will appear clearly to the user across their devices."
                : "Banned users cannot sign in or submit tests until unbanned."}
            </p>
            <textarea
              required
              minLength={2}
              maxLength={300}
              rows={3}
              value={reasonText}
              onChange={(e) => setReasonText(e.target.value)}
              placeholder={
                moderationPrompt.action === "warn"
                  ? "Enter warning message..."
                  : "Enter reason for ban..."
              }
              className="glass-input w-full rounded-2xl p-3 text-sm"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setModerationPrompt(null)}
                className="glass-pill rounded-2xl px-4 py-2 text-xs font-bold"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={actionBusy}
                className={`rounded-2xl px-5 py-2 text-xs font-bold text-white ${
                  moderationPrompt.action === "ban"
                    ? "bg-rose-600 hover:bg-rose-500"
                    : "bg-amber-600 hover:bg-amber-500"
                }`}
              >
                {actionBusy
                  ? "Applying..."
                  : moderationPrompt.action === "warn"
                    ? "Send Warning"
                    : "Confirm Ban"}
              </button>
            </div>
          </form>
        </div>
      )}
        </>
      )}
    </div>
  );
};
