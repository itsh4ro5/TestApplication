import type {
  AdminDbStatus,
  AdminUserDetail,
  AdminUserItem,
  AttemptHistoryItem,
  AttemptResult,
  AutoFetchConfig,
  BookmarkItem,
  ExamTopic,
  LeaderboardEntry,
  PortalSummary,
  QuestionItem,
  StudyMaterialItem,
  TestSummary,
  UpdateItem,
  User,
  UserStats,
} from "./types";

const TOKEN_STORAGE_KEY = "testapp_auth_token";
const LEGACY_TOKEN_STORAGE_KEY = "testflow_auth_token";

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY) || localStorage.getItem(LEGACY_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    localStorage.removeItem(LEGACY_TOKEN_STORAGE_KEY);
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers || {});
  const token = getStoredToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(path, {
    ...options,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errData = await res.json();
      if (errData?.detail) {
        message = typeof errData.detail === "string" ? errData.detail : JSON.stringify(errData.detail);
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Auth
  me: () => request<{ user: User | null; stats: UserStats | null; has_admin: boolean }>("/api/auth/me"),
  login: async (username: string, password: string) => {
    const data = await request<{ user: User; token: string }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    setStoredToken(data.token);
    return data;
  },
  register: async (username: string, displayName: string, password: string, targetExamId?: string) => {
    const data = await request<{ user: User; token: string }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        username,
        display_name: displayName,
        password,
        target_exam_id: targetExamId || null,
      }),
    });
    setStoredToken(data.token);
    return data;
  },
  updateProfile: async (payload: {
    display_name?: string;
    username?: string;
    password?: string;
    target_exam_id?: string | null;
    complete_onboarding?: boolean;
  }) => {
    const data = await request<{ user: User; token: string }>("/api/auth/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    if (data.token) setStoredToken(data.token);
    return data;
  },
  logout: async () => {
    await request<{ ok: boolean }>("/api/auth/logout", { method: "POST" });
    setStoredToken(null);
  },
  firebaseConfig: () =>
    request<{ enabled: boolean; config: Record<string, string> }>("/api/auth/firebase-config"),
  loginWithFirebase: async (idToken: string) => {
    const data = await request<{ user: User; token: string; is_new_user?: boolean }>("/api/auth/firebase", {
      method: "POST",
      body: JSON.stringify({ id_token: idToken }),
    });
    setStoredToken(data.token);
    return data;
  },

  // Bootstrap & Dashboard
  bootstrap: () =>
    request<{
      user: User | null;
      has_admin: boolean;
      stats: UserStats | null;
      counts: {
        exams: number;
        tests: number;
        questions: number;
        completed_attempts: number;
        aspirants: number;
        active_jobs?: number;
      };
      portal?: PortalSummary;
      recent_tests: TestSummary[];
      recent_attempts: AttemptHistoryItem[];
      exams: ExamTopic[];
      tests: TestSummary[];
      db_engine: "turso" | "sqlite";
      test_db_engine?: "turso" | "sqlite";
      user_db_engine?: "mongodb" | "firestore" | "turso" | "sqlite";
      firebase_auth_ready?: boolean;
      firestore_connected?: boolean;
      firebase_config?: { enabled: boolean; config: Record<string, string> };
    }>("/api/bootstrap"),
  dashboard: () =>
    request<{
      counts: {
        exams: number;
        tests: number;
        questions: number;
        completed_attempts: number;
        aspirants: number;
        active_jobs?: number;
      };
      portal?: PortalSummary;
      recent_tests: TestSummary[];
      my_stats: UserStats | null;
      recent_attempts: AttemptHistoryItem[];
      db_engine: "turso" | "sqlite";
      test_db_engine?: "turso" | "sqlite";
      user_db_engine?: "mongodb" | "firestore" | "turso" | "sqlite";
      firebase_auth_ready?: boolean;
      firestore_connected?: boolean;
    }>("/api/dashboard"),

  // Exams & Tests
  listExams: () => request<{ exams: ExamTopic[] }>("/api/exams"),
  createExam: (payload: {
    name: string;
    description?: string;
    accent_color?: string;
    parent_id?: string | null;
  }) =>
    request<{ exam: ExamTopic; created: boolean }>("/api/exams", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteExam: (examId: string) => request<{ ok: boolean }>(`/api/exams/${examId}`, { method: "DELETE" }),

  listTests: (params?: { examId?: string; q?: string; includeSubfolders?: boolean }) => {
    const qs = new URLSearchParams();
    if (params?.examId) qs.set("exam_id", params.examId);
    if (params?.includeSubfolders === false) qs.set("include_subfolders", "false");
    if (params?.q) qs.set("q", params.q);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ tests: TestSummary[] }>(`/api/tests${suffix}`);
  },
  uploadTest: (formData: FormData) =>
    request<{ test: TestSummary }>("/api/tests/upload", {
      method: "POST",
      body: formData,
    }),
  deleteTest: (testId: string) => request<{ ok: boolean }>(`/api/tests/${testId}`, { method: "DELETE" }),

  // Attempts
  startAttempt: async (testId: string, mode: "exam" | "practice") => {
    const data = await request<{
      attempt_id: string;
      mode: "exam" | "practice";
      user: User;
      token?: string;
      test: TestSummary & { questions: QuestionItem[] };
      answers: Record<string, number>;
      marked: string[];
    }>("/api/attempts/start", {
      method: "POST",
      body: JSON.stringify({ test_id: testId, mode }),
    });
    if (data.token) {
      setStoredToken(data.token);
    }
    return data;
  },
  saveAnswer: (
    attemptId: string,
    payload: {
      question_id: string;
      selected_index: number | null;
      marked?: boolean;
      time_spent_seconds?: number;
    }
  ) =>
    request<{
      ok: boolean;
      answers: Record<string, number>;
      marked: string[];
      feedback?: {
        is_correct: boolean;
        correct_index: number;
        explanation: string;
        explanation_hi?: string;
      } | null;
    }>(`/api/attempts/${attemptId}/answer`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitAttempt: (
    attemptId: string,
    payload: {
      answers: Record<string, number>;
      marked: string[];
      timings: Record<string, number>;
      time_taken_seconds: number;
    }
  ) =>
    request<AttemptResult>(`/api/attempts/${attemptId}/submit`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAttempt: (attemptId: string) => request<AttemptResult>(`/api/attempts/${attemptId}`),
  myHistory: () => request<{ attempts: AttemptHistoryItem[] }>("/api/attempts/my/history"),

  // Bookmarks
  listBookmarks: (mistakesOnly = false) =>
    request<{ bookmarks: BookmarkItem[] }>(`/api/bookmarks?mistakes_only=${mistakesOnly}`),
  toggleBookmark: (testId: string, questionId: string) =>
    request<{ bookmarked: boolean }>("/api/bookmarks/toggle", {
      method: "POST",
      body: JSON.stringify({ test_id: testId, question_id: questionId }),
    }),

  // Leaderboard
  leaderboard: (params?: { testId?: string; examId?: string }) => {
    const qs = new URLSearchParams();
    if (params?.testId) qs.set("test_id", params.testId);
    if (params?.examId) qs.set("exam_id", params.examId);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ entries: LeaderboardEntry[]; my_rank: LeaderboardEntry | null }>(
      `/api/leaderboard${suffix}`
    );
  },

  // Admin Studio
  adminStatus: () => request<AdminDbStatus>("/api/admin/status"),
  adminUsers: () => request<{ users: AdminUserItem[] }>("/api/admin/users"),
  adminUserDetail: (userId: string) => request<AdminUserDetail>(`/api/admin/users/${userId}`),
  updateUserRole: (userId: string, role: "admin" | "member") =>
    request<{ ok: boolean; role: string }>(`/api/admin/users/${userId}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }),
  warnUser: (userId: string, reason: string) =>
    request<{ user: AdminUserItem }>(`/api/admin/users/${userId}/warn`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  banUser: (userId: string, banned: boolean, reason = "") =>
    request<{ user: AdminUserItem }>(`/api/admin/users/${userId}/ban`, {
      method: "PATCH",
      body: JSON.stringify({ banned, reason }),
    }),
  cleanupMistakes: () =>
    request<{ ok: boolean; removed: number }>("/api/admin/cleanup-mistakes", {
      method: "POST",
    }),
  restoreBackup: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{
      ok: boolean;
      restored_exams: number;
      restored_tests: number;
      restored_attempts: number;
    }>("/api/admin/restore", {
      method: "POST",
      body: fd,
    });
  },

  // Portal: Jobs, Admit Cards, Results, Study Materials & Auto-Updater
  portalSummary: () => request<PortalSummary>("/api/portal/summary"),
  listUpdates: (params?: {
    category?: string;
    stateOrBoard?: string;
    qualification?: string;
    q?: string;
    includeDrafts?: boolean;
  }) => {
    const qs = new URLSearchParams();
    if (params?.category) qs.set("category", params.category);
    if (params?.stateOrBoard) qs.set("state_or_board", params.stateOrBoard);
    if (params?.qualification) qs.set("qualification", params.qualification);
    if (params?.q) qs.set("q", params.q);
    if (params?.includeDrafts) qs.set("include_drafts", "true");
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ updates: UpdateItem[] }>(`/api/updates${suffix}`);
  },
  getUpdate: (idOrSlug: string) => request<{ update: UpdateItem }>(`/api/updates/${encodeURIComponent(idOrSlug)}`),
  listStudyMaterials: (params?: { type?: string; examCategory?: string; q?: string }) => {
    const qs = new URLSearchParams();
    if (params?.type) qs.set("type", params.type);
    if (params?.examCategory) qs.set("exam_category", params.examCategory);
    if (params?.q) qs.set("q", params.q);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ materials: StudyMaterialItem[] }>(`/api/study-materials${suffix}`);
  },

  createUpdate: (payload: Partial<UpdateItem>) =>
    request<{ update: UpdateItem }>("/api/admin/updates", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchUpdate: (id: string, payload: Partial<UpdateItem>) =>
    request<{ update: UpdateItem }>(`/api/admin/updates/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  publishUpdate: (id: string) =>
    request<{ update: UpdateItem }>(`/api/admin/updates/${id}/publish`, {
      method: "POST",
    }),
  deleteUpdate: (id: string) => request<{ ok: boolean }>(`/api/admin/updates/${id}`, { method: "DELETE" }),

  createStudyMaterial: (payload: Partial<StudyMaterialItem>) =>
    request<{ material: StudyMaterialItem }>("/api/admin/study-materials", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteStudyMaterial: (id: string) =>
    request<{ ok: boolean }>(`/api/admin/study-materials/${id}`, { method: "DELETE" }),

  getAutoFetchConfig: () => request<{ config: AutoFetchConfig }>("/api/admin/auto-fetch/config"),
  saveAutoFetchConfig: (payload: Record<string, unknown>) =>
    request<{ config: AutoFetchConfig }>("/api/admin/auto-fetch/config", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  runAutoFetchNow: () =>
    request<{
      result: {
        ok: boolean;
        created_drafts: number;
        skipped_duplicates: number;
        draft_titles?: string[];
        whatsapp_status?: string;
        errors?: string[];
      };
      config: AutoFetchConfig;
    }>("/api/admin/auto-fetch/run", { method: "POST" }),
  testWhatsappAlert: () =>
    request<{ ok: boolean; detail: string }>("/api/admin/auto-fetch/test-whatsapp", { method: "POST" }),
};
