"use client";

import { useState } from "react";
import Link from "next/link";
import { naijaApi } from "@/lib/naija/api";
import { naira } from "@/lib/naija/format";
import { useNaija } from "@/components/naija/NaijaContext";
import { Button, Card, Field, Loading, NAIJA_GREEN, Notice, PageTitle, inputClass } from "@/components/naija/ui";

const BENEFITS = [
  "Every subject and topic in the CBT bank",
  "Full-length timed mocks (up to 180 questions)",
  "All lessons and study guides",
  "Many more AI tutor questions every day (fair use)",
  "Theory marking, study plans and admission guidance",
  "Works on every device — just sign in",
];

export default function UpgradePage() {
  const { me, config, loading } = useNaija();
  const [email, setEmail] = useState("");
  const [paidBy, setPaidBy] = useState<"student" | "guardian">("student");
  const [guardian, setGuardian] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (loading || !me) return <Loading />;
  const price = naira(config?.premium_price_kobo ?? 150000);

  if (me.plan !== "demo") {
    return (
      <Card>
        <h1 className="text-xl font-semibold">You already have Premium 🎉</h1>
        <p className="mt-1 text-sm text-[var(--muted-foreground)]">It is attached to your account, so it works on every device.</p>
        <Link href="/naija/account" className="mt-3 inline-block text-sm underline">View receipts</Link>
      </Card>
    );
  }
  if (!me.purchase_allowed) {
    return (
      <Card>
        <h1 className="text-xl font-semibold">Premium</h1>
        <p className="mt-2 text-sm text-[var(--muted-foreground)]">
          Premium cannot be bought inside this app. If your account already has Premium, it is active here automatically.
        </p>
      </Card>
    );
  }

  async function pay(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await naijaApi.checkout({ email, paid_by: paidBy, guardian_name: paidBy === "guardian" ? guardian : "" });
      // Paystack's hosted checkout. Premium is granted only after our server verifies the payment.
      window.location.assign(res.authorization_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the payment.");
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-xl space-y-4">
      <PageTitle title="Upgrade to Premium" subtitle="One payment. No subscription. Yours for as long as NaijaTutor AI runs." />
      <Card>
        <p className="text-4xl font-bold" style={{ color: NAIJA_GREEN }}>{price}</p>
        <p className="text-sm text-[var(--muted-foreground)]">one-time · lifetime access on your account</p>
        <ul className="mt-4 space-y-2 text-sm">
          {BENEFITS.map((b) => <li key={b} className="flex gap-2"><span style={{ color: NAIJA_GREEN }}>✓</span>{b}</li>)}
        </ul>
        <p className="mt-3 text-xs text-[var(--muted-foreground)]">
          &ldquo;Lifetime&rdquo; means for as long as the service operates, with fair-use limits. See the{" "}
          <Link href="/naija/terms" className="underline">terms</Link>.
        </p>
      </Card>
      {!config?.payments_configured && <Notice tone="warning">Online payment is not set up on this server yet. Please contact the administrator.</Notice>}
      <Card>
        <form onSubmit={pay} className="space-y-4">
          <fieldset>
            <legend className="mb-1.5 text-sm font-medium">Who is paying?</legend>
            <div className="grid grid-cols-2 gap-2">
              {(["student", "guardian"] as const).map((v) => (
                <button type="button" key={v} onClick={() => setPaidBy(v)} aria-pressed={paidBy === v}
                  className={`min-h-12 rounded-xl border text-sm font-semibold ${paidBy === v ? "border-transparent text-white" : "border-[var(--border)]"}`}
                  style={paidBy === v ? { background: NAIJA_GREEN } : undefined}>
                  {v === "student" ? "I am paying" : "Parent / guardian"}
                </button>
              ))}
            </div>
          </fieldset>
          {paidBy === "guardian" && (
            <Field label="Parent/guardian name">
              <input className={inputClass} required value={guardian} onChange={(e) => setGuardian(e.target.value)} />
            </Field>
          )}
          <Field label={paidBy === "guardian" ? "Parent/guardian email (for the Paystack receipt)" : "Email for the Paystack receipt"}>
            <input className={inputClass} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
          </Field>
          {error && <Notice tone="error">{error}</Notice>}
          <Button type="submit" disabled={busy || !config?.payments_configured} className="w-full">
            {busy ? "Opening Paystack…" : `Pay ${price} with Paystack`}
          </Button>
          <p className="text-center text-xs text-[var(--muted-foreground)]">
            Card, bank transfer or USSD through Paystack. We never see or store your card details.
          </p>
        </form>
      </Card>
    </div>
  );
}
