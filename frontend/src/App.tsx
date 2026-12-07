import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { AuthModal } from "./components/AuthModal";
import { GlassLayout, type NavTab } from "./components/GlassLayout";
import { UploadModal } from "./components/UploadModal";
import { AdminStudio } from "./pages/AdminStudio";
import { Dashboard } from "./pages/Dashboard";
import { ExamLibrary } from "./pages/ExamLibrary";
import { ExamPlayer } from "./pages/ExamPlayer";
import { HistoryPage } from "./pages/HistoryPage";
import { JobDetailPage } from "./pages/JobDetailPage";
import { LeaderboardPage } from "./pages/LeaderboardPage";
import { MistakeVault } from "./pages/MistakeVault";
import { ResultsView } from "./pages/ResultsView";
import { StudyMaterialPage } from "./pages/StudyMaterialPage";
import { UpdatesPortalPage } from "./pages/UpdatesPortalPage";
import type {
  AttemptHistoryItem,
  AttemptResult,
  ExamTopic,
  PortalSummary,
  QuestionItem,
  TestSummary,
  User,
  UserStats,
} from "./types";

interface ActiveSession {
  attemptId: string;
  mode: "exam" | "practice";
  test: TestSummary & { questions: QuestionItem[] };
  answers: Record<string, number>;
  marked: string[];
}

const BOOT_CACHE_KEY = "testapp_bootstrap_cache_v1";

function readBootCache(): {
  exams?: ExamTopic[];
  tests?: TestSummary[];
  counts?: {
    exams: number;
    tests: number;
    questions: number;
    completed_attempts: number;
    aspirants: number;
    active_jobs?: number;
  };
  portal?: PortalSummary;
  db_engine?: "turso" | "sqlite";
  user_db_engine?: "mongodb" | "firestore" | "turso" | "sqlite";
} | null {
  try {
    const raw = localStorage.getItem(BOOT_CACHE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function App() {
  const initialCache = readBootCache();
  const [darkMode, setDarkMode] = useState(true);
  const [activeTab, setActiveTab] = useState<NavTab>("dashboard");
  const [user, setUser] = useState<User | null>(null);
  const [hasAdmin, setHasAdmin] = useState(true);
  const [userStats, setUserStats] = useState<UserStats | null>(null);
  const [dbEngine, setDbEngine] = useState<"turso" | "sqlite">(initialCache?.db_engine || "sqlite");
  const [userDbEngine, setUserDbEngine] = useState<"mongodb" | "firestore" | "turso" | "sqlite">(
    initialCache?.user_db_engine || initialCache?.db_engine || "sqlite"
  );
  const [exams, setExams] = useState<ExamTopic[]>(initialCache?.exams || []);
  const [tests, setTests] = useState<TestSummary[]>(initialCache?.tests || []);
  const [portal, setPortal] = useState<PortalSummary | null>(initialCache?.portal || null);
  const [recentAttempts, setRecentAttempts] = useState<AttemptHistoryItem[]>([]);
  const [fbConfig, setFbConfig] = useState<Record<string, string> | null>(null);
  const [counts, setCounts] = useState(
    initialCache?.counts || {
      exams: 0,
      tests: 0,
      questions: 0,
      completed_attempts: 0,
      aspirants: 0,
      active_jobs: 0,
    }
  );

  const [selectedUpdateSlug, setSelectedUpdateSlug] = useState<string | null>(() => {
    const p = window.location.pathname;
    if (p.startsWith("/updates/")) {
      return decodeURIComponent(p.slice("/updates/".length).replace(/\/+$/, "")) || null;
    }
    return null;
  });
  const [adminSection, setAdminSection] = useState<"overview" | "posts" | "autofetch">(() =>
    window.location.pathname === "/admin/add-post" ? "posts" : "overview"
  );
  const [examFilterOverrideId, setExamFilterOverrideId] = useState<string | undefined>(undefined);
  const [materialFilter, setMaterialFilter] = useState<{ type: string; examCategory: string }>({
    type: "all",
    examCategory: "all",
  });

  const [authOpen, setAuthOpen] = useState(false);
  const [profileUserForModal, setProfileUserForModal] = useState<User | null>(null);
  const [forceOnboarding, setForceOnboarding] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadExamId, setUploadExamId] = useState<string | undefined>(undefined);

  const [activeSession, setActiveSession] = useState<ActiveSession | null>(null);
  const [activeResult, setActiveResult] = useState<AttemptResult | null>(null);
  const [leaderboardTestId, setLeaderboardTestId] = useState<string | undefined>(undefined);

  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) root.classList.add("dark");
    else root.classList.remove("dark");
  }, [darkMode]);

  const loadAll = useCallback(async () => {
    try {
      const boot = await api.bootstrap();
      setUser(boot.user);
      setHasAdmin(boot.has_admin);
      setUserStats(boot.stats);
      if (boot.user?.needs_onboarding) {
        setProfileUserForModal(boot.user);
        setForceOnboarding(true);
        setAuthOpen(true);
      }
      setCounts(boot.counts);
      setRecentAttempts(boot.recent_attempts);
      setDbEngine(boot.db_engine);
      setUserDbEngine(boot.user_db_engine || boot.db_engine);
      setExams(boot.exams);
      setTests(boot.tests);
      setPortal(boot.portal || null);
      if (window.location.pathname === "/admin/add-post" && boot.user?.role === "admin") {
        setAdminSection("posts");
        setActiveTab("admin");
      }
      if (boot.firebase_config) {
        setFbConfig(boot.firebase_config.enabled ? boot.firebase_config.config : null);
      }
      try {
        localStorage.setItem(
          BOOT_CACHE_KEY,
          JSON.stringify({
            exams: boot.exams,
            tests: boot.tests,
            counts: boot.counts,
            portal: boot.portal,
            db_engine: boot.db_engine,
            user_db_engine: boot.user_db_engine || boot.db_engine,
          })
        );
      } catch {
        // ignore storage quota errors
      }
    } catch {
      // ignore transient startup errors
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleStartTest = async (testId: string, mode: "exam" | "practice") => {
    const res = await api.startAttempt(testId, mode);
    setUser(res.user);
    setActiveResult(null);
    setActiveSession({
      attemptId: res.attempt_id,
      mode: res.mode,
      test: res.test,
      answers: res.answers,
      marked: res.marked,
    });
  };

  const handleViewAttempt = async (attemptId: string) => {
    const res = await api.getAttempt(attemptId);
    if ((res as unknown as { status?: string }).status === "in_progress") {
      const inProg = res as unknown as {
        attempt_id: string;
        mode: "exam" | "practice";
        test: TestSummary & { questions: QuestionItem[] };
        answers: Record<string, number>;
        marked: string[];
      };
      setActiveSession({
        attemptId: inProg.attempt_id,
        mode: inProg.mode,
        test: inProg.test,
        answers: inProg.answers,
        marked: inProg.marked,
      });
    } else {
      setActiveResult(res);
    }
  };

  const handleLogout = async () => {
    await api.logout();
    try {
      localStorage.removeItem(BOOT_CACHE_KEY);
    } catch {
      // ignore
    }
    setUser(null);
    setUserStats(null);
    if (activeTab === "admin") setActiveTab("dashboard");
    void loadAll();
  };

  if (activeSession) {
    return (
      <ExamPlayer
        attemptId={activeSession.attemptId}
        mode={activeSession.mode}
        test={activeSession.test}
        initialAnswers={activeSession.answers}
        initialMarked={activeSession.marked}
        onSubmitted={(result) => {
          setActiveSession(null);
          setActiveResult(result);
          void loadAll();
        }}
        onExit={() => {
          setActiveSession(null);
          void loadAll();
        }}
      />
    );
  }

  const isAdmin = user?.role === "admin";

  return (
    <>
      <GlassLayout
        activeTab={activeTab}
        onTabChange={(tab) => {
          setActiveResult(null);
          setSelectedUpdateSlug(null);
          if (tab !== "exams") setExamFilterOverrideId(undefined);
          if (tab === "materials") setMaterialFilter({ type: "all", examCategory: "all" });
          setActiveTab(tab);
        }}
        user={user}
        dbEngine={dbEngine}
        userDbEngine={userDbEngine}
        darkMode={darkMode}
        onToggleTheme={() => setDarkMode((d) => !d)}
        onOpenAuth={() => {
          setProfileUserForModal(null);
          setForceOnboarding(false);
          setAuthOpen(true);
        }}
        onEditProfile={() => {
          if (!user) return;
          setProfileUserForModal(user);
          setForceOnboarding(false);
          setAuthOpen(true);
        }}
        onLogout={handleLogout}
        onOpenUpload={() => {
          setUploadExamId(undefined);
          setUploadOpen(true);
        }}
      >
        {activeResult ? (
          <ResultsView
            result={activeResult}
            onBack={() => setActiveResult(null)}
            onOpenLeaderboard={(tid) => {
              setActiveResult(null);
              setLeaderboardTestId(tid);
              setActiveTab("leaderboard");
            }}
          />
        ) : selectedUpdateSlug ? (
          <JobDetailPage
            idOrSlug={selectedUpdateSlug}
            exams={exams}
            tests={tests}
            onBack={() => setSelectedUpdateSlug(null)}
            onStartQuizForExam={(examId, matchedTestId) => {
              setSelectedUpdateSlug(null);
              if (matchedTestId) {
                void handleStartTest(matchedTestId, "exam");
              } else {
                setExamFilterOverrideId(examId);
                setActiveTab("exams");
              }
            }}
            onOpenPyqMaterials={(examCategory) => {
              setSelectedUpdateSlug(null);
              setMaterialFilter({ type: "PYQ", examCategory: examCategory || "all" });
              setActiveTab("materials");
            }}
          />
        ) : activeTab === "dashboard" ? (
          <Dashboard
            user={user}
            hasAdmin={hasAdmin}
            exams={exams}
            allTests={tests}
            portal={portal}
            counts={counts}
            myStats={userStats}
            recentAttempts={recentAttempts}
            onStartTest={handleStartTest}
            onViewAttempt={handleViewAttempt}
            onOpenUpdate={(slugOrId) => setSelectedUpdateSlug(slugOrId)}
            onNavigate={(tab) => setActiveTab(tab)}
            onOpenAuth={() => {
              setProfileUserForModal(null);
              setForceOnboarding(false);
              setAuthOpen(true);
            }}
            onEditProfile={() => {
              if (!user) return;
              setProfileUserForModal(user);
              setForceOnboarding(false);
              setAuthOpen(true);
            }}
            onOpenUpload={() => {
              setUploadExamId(undefined);
              setUploadOpen(true);
            }}
          />
        ) : activeTab === "jobs" ? (
          <UpdatesPortalPage mode="jobs" onOpenUpdate={(slugOrId) => setSelectedUpdateSlug(slugOrId)} />
        ) : activeTab === "admit_results" ? (
          <UpdatesPortalPage
            mode="admit_results"
            onOpenUpdate={(slugOrId) => setSelectedUpdateSlug(slugOrId)}
          />
        ) : activeTab === "materials" ? (
          <StudyMaterialPage
            exams={exams}
            initialType={materialFilter.type}
            initialExamCategory={materialFilter.examCategory}
          />
        ) : activeTab === "exams" ? (
          <ExamLibrary
            exams={exams}
            tests={tests}
            targetExamId={examFilterOverrideId || user?.target_exam_id}
            isAdmin={isAdmin}
            onRefresh={loadAll}
            onStartTest={handleStartTest}
            onOpenUpload={(exId) => {
              setUploadExamId(exId);
              setUploadOpen(true);
            }}
          />
        ) : activeTab === "leaderboard" ? (
          <LeaderboardPage
            user={user}
            exams={exams}
            tests={tests}
            initialTestId={leaderboardTestId}
            targetExamId={user?.target_exam_id}
            onOpenAuth={() => {
              setProfileUserForModal(null);
              setForceOnboarding(false);
              setAuthOpen(true);
            }}
          />
        ) : activeTab === "history" ? (
          <HistoryPage
            user={user}
            onViewAttempt={handleViewAttempt}
            onOpenAuth={() => {
              setProfileUserForModal(null);
              setForceOnboarding(false);
              setAuthOpen(true);
            }}
          />
        ) : activeTab === "vault" ? (
          <MistakeVault
            user={user}
            onOpenAuth={() => {
              setProfileUserForModal(null);
              setForceOnboarding(false);
              setAuthOpen(true);
            }}
          />
        ) : isAdmin ? (
          <AdminStudio
            currentUser={user}
            exams={exams}
            initialSection={adminSection}
            onRefreshGlobal={loadAll}
            onOpenUpload={() => {
              setUploadExamId(undefined);
              setUploadOpen(true);
            }}
          />
        ) : null}
      </GlassLayout>

      <AuthModal
        open={authOpen}
        exams={exams}
        profileUser={profileUserForModal}
        forceOnboarding={forceOnboarding}
        initialFbConfig={fbConfig}
        onClose={() => {
          setAuthOpen(false);
          setProfileUserForModal(null);
          setForceOnboarding(false);
        }}
        onSuccess={(u) => {
          setUser(u);
          void loadAll();
        }}
      />

      {isAdmin && (
        <UploadModal
          open={uploadOpen}
          exams={exams}
          defaultExamId={uploadExamId}
          onClose={() => setUploadOpen(false)}
          onUploaded={() => void loadAll()}
        />
      )}
    </>
  );
}

export default App;
