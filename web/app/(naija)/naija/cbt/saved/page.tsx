"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { askTutor, naijaApi, type CbtQuestion } from "@/lib/naija/api";
import { Card, ErrorBox, Loading, MathText, PageTitle } from "@/components/naija/ui";

export default function SavedQuestionsPage() {
  const router = useRouter();
  const [items, setItems] = useState<CbtQuestion[] | null>(null);
  const [error, setError] = useState("");
  const load = () => naijaApi.savedQuestions().then(setItems).catch((e) => setError(e.message));
  useEffect(() => { void load(); }, []);
  if (error) return <ErrorBox error={error} />;
  if (!items) return <Loading />;
  return (
    <div className="space-y-3">
      <PageTitle title="Saved questions" subtitle="Questions you marked for revision." />
      {items.length === 0 && <Card><p className="text-sm text-[var(--muted-foreground)]">Save questions from your CBT results to revise them here.</p></Card>}
      {items.map((q) => (
        <Card key={q.id}>
          <p className="mb-1 text-xs text-[var(--muted-foreground)]">{q.subject}{q.topic ? ` · ${q.topic}` : ""}</p>
          <MathText text={q.stem} />
          <ul className="mt-2 space-y-1 text-sm">
            {Object.entries(q.options).map(([k, v]) => (
              <li key={k} className={`flex gap-2 rounded-lg px-2 py-1 ${k === q.answer ? "bg-green-600/10 font-medium" : ""}`}>
                <b>{k}.</b><span className="flex-1"><MathText text={v} /></span>
              </li>
            ))}
          </ul>
          {q.explanation && <div className="mt-2 rounded-lg bg-[var(--muted)] p-2 text-sm"><MathText text={q.explanation} /></div>}
          <div className="mt-3 flex gap-2">
            <button className="min-h-10 rounded-full border border-[var(--border)] px-3 text-sm"
              onClick={() => askTutor(`Teach me the topic behind this ${q.subject} question, then quiz me with 3 new questions:\n\n${q.stem}`, (h) => router.push(h))}>
              💡 Teach me this topic
            </button>
            <button className="min-h-10 rounded-full border border-[var(--border)] px-3 text-sm"
              onClick={async () => { await naijaApi.setSaved(q.id, false); void load(); }}>
              Remove
            </button>
          </div>
        </Card>
      ))}
    </div>
  );
}
