"use client";

import Link from "next/link";
import dynamic from "next/dynamic";
import { naira } from "@/lib/naija/format";
import type { UsageEntry } from "@/lib/naija/api";
import { useNaija } from "./NaijaContext";

/** Nigerian green used for NaijaTutor accents. */
export const NAIJA_GREEN = "#0b7a3e";

const RichMarkdownRenderer = dynamic(() => import("@/components/common/RichMarkdownRenderer"), {
  ssr: false,
  loading: () => null,
});

/** Markdown with maths (KaTeX). Raw HTML stays disabled. */
export function MathText({ text, className = "" }: { text: string; className?: string }) {
  return <RichMarkdownRenderer content={text || ""} enableMath className={className} />;
}

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4 sm:p-5 shadow-sm ${className}`}>
      {children}
    </section>
  );
}

export function PageTitle({ title, subtitle, action }: { title: string; subtitle?: string; action?: React.ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl sm:text-2xl font-semibold text-[var(--foreground)]">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-[var(--muted-foreground)]">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function Button({
  children,
  variant = "primary",
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" | "outline" }) {
  const styles = {
    primary: "text-white",
    ghost: "bg-transparent text-[var(--foreground)] hover:bg-[var(--muted)]",
    outline: "border border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] hover:bg-[var(--muted)]",
    danger: "bg-[var(--destructive)] text-white",
  }[variant];
  return (
    <button
      {...props}
      style={variant === "primary" ? { background: NAIJA_GREEN, ...props.style } : props.style}
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
    >
      {children}
    </button>
  );
}

export function LinkButton({ href, children, variant = "primary", className = "" }: {
  href: string;
  children: React.ReactNode;
  variant?: "primary" | "outline";
  className?: string;
}) {
  return (
    <Link
      href={href}
      style={variant === "primary" ? { background: NAIJA_GREEN } : undefined}
      className={`inline-flex min-h-11 items-center justify-center rounded-xl px-4 py-2.5 text-sm font-semibold ${
        variant === "primary"
          ? "text-white"
          : "border border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] hover:bg-[var(--muted)]"
      } ${className}`}
    >
      {children}
    </Link>
  );
}

export function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-[var(--foreground)]">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-[var(--muted-foreground)]">{hint}</span>}
    </label>
  );
}

export const inputClass =
  "w-full min-h-11 rounded-xl border border-[var(--border)] bg-[var(--background)] px-3.5 py-2.5 text-base sm:text-sm text-[var(--foreground)] focus:outline-none focus:ring-2 focus:ring-[#0b7a3e]";

export function Notice({ tone = "info", children }: { tone?: "info" | "success" | "warning" | "error"; children: React.ReactNode }) {
  const styles = {
    info: "border-[var(--info)]/30 bg-[var(--info-surface)] text-[var(--info-foreground)]",
    success: "border-[var(--success)]/30 bg-[var(--success-surface)] text-[var(--success-foreground)]",
    warning: "border-[var(--warning)]/30 bg-[var(--warning-surface)] text-[var(--warning-foreground)]",
    error: "border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-300",
  }[tone];
  return <div role={tone === "error" ? "alert" : "status"} className={`rounded-xl border px-4 py-3 text-sm ${styles}`}>{children}</div>;
}

export function PlanBadge({ plan }: { plan: string }) {
  const premium = plan === "premium" || plan === "admin";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
        premium ? "text-white" : "bg-[var(--muted)] text-[var(--muted-foreground)]"
      }`}
      style={premium ? { background: NAIJA_GREEN } : undefined}
    >
      {plan === "admin" ? "Admin" : premium ? "Premium" : "Free demo"}
    </span>
  );
}

export function Meter({ label, entry }: { label: string; entry: UsageEntry | undefined }) {
  if (!entry) return null;
  const limit = entry.daily_limit;
  const pct = limit ? Math.min(100, Math.round((100 * entry.used_today) / limit)) : 0;
  return (
    <div>
      <div className="flex items-baseline justify-between text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-[var(--muted-foreground)]">
          {limit === null ? "Unlimited" : `${entry.remaining_today} of ${limit} left today`}
        </span>
      </div>
      {limit !== null && (
        <div className="mt-1.5 h-2.5 overflow-hidden rounded-full bg-[var(--muted)]" aria-hidden>
          <div className="h-full rounded-full" style={{ width: `${pct}%`, background: pct >= 100 ? "var(--destructive)" : NAIJA_GREEN }} />
        </div>
      )}
      {entry.total_limit !== undefined && (
        <p className="mt-1 text-xs text-[var(--muted-foreground)]">
          Demo total: {entry.remaining_total} of {entry.total_limit} CBT questions left
        </p>
      )}
    </div>
  );
}

/** Upgrade prompt. Hidden inside the iOS app, where Premium cannot be bought. */
export function UpgradeCard({ reason }: { reason?: string }) {
  const { me, config } = useNaija();
  if (!me || me.plan !== "demo") return null;
  const price = naira(config?.premium_price_kobo ?? 150000);
  if (!me.purchase_allowed) {
    return (
      <Card>
        <p className="text-sm text-[var(--muted-foreground)]">
          {reason ? `${reason} ` : ""}Premium is available to accounts that have upgraded. Sign in on any device with the
          same account to use it.
        </p>
      </Card>
    );
  }
  return (
    <Card className="border-[#0b7a3e]/40">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="font-semibold">Unlock Premium — {price}, one time</p>
          <p className="text-sm text-[var(--muted-foreground)]">
            {reason ?? "Full CBT mocks, every subject and lesson, and many more AI questions a day."} No subscription.
          </p>
        </div>
        <LinkButton href="/naija/upgrade">Upgrade for {price}</LinkButton>
      </div>
    </Card>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <p className="py-10 text-center text-sm text-[var(--muted-foreground)]">{label}</p>;
}

export function ErrorBox({ error, onRetry }: { error: string; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <Notice tone="error">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>{error}</span>
        {onRetry && (
          <button className="font-semibold underline" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    </Notice>
  );
}
