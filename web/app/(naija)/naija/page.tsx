"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { naijaApi, type CbtHistoryItem, type ExamEvent } from "@/lib/naija/api";
import { dateTime, shortDate } from "@/lib/naija/format";
import { useNaija } from "@/components/naija/NaijaContext";
import { Card, ErrorBox, LinkButton, Loading, Meter, NAIJA_GREEN, PageTitle, UpgradeCard } from "@/components/naija/ui";

function daysUntil(date: string | null): number | null {
  if (!date) return null;
  const d = new Date(`${date}T00:00:00+01:00`).getTime();
  if (Number.isNaN(d)) return null;
  return Math.ceil((d - Date.now()) / 86_400_000);
}

export default function NaijaDashboard() {
  const { me, error: meError, refresh } = useNaija();
  const [dash, setDash] = useState<Record<string, any> | null>(null);
  const [events, setEvents] = useState<ExamEvent[]>([]);
  const [error, setError] = useState("");

  const load = () => {
    naijaApi.dashboard().then((d) => { setError(""); setDash(d); }).catch((e) => setError(e.message));
    naijaApi.calendar().then(setEvents).catch(() => {});
  };
  useEffect(load, []);

  if (meError) return <ErrorBox error={meError} onRetry={refresh} />;
  if (error) return <ErrorBox error={error} onRetry={load} />;
  if (!dash || !me) return <Loading />;

  const name = dash.profile.full_name || me.username;
  const countdown: number | null = dash.exam_countdown_days;
  const upcoming = events
    .map((e) => ({ ...e, days: daysUntil(e.starts_on) }))
    .filter((e) => e.days === null || e.days >= 0)
    .sort((a, b) => (a.days ?? 9999) - (b.days ?? 9999))
    .slice(0, 4);
  const recent: CbtHistoryItem[] = dash.cbt.recent ?? [];

  return (
    <div className="space-y-4">
      <PageTitle
        title={`Welcome, ${name.split(" ")[0]} 👋`}
        subtitle={`${dash.profile.exam_category || "JAMB"} · ${(dash.profile.subjects || []).join(", ") || "Add your subjects in Account"}`}
      />

      <div className="grid gap-4 md:grid-cols-3">
        <Card className="md:col-span-1">
          <p className="text-sm text-[var(--muted-foreground)]">Your exam</p>
          {countdown !== null ? (
            <p className="mt-1 text-3xl font-bold" style={{ color: NAIJA_GREEN }}>
              {countdown} <span className="text-base font-medium text-[var(--foreground)]">days left</span>
            </p>
          ) : (
            <p className="mt-1 text-sm">
              <Link className="underline" href="/naija/account">Set your exam date</Link> to see a countdown.
            </p>
          )}
          <LinkButton href="/naija/cbt" className="mt-4 w-full">Start a CBT practice</LinkButton>
        </Card>

        <Card className="md:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">Today&apos;s allowance</h2>
            <span className="text-xs text-[var(--muted-foreground)]">Resets at midnight (WAT)</span>
          </div>
          <Meter label="AI tutor questions" entry={me.usage.usage.ai_question} />
          <Meter label="CBT questions" entry={me.usage.usage.cbt_question} />
        </Card>
      </div>

      <UpgradeCard />

      <div className="grid gap-4 md:grid-cols-4">
        {[
          ["CBT attempts", dash.cbt.attempts],
          ["Questions answered", dash.cbt.questions],
          ["Accuracy", `${dash.cbt.accuracy}%`],
          ["Lessons studied", dash.lessons_viewed],
        ].map(([label, value]) => (
          <Card key={String(label)}>
            <p className="text-xs text-[var(--muted-foreground)]">{label}</p>
            <p className="mt-1 text-2xl font-semibold">{value}</p>
          </Card>
        ))}
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">Subjects</h2>
            <Link href="/naija/plan" className="text-sm underline">Study plan</Link>
          </div>
          {dash.performance.subjects.length === 0 ? (
            <p className="text-sm text-[var(--muted-foreground)]">Take a CBT practice to see how you are doing in each subject.</p>
          ) : (
            <ul className="space-y-3">
              {dash.performance.subjects.map((s: any) => (
                <li key={s.subject}>
                  <div className="flex justify-between text-sm">
                    <span>{s.subject}</span>
                    <span className="font-semibold">{s.accuracy}%</span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-[var(--muted)]">
                    <div className="h-2 rounded-full" style={{ width: `${s.accuracy}%`, background: s.accuracy < 50 ? "var(--destructive)" : NAIJA_GREEN }} />
                  </div>
                </li>
              ))}
            </ul>
          )}
          {dash.performance.weak_topics.length > 0 && (
            <div className="mt-4">
              <p className="text-sm font-semibold">Topics to revise</p>
              <ul className="mt-1 list-disc pl-5 text-sm text-[var(--muted-foreground)]">
                {dash.performance.weak_topics.slice(0, 5).map((t: any) => (
                  <li key={`${t.subject}-${t.topic}`}>{t.subject}: {t.topic} ({t.accuracy}%)</li>
                ))}
              </ul>
            </div>
          )}
        </Card>

        <Card>
          <h2 className="mb-3 font-semibold">Exam calendar</h2>
          <ul className="space-y-3">
            {upcoming.map((e) => (
              <li key={e.id} className="text-sm">
                <div className="flex justify-between gap-2">
                  <span className="font-medium">{e.title}</span>
                  <span className="shrink-0 text-[var(--muted-foreground)]">
                    {e.starts_on ? (e.days === 0 ? "Today" : `${e.days} days`) : "Date TBA"}
                  </span>
                </div>
                <p className="text-xs text-[var(--muted-foreground)]">
                  {e.starts_on ? shortDate(e.starts_on) : ""} {e.confirmed ? "· confirmed" : "· not yet confirmed"}
                </p>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-[var(--muted-foreground)]">Always confirm dates on the official JAMB, WAEC and NECO websites.</p>
        </Card>
      </div>

      <Card>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-semibold">Recent CBT</h2>
          <Link href="/naija/cbt" className="text-sm underline">All attempts</Link>
        </div>
        {recent.length === 0 ? (
          <p className="text-sm text-[var(--muted-foreground)]">No attempts yet.</p>
        ) : (
          <ul className="divide-y divide-[var(--border)]">
            {recent.map((a) => (
              <li key={a.id}>
                <Link href={`/naija/cbt/${a.id}`} className="flex items-center justify-between py-3 text-sm">
                  <span>
                    {a.exam_name} · {a.subjects.join(", ")}
                    <span className="block text-xs text-[var(--muted-foreground)]">{dateTime(a.started_at)} · {a.mode}</span>
                  </span>
                  <span className="font-semibold">
                    {a.status === "submitted" ? `${a.correct}/${a.total}` : "Continue →"}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
