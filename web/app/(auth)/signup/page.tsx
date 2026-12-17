"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { login } from "@/lib/auth";
import { naijaApi, type PublicConfig } from "@/lib/naija/api";
import { naira } from "@/lib/naija/format";
import { Button, Field, NAIJA_GREEN, Notice, inputClass } from "@/components/naija/ui";

const SUBJECTS = [
  "English Language", "Mathematics", "Physics", "Chemistry", "Biology", "Economics", "Government",
  "Literature in English", "Geography", "Commerce", "Financial Accounting", "CRS", "IRS",
  "Agricultural Science", "Civic Education", "Further Mathematics",
];

export default function SignupPage() {
  const router = useRouter();
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [form, setForm] = useState({
    full_name: "", username: "", password: "", email: "", phone: "", exam_category: "JAMB",
    exam_date: "", under_16: false, guardian_name: "", guardian_email: "", guardian_phone: "", accept_terms: false,
  });
  const [subjects, setSubjects] = useState<string[]>(["English Language"]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    naijaApi.config().then(setConfig).catch(() => {});
  }, []);

  const set = (k: keyof typeof form, v: string | boolean) => setForm((f) => ({ ...f, [k]: v }));
  const toggleSubject = (s: string) =>
    setSubjects((cur) => (cur.includes(s) ? cur.filter((x) => x !== s) : cur.length >= 9 ? cur : [...cur, s]));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await naijaApi.signup({ ...form, subjects, exam_date: form.exam_date || "" });
      const res = await login(form.username, form.password);
      router.replace(res.ok ? "/naija" : "/login?registered=1");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create your account.");
      setBusy(false);
    }
  }

  return (
    <div className="w-full max-w-lg px-4 py-8">
      <div className="mb-6 text-center">
        <h1 className="text-2xl font-semibold">
          NaijaTutor <span style={{ color: NAIJA_GREEN }}>AI</span>
        </h1>
        <p className="mt-1 text-sm text-[var(--muted-foreground)]">
          Create a free account for JAMB, WAEC, NECO and Post-UTME practice.
          {config && ` Upgrade later for ${naira(config.premium_price_kobo)}, once.`}
        </p>
      </div>
      {config && !config.signup_open && <Notice tone="warning">New sign-ups are closed at the moment.</Notice>}
      <form onSubmit={submit} className="space-y-4 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5 shadow-sm">
        <Field label="Full name">
          <input className={inputClass} required minLength={2} value={form.full_name} onChange={(e) => set("full_name", e.target.value)} autoComplete="name" />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Username" hint="Letters, numbers, . _ -">
            <input className={inputClass} required minLength={3} maxLength={40} pattern="[A-Za-z0-9_.\-]{3,40}" value={form.username} onChange={(e) => set("username", e.target.value)} autoComplete="username" />
          </Field>
          <Field label="Password" hint="At least 8 characters">
            <input className={inputClass} type="password" required minLength={8} value={form.password} onChange={(e) => set("password", e.target.value)} autoComplete="new-password" />
          </Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Email (optional)">
            <input className={inputClass} type="email" value={form.email} onChange={(e) => set("email", e.target.value)} autoComplete="email" />
          </Field>
          <Field label="Phone (optional)">
            <input className={inputClass} type="tel" value={form.phone} onChange={(e) => set("phone", e.target.value)} autoComplete="tel" />
          </Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Exam">
            <select className={inputClass} value={form.exam_category} onChange={(e) => set("exam_category", e.target.value)}>
              <option value="JAMB">JAMB UTME</option>
              <option value="WAEC">WAEC WASSCE</option>
              <option value="NECO">NECO SSCE</option>
              <option value="POST_UTME">Post-UTME</option>
              <option value="OTHER">Other</option>
            </select>
          </Field>
          <Field label="Exam date (optional)">
            <input className={inputClass} type="date" value={form.exam_date} onChange={(e) => set("exam_date", e.target.value)} />
          </Field>
        </div>
        <fieldset>
          <legend className="mb-1.5 text-sm font-medium">Subjects</legend>
          <div className="flex flex-wrap gap-2">
            {SUBJECTS.map((s) => (
              <button
                type="button"
                key={s}
                onClick={() => toggleSubject(s)}
                aria-pressed={subjects.includes(s)}
                className={`min-h-9 rounded-full border px-3 text-sm ${subjects.includes(s) ? "border-transparent text-white" : "border-[var(--border)]"}`}
                style={subjects.includes(s) ? { background: NAIJA_GREEN } : undefined}
              >
                {s}
              </button>
            ))}
          </div>
        </fieldset>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" className="h-5 w-5" checked={form.under_16} onChange={(e) => set("under_16", e.target.checked)} />
          I am under 16 (a parent or guardian must be involved)
        </label>
        {form.under_16 && (
          <div className="space-y-3 rounded-xl bg-[var(--muted)] p-3">
            <Field label="Parent/guardian name">
              <input className={inputClass} required value={form.guardian_name} onChange={(e) => set("guardian_name", e.target.value)} />
            </Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Guardian email">
                <input className={inputClass} type="email" value={form.guardian_email} onChange={(e) => set("guardian_email", e.target.value)} />
              </Field>
              <Field label="Guardian phone">
                <input className={inputClass} type="tel" value={form.guardian_phone} onChange={(e) => set("guardian_phone", e.target.value)} />
              </Field>
            </div>
          </div>
        )}
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-0.5 h-5 w-5" required checked={form.accept_terms} onChange={(e) => set("accept_terms", e.target.checked)} />
          <span>
            I agree to the <Link href="/naija/terms" target="_blank" className="underline">Terms of Service and Privacy Notice</Link>.
          </span>
        </label>
        {error && <Notice tone="error">{error}</Notice>}
        <Button type="submit" disabled={busy || (config ? !config.signup_open : false)} className="w-full">
          {busy ? "Creating account…" : "Create free account"}
        </Button>
        <p className="text-center text-sm text-[var(--muted-foreground)]">
          Already have an account? <Link href="/login?next=/naija" className="underline">Sign in</Link>
        </p>
      </form>
    </div>
  );
}
