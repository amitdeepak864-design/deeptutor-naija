"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { askTutor, naijaApi, NaijaApiError, type Lesson } from "@/lib/naija/api";
import { Button, Card, ErrorBox, Loading, MathText, UpgradeCard } from "@/components/naija/ui";

export default function LessonPage() {
  const router = useRouter();
  const params = useParams<{ lessonId: string }>();
  const id = Number(params?.lessonId);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [error, setError] = useState<{ msg: string; upgrade: boolean } | null>(null);
  useEffect(() => {
    if (!Number.isFinite(id)) return;
    naijaApi.lesson(id).then(setLesson).catch((e: NaijaApiError) => setError({ msg: e.message, upgrade: e.status === 402 }));
  }, [id]);
  if (error)
    return (
      <div className="space-y-4">
        <ErrorBox error={error.msg} />
        {error.upgrade && <UpgradeCard />}
        <Link href="/naija/lessons" className="text-sm underline">← All lessons</Link>
      </div>
    );
  if (!lesson) return <Loading />;
  return (
    <div className="space-y-4">
      <Link href="/naija/lessons" className="text-sm underline">← All lessons</Link>
      <Card>
        <p className="text-xs text-[var(--muted-foreground)]">{lesson.subject}{lesson.topic ? ` · ${lesson.topic}` : ""}</p>
        <h1 className="mb-3 text-xl font-semibold">{lesson.title}</h1>
        <MathText text={lesson.body ?? ""} />
      </Card>
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => askTutor(`Teach me "${lesson.title}" (${lesson.subject}) for my exam, step by step, then ask me 3 check questions one at a time.`, (h) => router.push(h))}>
          💬 Learn this with the AI tutor
        </Button>
        <Button variant="outline" onClick={() => router.push("/naija/cbt")}>Practise questions</Button>
      </div>
    </div>
  );
}
