"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { naijaApi, type Lesson } from "@/lib/naija/api";
import { Card, ErrorBox, Loading, PageTitle, UpgradeCard, inputClass } from "@/components/naija/ui";

export default function LessonsPage() {
  const [lessons, setLessons] = useState<Lesson[] | null>(null);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => { naijaApi.lessons().then(setLessons).catch((e) => setError(e.message)); }, []);
  const groups = useMemo(() => {
    const out: Record<string, Lesson[]> = {};
    for (const l of lessons ?? []) {
      if (q && !`${l.title} ${l.subject} ${l.topic}`.toLowerCase().includes(q.toLowerCase())) continue;
      (out[l.subject] ??= []).push(l);
    }
    return out;
  }, [lessons, q]);
  if (error) return <ErrorBox error={error} />;
  if (!lessons) return <Loading />;
  return (
    <div className="space-y-4">
      <PageTitle title="Lessons" subtitle="Syllabus guides and exam strategy." />
      <input className={inputClass} placeholder="Search lessons…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search lessons" />
      <UpgradeCard reason="Free demo includes selected lessons." />
      {Object.entries(groups).map(([subject, items]) => (
        <Card key={subject}>
          <h2 className="mb-2 font-semibold">{subject}</h2>
          <ul className="divide-y divide-[var(--border)]">
            {items.map((l) => (
              <li key={l.id}>
                <Link href={`/naija/lessons/${l.id}`} className="flex min-h-12 items-center justify-between gap-3 py-2 text-sm">
                  <span>{l.title}{l.viewed && <span className="ml-2 text-xs text-green-700">✓ studied</span>}</span>
                  <span className="text-xs text-[var(--muted-foreground)]">{l.locked ? "🔒 Premium" : "Free"}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      ))}
    </div>
  );
}
