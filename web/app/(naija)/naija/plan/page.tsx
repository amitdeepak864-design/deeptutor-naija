"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { askTutor, naijaApi } from "@/lib/naija/api";
import { shortDate } from "@/lib/naija/format";
import { Button, Card, ErrorBox, Loading, PageTitle } from "@/components/naija/ui";

export default function StudyPlanPage() {
  const router = useRouter();
  const [plan, setPlan] = useState<Record<string, any> | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { naijaApi.studyPlan().then(setPlan).catch((e) => setError(e.message)); }, []);
  if (error) return <ErrorBox error={error} />;
  if (!plan) return <Loading />;
  return (
    <div className="space-y-4">
      <PageTitle
        title="Study plan"
        subtitle={`${plan.days_left} days to ${shortDate(plan.exam_date)}${plan.exam_date_is_estimate ? " (estimated — set your exam date in Account)" : ""} · ${plan.weekly_hours} hours a week`}
      />
      <p className="text-sm text-[var(--muted-foreground)]">Weaker subjects get more time. The plan updates as you take more CBT tests.</p>
      <div className="grid gap-3 md:grid-cols-2">
        {plan.plan.map((w: any) => (
          <Card key={w.week}>
            <p className="font-semibold">Week {w.week} <span className="text-xs font-normal text-[var(--muted-foreground)]">from {shortDate(w.starts)}</span></p>
            <p className="text-sm">{w.focus}</p>
            <ul className="mt-2 text-sm text-[var(--muted-foreground)]">
              {Object.entries(w.hours ?? plan.hours_per_subject_per_week ?? {}).map(([s, h]) => <li key={s}>{s}: {String(h)} h</li>)}
            </ul>
          </Card>
        ))}
      </div>
      <Button onClick={() => askTutor(`Here is my study plan: ${JSON.stringify(plan.plan.slice(0, 4))}. My weak topics: ${(plan.weak_topics || []).map((t: any) => `${t.subject} – ${t.topic}`).join("; ") || "unknown yet"}. Turn this week into a daily timetable with specific topics and practice tasks.`, (h) => router.push(h))}>
        💬 Turn this week into a daily timetable
      </Button>
    </div>
  );
}
