import React from "react";
import {
  AlertTriangle,
  BookMarked,
  BookOpen,
  BookmarkCheck,
  Briefcase,
  Database,
  GraduationCap,
  History,
  LayoutDashboard,
  LogOut,
  Moon,
  Plus,
  Settings2,
  Shield,
  Sun,
  Ticket,
  Trophy,
  User as UserIcon,
} from "lucide-react";
import type { User } from "../types";

export type NavTab =
  | "dashboard"
  | "jobs"
  | "admit_results"
  | "materials"
  | "exams"
  | "leaderboard"
  | "history"
  | "vault"
  | "admin";

interface GlassLayoutProps {
  activeTab: NavTab;
  onTabChange: (tab: NavTab) => void;
  user: User | null;
  dbEngine: "turso" | "sqlite";
  userDbEngine?: "mongodb" | "firestore" | "turso" | "sqlite";
  darkMode: boolean;
  onToggleTheme: () => void;
  onOpenAuth: () => void;
  onEditProfile: () => void;
  onLogout: () => void;
  onOpenUpload: () => void;
  children: React.ReactNode;
}

export const GlassLayout: React.FC<GlassLayoutProps> = ({
  activeTab,
  onTabChange,
  user,
  dbEngine,
  userDbEngine,
  darkMode,
  onToggleTheme,
  onOpenAuth,
  onEditProfile,
  onLogout,
  onOpenUpload,
  children,
}) => {
  const isAdmin = user?.role === "admin";

  const navItems: {
    id: NavTab;
    label: string;
    mobileLabel: string;
    icon: React.ComponentType<{ className?: string }>;
  }[] = [
    { id: "dashboard", label: "Overview", mobileLabel: "Overview", icon: LayoutDashboard },
    { id: "jobs", label: "Latest Jobs", mobileLabel: "Jobs", icon: Briefcase },
    { id: "admit_results", label: "Admit Card & Result", mobileLabel: "Admit/Res", icon: Ticket },
    { id: "materials", label: "Study Material & PYQ", mobileLabel: "PYQ/Notes", icon: BookMarked },
    { id: "exams", label: "Exams", mobileLabel: "Exams", icon: BookOpen },
    { id: "leaderboard", label: "Leaderboard", mobileLabel: "Ranks", icon: Trophy },
    { id: "history", label: "My History", mobileLabel: "History", icon: History },
    { id: "vault", label: "Mistake Vault", mobileLabel: "Vault", icon: BookmarkCheck },
    ...(isAdmin ? [{ id: "admin" as NavTab, label: "Admin Studio", mobileLabel: "Admin", icon: Shield }] : []),
  ];

  return (
    <div className="relative min-h-screen w-full overflow-x-hidden pb-24 lg:pb-8">
      {/* Animated Ambient Mesh Orbs */}
      <div className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
        <div
          className={`absolute inset-0 transition-colors duration-500 ${
            darkMode
              ? "bg-[radial-gradient(ellipse_at_top,#0f172a_0%,#060916_65%,#03050d_100%)]"
              : "bg-[radial-gradient(ellipse_at_top,#e0e7ff_0%,#eef2ff_55%,#f8fafc_100%)]"
          }`}
        />
        <div
          className={`animate-float-slow absolute -left-24 -top-24 h-[420px] w-[420px] rounded-full blur-[110px] ${
            darkMode ? "bg-indigo-600/25" : "bg-indigo-400/35"
          }`}
        />
        <div
          className={`animate-float-reverse absolute -right-20 top-1/4 h-[380px] w-[380px] rounded-full blur-[110px] ${
            darkMode ? "bg-cyan-500/20" : "bg-cyan-300/40"
          }`}
        />
        <div
          className={`animate-float-slow absolute bottom-0 left-1/3 h-[340px] w-[340px] rounded-full blur-[120px] ${
            darkMode ? "bg-fuchsia-600/18" : "bg-violet-300/35"
          }`}
        />
      </div>

      <div className="mx-auto flex max-w-[1440px] gap-6 px-3 pt-3 sm:px-6 sm:pt-6">
        {/* Desktop Floating Glass Sidebar */}
        <aside className="sticky top-6 hidden h-[calc(100vh-3rem)] w-64 shrink-0 flex-col justify-between gap-4 rounded-3xl p-5 glass-panel lg:flex">
          <div className="flex min-h-0 flex-1 flex-col space-y-5">
            {/* Brand */}
            <div className="flex shrink-0 items-center gap-3 px-1">
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 via-violet-500 to-cyan-400 text-white shadow-lg shadow-indigo-500/30">
                <GraduationCap className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-lg font-extrabold tracking-tight text-slate-900 dark:text-white">
                  TestApp
                </h1>
                <p className="text-[11px] font-medium text-slate-600 dark:text-slate-400">
                  Jobs, PYQs & Free Mock Tests
                </p>
              </div>
            </div>

            {isAdmin ? (
              <button
                onClick={onOpenUpload}
                className="glass-btn-primary flex shrink-0 w-full items-center justify-center gap-2 rounded-2xl px-4 py-3 text-sm font-semibold"
              >
                <Plus className="h-4 w-4" />
                Upload Mock Test
              </button>
            ) : (
              <button
                onClick={() => onTabChange("exams")}
                className="glass-btn-primary flex shrink-0 w-full items-center justify-center gap-2 rounded-2xl px-4 py-3 text-sm font-semibold"
              >
                <BookOpen className="h-4 w-4" />
                Practice Tests
              </button>
            )}

            {/* Navigation */}
            <nav className="min-h-0 flex-1 space-y-1 overflow-y-auto pr-1 no-scrollbar">
              {navItems.map((item) => {
                const Icon = item.icon;
                const active = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => onTabChange(item.id)}
                    className={`flex w-full items-center justify-between rounded-2xl px-3.5 py-2.5 text-sm font-semibold transition-all ${
                      active
                        ? "bg-indigo-500/20 text-indigo-600 shadow-[inset_0_1px_0_rgba(255,255,255,0.25)] ring-1 ring-indigo-400/40 dark:bg-white/12 dark:text-white dark:ring-white/20"
                        : "text-slate-600 hover:bg-white/40 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-white/[0.06] dark:hover:text-white"
                    }`}
                  >
                    <span className="flex items-center gap-3">
                      <Icon className="h-4 w-4" />
                      {item.label}
                    </span>
                  </button>
                );
              })}
            </nav>
          </div>

          {/* Bottom Status & User */}
          <div className="shrink-0 space-y-3 border-t border-slate-200/50 pt-4 dark:border-white/10">
            <div className="glass-pill flex items-center justify-between rounded-2xl px-3 py-2 text-xs">
              {isAdmin ? (
                <span className="flex items-center gap-2 font-medium text-slate-600 dark:text-slate-300">
                  <Database className="h-3.5 w-3.5 text-emerald-400" />
                  {dbEngine === "turso" && userDbEngine === "mongodb"
                    ? "Turso + MongoDB"
                    : dbEngine === "turso" && userDbEngine === "firestore"
                      ? "Turso + Firestore"
                      : dbEngine === "turso"
                        ? "Turso Cloud DB"
                        : userDbEngine === "mongodb"
                          ? "SQLite + MongoDB"
                          : userDbEngine === "firestore"
                            ? "SQLite + Firestore"
                            : "Local SQLite"}
                </span>
              ) : (
                <span className="flex items-center gap-2 font-semibold text-slate-700 dark:text-slate-200">
                  {darkMode ? <Moon className="h-3.5 w-3.5 text-indigo-400" /> : <Sun className="h-3.5 w-3.5 text-amber-500" />}
                  {darkMode ? "Dark Glass" : "Light Glass"}
                </span>
              )}
              <button
                onClick={onToggleTheme}
                title="Toggle Dark / Light Glass"
                className="rounded-xl p-1.5 text-slate-600 transition hover:bg-white/40 dark:text-slate-300 dark:hover:bg-white/10"
              >
                {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
            </div>

            {user ? (
              <div className="glass-card flex items-center justify-between rounded-2xl p-2.5">
                <button
                  onClick={onEditProfile}
                  title="Edit Display Name & Target Exam"
                  className="flex min-w-0 flex-1 items-center gap-2.5 text-left"
                >
                  <div
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-sm font-bold text-white"
                    style={{ background: user.avatar_color || "#6366f1" }}
                  >
                    {user.display_name.slice(0, 1).toUpperCase()}
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-xs font-bold text-slate-900 dark:text-white">
                      {user.display_name}
                    </p>
                    <p className="truncate text-[11px] text-slate-600 dark:text-slate-400">
                      @{user.username} {isAdmin ? "• Admin" : ""}
                    </p>
                    {user.target_exam_name && (
                      <p className="truncate text-[10px] font-semibold text-indigo-700 dark:text-indigo-300">
                        Goal: {user.target_exam_name}
                      </p>
                    )}
                  </div>
                </button>
                <div className="flex items-center gap-1">
                  <button
                    onClick={onEditProfile}
                    title="Profile & Exam Goal"
                    className="rounded-xl p-1.5 text-slate-600 hover:bg-indigo-500/15 hover:text-indigo-700 dark:text-slate-300 dark:hover:text-indigo-300"
                  >
                    <Settings2 className="h-4 w-4" />
                  </button>
                  <button
                    onClick={onLogout}
                    title="Sign out"
                    className="rounded-xl p-1.5 text-slate-600 hover:bg-rose-500/15 hover:text-rose-600 dark:text-slate-400 dark:hover:text-rose-400"
                  >
                    <LogOut className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ) : (
              <button
                onClick={onOpenAuth}
                className="glass-card glass-card-hover flex w-full items-center justify-center gap-2 rounded-2xl px-3 py-2.5 text-xs font-bold"
              >
                <UserIcon className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                Sign In / Join Free
              </button>
            )}
          </div>
        </aside>

        {/* Main Content Area */}
        <div className="flex min-w-0 flex-1 flex-col gap-5">
          {/* Mobile / Tablet Top Glass Header */}
          <header className="glass-panel flex items-center justify-between rounded-2xl px-4 py-3 lg:hidden">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 text-white shadow-md">
                <GraduationCap className="h-4 w-4" />
              </div>
              <div>
                <p className="text-sm font-extrabold leading-tight text-slate-900 dark:text-white">
                  TestApp
                </p>
                <p className="text-[10px] font-medium text-slate-600 dark:text-slate-400">
                  {user?.target_exam_name ? `Goal: ${user.target_exam_name}` : "Free Exam Practice & Ranks"}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {isAdmin && (
                <button
                  onClick={onOpenUpload}
                  className="glass-btn-primary flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Upload
                </button>
              )}
              <button
                onClick={onToggleTheme}
                className="glass-pill rounded-xl p-2 text-slate-700 dark:text-slate-200"
              >
                {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
              {user ? (
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={onEditProfile}
                    title="Profile & Target Exam"
                    className="flex h-8 w-8 items-center justify-center rounded-xl text-xs font-bold text-white"
                    style={{ background: user.avatar_color || "#6366f1" }}
                  >
                    {user.display_name.slice(0, 1).toUpperCase()}
                  </button>
                  <button
                    onClick={onLogout}
                    title="Sign out"
                    className="glass-pill rounded-xl p-2 text-slate-700 hover:text-rose-600 dark:text-slate-200 dark:hover:text-rose-400"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                  </button>
                </div>
              ) : (
                <button
                  onClick={onOpenAuth}
                  className="glass-pill rounded-xl px-3 py-1.5 text-xs font-bold text-indigo-700 dark:text-indigo-300"
                >
                  Sign In
                </button>
              )}
            </div>
          </header>

          {user && (user.warnings_count ?? 0) > 0 && (
            <div className="glass-card flex items-center gap-2.5 rounded-2xl border-amber-500/40 bg-amber-500/15 px-4 py-3 text-xs font-semibold text-amber-800 dark:text-amber-200">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
              <span>
                Admin Warning ({user.warnings_count}): {user.last_warning_reason || "Please follow platform guidelines."}
              </span>
            </div>
          )}

          {/* Page Canvas */}
          <main className="flex-1">{children}</main>
        </div>
      </div>

      {/* Mobile Floating Glass Bottom Navigation */}
      <nav className="fixed bottom-3 left-3 right-3 z-40 mx-auto max-w-2xl rounded-2xl p-1.5 glass-panel lg:hidden">
        <div className="flex items-center gap-1 overflow-x-auto no-scrollbar">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onTabChange(item.id)}
                className={`flex min-w-[66px] shrink-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-xl px-2 py-2 text-[10px] font-semibold transition ${
                  active
                    ? "bg-indigo-500/25 text-indigo-600 dark:bg-white/15 dark:text-white"
                    : "text-slate-600 dark:text-slate-300"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span className="truncate">{item.mobileLabel}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
};
