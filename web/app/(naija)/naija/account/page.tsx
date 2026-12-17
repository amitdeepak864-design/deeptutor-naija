"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { logout } from "@/lib/auth";
import { naijaApi, type Payment, type Profile } from "@/lib/naija/api";
import { dateTime } from "@/lib/naija/format";
import { useNaija } from "@/components/naija/NaijaContext";
import { Button, Card, Field, Loading, Notice, PageTitle, PlanBadge, UpgradeCard, inputClass } from "@/components/naija/ui";

export default function AccountPage() {
  const router = useRouter();
  const { me, refresh } = useNaija();
  const [form, setForm] = useState<Partial<Profile>>({});
  const [subjectsText, setSubjectsText] = useState("");
  const [payments, setPayments] = useState<Payment[]>([]);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!me) return;
    setForm(me.profile);
    setSubjectsText((me.profile.subjects || []).join(", "));
    naijaApi.payments().then(setPayments).catch(() => {});
  }, [me]);

  if (!me) return <Loading />;
  const set = (k: keyof Profile, v: string) => setForm((f) => ({ ...f, [k]: v }));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      await naijaApi.updateProfile({
        full_name: form.full_name, email: form.email, phone: form.phone, exam_category: form.exam_category,
        exam_date: form.exam_date, target_course: form.target_course, guardian_name: form.guardian_name,
        guardian_email: form.guardian_email, guardian_phone: form.guardian_phone,
        subjects: subjectsText.split(",").map((s) => s.trim()).filter(Boolean),
      });
      await refresh();
      setMsg({ tone: "success", text: "Profile saved." });
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof Error ? err.message : "Could not save." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <PageTitle title="My account" subtitle={`Signed in as ${me.username}`} action={<PlanBadge plan={me.plan} />} />
      <UpgradeCard />

      <Card>
        <h2 className="mb-3 font-semibold">Profile</h2>
        <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name"><input className={inputClass} value={form.full_name ?? ""} onChange={(e) => set("full_name", e.target.value)} /></Field>
          <Field label="Email"><input className={inputClass} type="email" value={form.email ?? ""} onChange={(e) => set("email", e.target.value)} /></Field>
          <Field label="Phone"><input className={inputClass} type="tel" value={form.phone ?? ""} onChange={(e) => set("phone", e.target.value)} /></Field>
          <Field label="Exam">
            <select className={inputClass} value={form.exam_category ?? "JAMB"} onChange={(e) => set("exam_category", e.target.value)}>
              <option value="JAMB">JAMB UTME</option><option value="WAEC">WAEC WASSCE</option><option value="NECO">NECO SSCE</option>
              <option value="POST_UTME">Post-UTME</option><option value="OTHER">Other</option>
            </select>
          </Field>
          <Field label="Exam date"><input className={inputClass} type="date" value={form.exam_date ?? ""} onChange={(e) => set("exam_date", e.target.value)} /></Field>
          <Field label="Course you want to study"><input className={inputClass} value={form.target_course ?? ""} onChange={(e) => set("target_course", e.target.value)} /></Field>
          <div className="sm:col-span-2">
            <Field label="Subjects" hint="Separate with commas, e.g. English Language, Mathematics, Physics, Chemistry">
              <input className={inputClass} value={subjectsText} onChange={(e) => setSubjectsText(e.target.value)} />
            </Field>
          </div>
          <Field label="Parent/guardian name"><input className={inputClass} value={form.guardian_name ?? ""} onChange={(e) => set("guardian_name", e.target.value)} /></Field>
          <Field label="Parent/guardian phone or email">
            <input className={inputClass} value={form.guardian_phone || form.guardian_email || ""} onChange={(e) =>
              e.target.value.includes("@") ? setForm((f) => ({ ...f, guardian_email: e.target.value, guardian_phone: "" })) : setForm((f) => ({ ...f, guardian_phone: e.target.value, guardian_email: "" }))} />
          </Field>
          <div className="sm:col-span-2 space-y-3">
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
            <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Save profile"}</Button>
          </div>
        </form>
      </Card>

      <Card>
        <h2 className="mb-2 font-semibold">Payments and receipts</h2>
        {payments.length === 0 ? (
          <p className="text-sm text-[var(--muted-foreground)]">No payments yet.</p>
        ) : (
          <ul className="divide-y divide-[var(--border)] text-sm">
            {payments.map((p) => (
              <li key={p.reference} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <span>
                  {p.amount_display} · <span className="capitalize">{p.status}</span>
                  <span className="block text-xs text-[var(--muted-foreground)]">{p.reference} · {dateTime(p.created_at)}</span>
                </span>
                {p.status === "success" ? (
                  <a className="underline" href={naijaApi.receiptUrl(p.reference)} target="_blank" rel="noopener">Receipt {p.receipt_number}</a>
                ) : p.status === "pending" ? (
                  <Link className="underline" href={`/naija/payment?reference=${encodeURIComponent(p.reference)}`}>Check status</Link>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="flex flex-wrap gap-2">
        <Link href="/profile" className="inline-flex min-h-11 items-center rounded-xl border border-[var(--border)] px-4 text-sm">Change password / photo</Link>
        <Link href="/naija/terms" className="inline-flex min-h-11 items-center rounded-xl border border-[var(--border)] px-4 text-sm">Terms &amp; privacy</Link>
        <Button variant="outline" onClick={async () => { await logout(); router.replace("/login"); }}>Sign out</Button>
      </Card>
    </div>
  );
}
