export interface User {
  id: string;
  username: string;
  display_name: string;
  role: "admin" | "member" | string;
  avatar_color: string;
  email?: string | null;
  target_exam_id?: string | null;
  target_exam_name?: string;
  needs_onboarding?: boolean;
  warnings_count?: number;
  last_warning_reason?: string;
  is_banned?: boolean;
  ban_reason?: string;
  created_at: string;
}

export interface UserStats {
  completed_tests: number;
  total_attempts?: number;
  avg_accuracy: number;
  total_score: number;
  total_correct: number;
  bookmarks: number;
}

export interface ExamTopic {
  id: string;
  name: string;
  slug: string;
  parent_id?: string | null;
  full_path?: string;
  depth?: number;
  subfolder_count?: number;
  direct_test_count?: number;
  descendant_ids?: string[];
  description: string;
  icon: string;
  accent_color: string;
  source: string;
  test_count?: number;
  total_questions?: number;
  created_at: string;
  updated_at: string;
}

export interface TestSummary {
  id: string;
  exam_id: string;
  exam_name: string;
  exam_color: string;
  title: string;
  description: string;
  difficulty?: string;
  duration_minutes: number;
  positive_marks: number;
  negative_marks: number;
  question_count: number;
  sections: { name: string }[];
  file_name?: string | null;
  total_attempts?: number;
  my_stats?: {
    best_score: number;
    best_accuracy: number;
    my_attempts: number;
  } | null;
  created_at: string;
  updated_at: string;
}

export interface QuestionItem {
  id: string;
  section: string;
  question: string;
  question_hi?: string;
  options: string[];
  options_hi?: string[];
  correct_index?: number;
  explanation?: string;
  explanation_hi?: string;
  image?: string | null;
  marks: number;
  negative_marks: number;
  tag?: string;
  selected_index?: number | null;
  status?: "correct" | "wrong" | "skipped";
  time_spent?: number;
}

export interface AttemptResult {
  attempt_id: string;
  test_id: string;
  test_title: string;
  exam_name: string;
  mode: "exam" | "practice";
  score: number;
  max_score: number;
  correct_count: number;
  wrong_count: number;
  skipped_count: number;
  accuracy: number;
  time_taken_seconds: number;
  rank?: number;
  total_participants?: number;
  sections?: {
    section: string;
    correct: number;
    wrong: number;
    skipped: number;
    score: number;
    max_score: number;
  }[];
  review: QuestionItem[];
}

export interface AttemptHistoryItem {
  id: string;
  test_id: string;
  test_title: string;
  exam_name: string;
  exam_color: string;
  mode: "exam" | "practice";
  status: "in_progress" | "completed";
  score: number;
  max_score: number;
  accuracy: number;
  correct_count: number;
  wrong_count: number;
  time_taken_seconds: number;
  started_at: string;
  completed_at?: string | null;
  attempt_number?: number;
}

export interface LeaderboardEntry {
  rank: number;
  user_id: string;
  username: string;
  display_name: string;
  avatar_color: string;
  score: number;
  max_score: number;
  accuracy: number;
  time_taken_seconds: number;
  attempts_count: number;
  last_attempt_at: string;
  is_me: boolean;
}

export interface BookmarkItem {
  id: string;
  test_id: string;
  test_title: string;
  exam_name: string;
  question_id: string;
  is_mistake: boolean;
  note: string;
  question: QuestionItem;
}

export interface AdminDbStatus {
  engine: "turso" | "sqlite";
  connected: boolean;
  latency_ms?: number;
  url_host?: string;
  error?: string;
  counts?: {
    exams: number;
    tests: number;
    users: number;
  };
  test_db?: {
    engine: "turso" | "sqlite";
    connected: boolean;
    latency_ms?: number;
    url_host?: string;
    error?: string;
  };
  user_db?: {
    configured: boolean;
    connected: boolean;
    engine: "mongodb" | "firestore" | "turso" | "sqlite";
    latency_ms?: number;
    host?: string;
    db_name?: string;
    error?: string;
  };
  firebase?: {
    configured: boolean;
    auth_ready: boolean;
    connected: boolean;
    engine?: string;
    latency_ms?: number;
    project_id?: string | null;
    error?: string;
  };
}

export interface AdminUserItem {
  id: string;
  username: string;
  display_name: string;
  email?: string | null;
  role: "admin" | "member";
  avatar_color: string;
  target_exam_id?: string | null;
  target_exam_name?: string;
  warnings_count?: number;
  last_warning_reason?: string;
  is_banned?: boolean;
  ban_reason?: string;
  created_at: string;
  completed_tests: number;
  total_attempts?: number;
  avg_accuracy?: number;
  total_score?: number;
}

export interface AdminUserDetail {
  user: AdminUserItem;
  stats: UserStats;
  recent_attempts: AttemptHistoryItem[];
}

export type UpdateCategory = "latest_job" | "admit_card" | "result" | "answer_key";

export interface UpdateVacancyRow {
  post_name: string;
  total_posts: string;
  qualification: string;
}

export interface UpdateItem {
  id: string;
  slug: string;
  title: string;
  category: UpdateCategory;
  state_or_board: string;
  qualification: string[];
  short_info: string;
  important_dates: {
    apply_start?: string;
    last_date?: string;
    fee_last_date?: string;
    exam_date?: string;
    declared_date?: string;
  };
  application_fee: {
    general_obc?: string;
    sc_st_female?: string;
    note?: string;
  };
  age_limit: string;
  total_posts: string;
  vacancies: UpdateVacancyRow[];
  links: {
    apply_online?: string;
    notification_pdf?: string;
    official_website?: string;
  };
  linked_quiz_category: string;
  syllabus_summary?: string;
  is_featured_ticker: boolean;
  source_url?: string;
  status: "published" | "draft";
  created_at: string;
  updated_at: string;
}

export interface PortalTickerItem {
  id: string;
  slug: string;
  title: string;
  category: UpdateCategory;
  state_or_board: string;
}

export interface StudyMaterialItem {
  id: string;
  slug: string;
  title: string;
  exam_category: string;
  type: "Notes" | "PYQ" | "Current_Affairs";
  language: string;
  pdf_url: string;
  description: string;
  status: "published" | "draft";
  created_at: string;
  updated_at: string;
}

export interface PortalSummary {
  ticker: PortalTickerItem[];
  latest_jobs: UpdateItem[];
  admit_cards: UpdateItem[];
  results_and_keys: UpdateItem[];
  recent_materials: StudyMaterialItem[];
  counts: {
    active_jobs: number;
    admit_cards: number;
    results: number;
    study_materials: number;
  };
}

export interface AutoFetchConfig {
  enabled: boolean;
  interval_minutes: number;
  feeds: string[];
  gemini_configured: boolean;
  gemini_model: string;
  whatsapp_provider: "none" | "callmebot" | "meta_cloud" | "webhook";
  whatsapp_phone_masked: string;
  whatsapp_configured: boolean;
  last_run_at: string;
  last_run_summary: string;
}
