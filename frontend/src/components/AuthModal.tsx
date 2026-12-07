import React, { useEffect, useState } from "react";
import { GraduationCap, Lock, ShieldCheck, Smartphone, Sparkles, User as UserIcon, X } from "lucide-react";
import { api } from "../api";
import { signInWithFirebaseGoogle } from "../firebase";
import type { ExamTopic, User } from "../types";

interface AuthModalProps {
  open: boolean;
  exams: ExamTopic[];
  profileUser?: User | null;
  forceOnboarding?: boolean;
  initialFbConfig?: Record<string, string> | null;
  onClose: () => void;
  onSuccess: (user: User) => void;
}

export const AuthModal: React.FC<AuthModalProps> = ({
  open,
  exams,
  profileUser,
  forceOnboarding = false,
  initialFbConfig = null,
  onClose,
  onSuccess,
}) => {
  const [mode, setMode] = useState<"login" | "register" | "onboarding">("login");
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [targetExamId, setTargetExamId] = useState("");
  const [isFirstGoogleSetup, setIsFirstGoogleSetup] = useState(false);

  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [fbConfig, setFbConfig] = useState<Record<string, string> | null>(initialFbConfig);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setError("");
    setPassword("");
    if (profileUser && (forceOnboarding || profileUser.needs_onboarding)) {
      setMode("onboarding");
      setIsFirstGoogleSetup(Boolean(profileUser.needs_onboarding));
      setUsername(profileUser.username || "");
      setDisplayName(profileUser.needs_onboarding ? "" : profileUser.display_name || "");
      setTargetExamId(profileUser.target_exam_id || "");
    } else if (profileUser) {
      setMode("onboarding");
      setIsFirstGoogleSetup(false);
      setUsername(profileUser.username || "");
      setDisplayName(profileUser.display_name || "");
      setTargetExamId(profileUser.target_exam_id || "");
    } else {
      setMode("login");
      setIsFirstGoogleSetup(false);
      setUsername("");
      setDisplayName("");
      setTargetExamId("");
    }
    if (initialFbConfig) {
      setFbConfig(initialFbConfig);
    } else {
      api
        .firebaseConfig()
        .then((res) => {
          setFbConfig(res.enabled ? res.config : null);
        })
        .catch(() => setFbConfig(null));
    }
  }, [open, profileUser, forceOnboarding, initialFbConfig]);

  if (!open) return null;

  const handleGoogleSignIn = async () => {
    if (!fbConfig) return;
    setError("");
    setGoogleLoading(true);
    try {
      const idToken = await signInWithFirebaseGoogle(fbConfig);
      const res = await api.loginWithFirebase(idToken);
      onSuccess(res.user);
      if (res.is_new_user || res.user.needs_onboarding) {
        setIsFirstGoogleSetup(true);
        setMode("onboarding");
        setUsername(res.user.username || "");
        // Let first-time Google user choose their own name manually instead of forcing Gmail's name
        setDisplayName("");
        setPassword("");
        setTargetExamId(res.user.target_exam_id || "");
      } else {
        onClose();
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Google Sign-In failed";
      if (msg.includes("auth/unauthorized-domain")) {
        setError(
          `Domain "${window.location.hostname}" is not in Firebase Authorized Domains yet. Open http://localhost:${window.location.port || "8000"} or add "${window.location.hostname}" in Firebase Console → Authentication → Settings → Authorized domains.`
        );
      } else {
        setError(msg);
      }
    } finally {
      setGoogleLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (mode === "onboarding") {
        const res = await api.updateProfile({
          display_name: displayName.trim(),
          username: username.trim() || undefined,
          password: password || undefined,
          target_exam_id: targetExamId,
          complete_onboarding: true,
        });
        onSuccess(res.user);
        onClose();
      } else {
        const res =
          mode === "login"
            ? await api.login(username, password)
            : await api.register(username, displayName || username, password, targetExamId || undefined);
        onSuccess(res.user);
        onClose();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/60 p-4 backdrop-blur-md">
      <div className="glass-panel relative my-8 w-full max-w-md rounded-3xl p-6 sm:p-8">
        {!(mode === "onboarding" && isFirstGoogleSetup) && (
          <button
            onClick={onClose}
            className="glass-pill absolute right-4 top-4 rounded-xl p-2 text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        )}

        <div className="mb-5 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-indigo-500/20 text-indigo-600 ring-1 ring-indigo-500/30 dark:text-indigo-400">
            {mode === "onboarding" ? <Sparkles className="h-5 w-5" /> : <Smartphone className="h-5 w-5" />}
          </div>
          <div>
            <h2 className="text-xl font-extrabold text-slate-900 dark:text-white">
              {mode === "onboarding"
                ? isFirstGoogleSetup
                  ? "Complete Your Setup"
                  : "Profile & Exam Goal"
                : mode === "login"
                  ? "Sync Across Devices"
                  : "Create Aspirant Profile"}
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {mode === "onboarding"
                ? "Set your display name, optional password, and target exam."
                : "Use the same login on your PC & mobiles — 90-day persistent session."}
            </p>
          </div>
        </div>

        {/* Firebase Google Sign-In when configured */}
        {mode !== "onboarding" && fbConfig && (
          <div className="mb-5">
            <button
              type="button"
              onClick={handleGoogleSignIn}
              disabled={googleLoading}
              className="glass-card glass-card-hover flex w-full items-center justify-center gap-2.5 rounded-2xl py-3 text-sm font-bold"
            >
              <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden="true">
                <path
                  fill="#4285F4"
                  d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                />
                <path
                  fill="#34A853"
                  d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                />
                <path
                  fill="#FBBC05"
                  d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                />
                <path
                  fill="#EA4335"
                  d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                />
              </svg>
              {googleLoading ? "Connecting Google..." : "Continue with Google (Firebase)"}
            </button>

            <div className="my-4 flex items-center gap-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              <span className="h-px flex-1 bg-slate-300/70 dark:bg-white/10" />
              or username
              <span className="h-px flex-1 bg-slate-300/70 dark:bg-white/10" />
            </div>
          </div>
        )}

        {mode !== "onboarding" && (
          <div className="glass-pill mb-5 grid grid-cols-2 rounded-2xl p-1">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError("");
              }}
              className={`rounded-xl py-2 text-xs font-bold transition ${
                mode === "login"
                  ? "bg-indigo-500 text-white shadow"
                  : "text-slate-700 dark:text-slate-300"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError("");
              }}
              className={`rounded-xl py-2 text-xs font-bold transition ${
                mode === "register"
                  ? "bg-indigo-500 text-white shadow"
                  : "text-slate-700 dark:text-slate-300"
              }`}
            >
              New Account
            </button>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "onboarding" ? (
            <>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Your Display Name (shown on Leaderboard)
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  maxLength={50}
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Enter your display name"
                  className="glass-input w-full rounded-2xl px-4 py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Username
                </label>
                <div className="relative">
                  <UserIcon className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-slate-500 dark:text-slate-400" />
                  <input
                    type="text"
                    required
                    minLength={2}
                    maxLength={32}
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="Choose your username"
                    className="glass-input w-full rounded-2xl py-2.5 pl-10 pr-4 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Password (Optional — also lets you sign in with username)
                </label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-slate-500 dark:text-slate-400" />
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Optional (min 4 characters)"
                    className="glass-input w-full rounded-2xl py-2.5 pl-10 pr-4 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-300">
                  <GraduationCap className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
                  Which exam are you preparing for?
                </label>
                <select
                  value={targetExamId}
                  onChange={(e) => setTargetExamId(e.target.value)}
                  className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-sm"
                >
                  <option value="" className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
                    All Exams / Decide Later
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
            </>
          ) : (
            <>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Username
                </label>
                <div className="relative">
                  <UserIcon className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-slate-500 dark:text-slate-400" />
                  <input
                    type="text"
                    required
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="Enter username"
                    className="glass-input w-full rounded-2xl py-2.5 pl-10 pr-4 text-sm"
                  />
                </div>
              </div>

              {mode === "register" && (
                <>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                      Display Name (shown on Leaderboard)
                    </label>
                    <input
                      type="text"
                      value={displayName}
                      onChange={(e) => setDisplayName(e.target.value)}
                      placeholder="Enter your display name"
                      className="glass-input w-full rounded-2xl px-4 py-2.5 text-sm"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                      Target Exam Preparation
                    </label>
                    <select
                      value={targetExamId}
                      onChange={(e) => setTargetExamId(e.target.value)}
                      className="glass-input w-full rounded-2xl px-3.5 py-2.5 text-sm"
                    >
                      <option value="" className="bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
                        All Exams / General Practice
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
                </>
              )}

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Password / PIN
                </label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-slate-500 dark:text-slate-400" />
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 4 characters"
                    className="glass-input w-full rounded-2xl py-2.5 pl-10 pr-4 text-sm"
                  />
                </div>
              </div>
            </>
          )}

          {error && (
            <div className="rounded-2xl border border-rose-500/40 bg-rose-500/15 px-3.5 py-2.5 text-xs font-medium text-rose-700 dark:text-rose-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="glass-btn-primary flex w-full items-center justify-center gap-2 rounded-2xl py-3 text-sm font-bold disabled:opacity-60"
          >
            <ShieldCheck className="h-4 w-4" />
            {loading
              ? "Saving..."
              : mode === "onboarding"
                ? "Save Profile & Continue"
                : mode === "login"
                  ? "Sign In & Sync"
                  : "Create Account"}
          </button>
        </form>
      </div>
    </div>
  );
};
