/**
 * Typed client for /api/naijatutor. Every call carries the device/platform
 * hints; the server decides plan, quotas and permissions.
 */
import { apiFetch } from "@/shared/api/client";
import { setPendingPrompt } from "@/lib/pending-prompt";
import { naijaHeaders } from "./device";

export class NaijaApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
  /** 402 means "this needs Premium". */
  get needsUpgrade(): boolean {
    return this.status === 402;
  }
}

async function request<T>(path: string, init: RequestInit & { public?: boolean } = {}): Promise<T> {
  const { public: isPublic, ...rest } = init;
  const headers: Record<string, string> = { ...naijaHeaders(), ...(rest.headers as Record<string, string>) };
  if (rest.body && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
  let resp: Response;
  try {
    resp = await apiFetch(`/api/naijatutor${path}`, { ...rest, headers, skipAuthRedirect: isPublic });
  } catch {
    throw new NaijaApiError("You seem to be offline. Check your connection and try again.", 0);
  }
  const text = await resp.text();
  let body: unknown = undefined;
  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    body = text;
  }
  if (!resp.ok) {
    let message = resp.statusText || "Request failed";
    if (body && typeof body === "object") {
      const detail = (body as { detail?: unknown }).detail;
      if (typeof detail === "string") message = detail;
      else if (Array.isArray(detail) && detail[0] && typeof detail[0] === "object") {
        const first = detail[0] as { msg?: string; loc?: unknown[] };
        const field = Array.isArray(first.loc) ? String(first.loc[first.loc.length - 1]) : "";
        message = `${field ? `${field}: ` : ""}${first.msg ?? "Invalid input"}`;
      }
    }
    throw new NaijaApiError(message, resp.status);
  }
  return body as T;
}

const json = (value: unknown) => JSON.stringify(value);

// ── types ────────────────────────────────────────────────────────────────

export interface UsageEntry {
  used_today: number;
  daily_limit: number | null;
  remaining_today: number | null;
  used_total?: number;
  total_limit?: number;
  remaining_total?: number;
}

export interface UsageStatus {
  plan: "demo" | "premium" | "admin";
  resets_at: string;
  usage: { ai_question: UsageEntry; cbt_question: UsageEntry };
}

export interface Profile {
  user_id: string;
  username: string;
  full_name: string;
  email: string;
  phone: string;
  exam_category: string;
  subjects: string[];
  exam_date: string;
  target_course: string;
  guardian_name: string;
  guardian_email: string;
  guardian_phone: string;
  avatar?: string;
}

export interface Me {
  user_id: string;
  username: string;
  is_admin: boolean;
  plan: UsageStatus["plan"];
  usage: UsageStatus;
  purchase_allowed: boolean;
  profile: Profile;
}

export interface PublicConfig {
  product: string;
  enabled: boolean;
  premium_price_kobo: number;
  currency: string;
  payments_configured: boolean;
  purchase_allowed: boolean;
  signup_open: boolean;
  demo: Record<string, number>;
  features: Record<string, boolean>;
  exams: Record<string, string>;
}

export interface Payment {
  reference: string;
  status: "pending" | "success" | "failed" | "abandoned";
  amount_kobo: number;
  amount_display: string;
  currency: string;
  paid_by: string;
  payer_email: string;
  channel: string | null;
  paid_at: string | null;
  receipt_number: string | null;
  created_at: string;
  message: string;
}

export interface ExamEvent {
  id: number;
  exam: string;
  title: string;
  starts_on: string | null;
  ends_on: string | null;
  details: string;
  source_url: string;
  confirmed: boolean;
}

export interface CatalogSubject {
  name: string;
  total: number;
  available: number;
  locked: boolean;
  topics: { name: string; total: number; available: number }[];
  years: number[];
}

export interface Catalog {
  plan: "demo" | "premium";
  exams: { code: string; name: string; subjects: CatalogSubject[] }[];
  modes: string[];
  max_questions_per_attempt: number;
  seconds_per_question: number;
}

export interface CbtQuestion {
  id: number;
  number: number;
  subject: string;
  topic: string;
  year: number | null;
  stem: string;
  image_url: string;
  options: Record<string, string>;
  answer?: string;
  explanation?: string;
}

export interface CbtResult {
  correct: number;
  total: number;
  wrong: number;
  percent: number;
  scaled_score: number;
  scaled_out_of: number;
  auto_submitted: boolean;
  submitted_at: string;
  subjects: Record<string, { total: number; correct: number; answered: number; percent: number; scaled_100: number }>;
  weak_topics: { subject: string; topic: string; total: number; correct: number }[];
}

export interface CbtAttempt {
  id: string;
  exam: string;
  exam_name: string;
  mode: "practice" | "exam";
  status: "in_progress" | "submitted";
  subjects: string[];
  topic: string;
  year: number | null;
  started_at: string;
  deadline_at: string;
  server_time: string;
  remaining_seconds: number;
  total: number;
  answers: Record<string, string>;
  flags: number[];
  checked: number[];
  current_index: number;
  questions: CbtQuestion[];
  result: CbtResult | null;
}

export interface CbtHistoryItem {
  id: string;
  exam: string;
  exam_name: string;
  mode: string;
  status: string;
  subjects: string[];
  total: number;
  correct: number | null;
  score_percent: number | null;
  scaled_score: number | null;
  started_at: string;
  submitted_at: string | null;
}

export interface Lesson {
  id: number;
  subject: string;
  topic: string;
  title: string;
  exam: string;
  is_demo: boolean;
  locked?: boolean;
  viewed?: boolean;
  body?: string;
}

// ── public ───────────────────────────────────────────────────────────────

export const naijaApi = {
  config: () => request<PublicConfig>("/public/config", { public: true }),
  terms: () => request<{ version: string; terms: string; privacy: string }>("/public/terms", { public: true }),
  calendar: () => request<ExamEvent[]>("/public/exam-calendar", { public: true }),
  signup: (body: Record<string, unknown>) =>
    request<{ ok: boolean; user_id: string; username: string; model_ready: boolean }>("/public/signup", {
      method: "POST",
      body: json(body),
      public: true,
    }),

  // student
  me: () => request<Me>("/me"),
  dashboard: () => request<Record<string, any>>("/dashboard"),
  updateProfile: (body: Partial<Profile>) => request<Profile>("/profile", { method: "PUT", body: json(body) }),
  studyPlan: () => request<Record<string, any>>("/study-plan"),
  performance: () => request<Record<string, any>>("/performance"),

  checkout: (body: { email: string; paid_by: "student" | "guardian"; guardian_name?: string }) =>
    request<{ reference: string; authorization_url: string; reused: boolean }>("/payments/checkout", {
      method: "POST",
      body: json(body),
    }),
  verifyPayment: (reference: string) => request<Payment>(`/payments/verify/${encodeURIComponent(reference)}`),
  payments: () => request<Payment[]>("/payments"),
  receiptUrl: (reference: string) => `/api/naijatutor/payments/${encodeURIComponent(reference)}/receipt`,

  catalog: () => request<Catalog>("/cbt/catalog"),
  startCbt: (body: {
    exam: string;
    subjects: string[];
    mode: string;
    count: number;
    topic?: string;
    year?: number | null;
    duration_minutes?: number | null;
  }) => request<CbtAttempt>("/cbt/attempts", { method: "POST", body: json(body) }),
  cbtHistory: () => request<CbtHistoryItem[]>("/cbt/attempts"),
  attempt: (id: string) => request<CbtAttempt>(`/cbt/attempts/${encodeURIComponent(id)}`),
  saveAttempt: (id: string, body: { answers?: Record<string, string | null>; flags?: number[]; current_index?: number }) =>
    request<{ saved: boolean; answers: Record<string, string>; flags: number[]; current_index: number; saved_at: string }>(
      `/cbt/attempts/${encodeURIComponent(id)}`,
      { method: "PATCH", body: json(body) },
    ),
  checkAnswer: (id: string, questionId: number) =>
    request<{ question_id: number; your_answer: string; answer: string; correct: boolean; explanation: string }>(
      `/cbt/attempts/${encodeURIComponent(id)}/check/${questionId}`,
      { method: "POST" },
    ),
  submitAttempt: (id: string) => request<CbtAttempt>(`/cbt/attempts/${encodeURIComponent(id)}/submit`, { method: "POST" }),
  setSaved: (questionId: number, saved: boolean) =>
    request<{ saved: boolean }>(`/cbt/saved/${questionId}`, { method: "PUT", body: json({ saved }) }),
  savedQuestions: () => request<CbtQuestion[]>("/cbt/saved"),

  lessons: (subject = "") => request<Lesson[]>(`/lessons${subject ? `?subject=${encodeURIComponent(subject)}` : ""}`),
  lesson: (id: number) => request<Lesson>(`/lessons/${id}`),

  // admin
  admin: {
    overview: () => request<Record<string, any>>("/admin/overview"),
    students: (q = "", plan = "", page = 1) =>
      request<{ items: Record<string, any>[]; total: number; page: number }>(
        `/admin/students?q=${encodeURIComponent(q)}&plan=${plan}&page=${page}`,
      ),
    student: (id: string) => request<Record<string, any>>(`/admin/students/${encodeURIComponent(id)}`),
    setPremium: (id: string, active: boolean, reason: string) =>
      request<Record<string, any>>(`/admin/students/${encodeURIComponent(id)}/premium`, {
        method: "POST",
        body: json({ active, reason }),
      }),
    payments: (status = "", q = "", page = 1) =>
      request<{ items: Record<string, any>[]; total: number; page: number }>(
        `/admin/payments?status=${status}&q=${encodeURIComponent(q)}&page=${page}`,
      ),
    reverify: (reference: string) =>
      request<Payment>(`/admin/payments/${encodeURIComponent(reference)}/reverify`, { method: "POST" }),
    settings: () => request<{ settings: Record<string, any>; payments_configured: boolean; premium_price_kobo: number; enabled: boolean }>("/admin/settings"),
    saveSettings: (patch: Record<string, any>) =>
      request<{ settings: Record<string, any> }>("/admin/settings", { method: "PUT", body: json(patch) }),
    questions: (params: Record<string, string | number>) =>
      request<{ items: Record<string, any>[]; total: number; page: number }>(
        `/admin/questions?${new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)]))}`,
      ),
    saveQuestion: (body: Record<string, any>, id?: number) =>
      request<Record<string, any>>(id ? `/admin/questions/${id}` : "/admin/questions", {
        method: id ? "PUT" : "POST",
        body: json(body),
      }),
    deleteQuestion: (id: number) => request<Record<string, any>>(`/admin/questions/${id}`, { method: "DELETE" }),
    importQuestions: (body: { format: "json" | "csv"; content: string; dry_run: boolean }) =>
      request<{ imported: number; valid: number; errors: { row: number; error: string }[]; dry_run: boolean }>(
        "/admin/questions/import",
        { method: "POST", body: json(body) },
      ),
    saveLesson: (body: Record<string, any>, id?: number) =>
      request<Record<string, any>>(id ? `/admin/lessons/${id}` : "/admin/lessons", {
        method: id ? "PUT" : "POST",
        body: json(body),
      }),
    saveEvent: (body: Record<string, any>, id?: number) =>
      request<Record<string, any>>(id ? `/admin/exam-events/${id}` : "/admin/exam-events", {
        method: id ? "PUT" : "POST",
        body: json(body),
      }),
    deleteEvent: (id: number) => request<{ ok: boolean }>(`/admin/exam-events/${id}`, { method: "DELETE" }),
    audit: () => request<Record<string, any>[]>("/admin/audit"),
    aiUsage: () => request<Record<string, any>>("/admin/ai-usage"),
  },
};

/**
 * Open the AI tutor with a prepared question in the composer. The student
 * reads it and presses send; the server counts the question when it is sent.
 */
export function askTutor(prompt: string, navigate: (href: string) => void): void {
  setPendingPrompt(prompt.slice(0, 3000));
  navigate("/chat");
}
