"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { naijaApi, NaijaApiError, type Catalog, type CbtHistoryItem } from "@/lib/naija/api";
import { dateTime } from "@/lib/naija/format";
import { useNaija } from "@/components/naija/NaijaContext";
import { Button, Card, ErrorBox, Field, Loading, Meter, NAIJA_GREEN, Notice, PageTitle, UpgradeCard, inputClass } from "@/components/naija/ui";

const MAX_SUBJECTS = 4;

export default function CbtHome() {
  const router = useRouter();
  const { me, refresh } = useNaija();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [history, setHistory] = useState<CbtHistoryItem[]>([]);
  const [error, setError] = useState("");
  const [startError, setStartError] = useState<{ msg: string; upgrade: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  const [examChoice, setExam] = useState<string | null>(null);
  const [subjects, setSubjects] = useState<string[]>([]);
  const [topic, setTopic] = useState("");
  const [year, setYear] = useState("");
  const [mode, setMode] = useState<"practice" | "exam">("practice");
  const [count, setCount] = useState(10);
  const [minutes, setMinutes] = useState("");

  const load = () => {
    naijaApi.catalog().then((c) => {
      setError("");
      setCatalog(c);
      setCount((n) => Math.min(n, c.max_questions_per_attempt));
    }).catch((e) => setError(e.message));
    naijaApi.cbtHistory().then(setHistory).catch(() => {});
  };
  useEffect(load, []);

  const profileExam = me?.profile?.exam_category ?? "";
  const exam = examChoice ?? (["JAMB", "WAEC", "NECO", "POST_UTME"].includes(profileExam) ? profileExam : "JAMB");

  const examEntry = catalog?.exams.find((e) => e.code === exam);
  const subjectList = examEntry?.subjects ?? [];
  const single = subjects.length === 1 ? subjectList.find((s) => s.name === subjects[0]) : undefined;
  const available = useMemo(() => {
    if (!examEntry) return 0;
    if (single && topic) return single.topics.find((t) => t.name === topic)?.available ?? 0;
    return subjects.reduce((sum, name) => sum + (subjectList.find((s) => s.name === name)?.available ?? 0), 0);
  }, [examEntry, single, topic, subjects, subjectList]);

  const toggle = (name: string) => {
    setTopic("");
    setYear("");
    setSubjects((cur) => (cur.includes(name) ? cur.filter((s) => s !== name) : cur.length >= MAX_SUBJECTS ? cur : [...cur, name]));
  };

  async function start() {
    setStartError(null);
    setBusy(true);
    try {
      const att = await naijaApi.startCbt({
        exam,
        subjects,
        mode,
        count,
        topic: topic || "",
        year: year ? Number(year) : null,
        duration_minutes: mode === "exam" && minutes ? Number(minutes) : null,
      });
      void refresh();
      router.push(`/naija/cbt/${att.id}`);
    } catch (e) {
      const err = e as NaijaApiError;
      setStartError({ msg: err.message, upgrade: err.status === 402 });
      setBusy(false);
    }
  }

  if (error) return <ErrorBox error={error} onRetry={load} />;
  if (!catalog) return <Loading />;
  const inProgress = history.filter((h) => h.status === "in_progress");

  return (
    <div className="space-y-4">
      <PageTitle
        title="CBT practice"
        subtitle="Timed, computer-based practice like the real exam."
        action={<Link href="/naija/cbt/saved" className="text-sm underline">Saved questions</Link>}
      />

      {inProgress.length > 0 && (
        <Notice tone="info">
          You have an unfinished attempt.{" "}
          <Link className="font-semibold underline" href={`/naija/cbt/${inProgress[0].id}`}>Continue where you stopped →</Link>
        </Notice>
      )}

      <Card className="space-y-5">
        <div>
          <p className="mb-2 text-sm font-medium">1. Examination</p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            {catalog.exams.map((e) => (
              <button
                key={e.code}
                onClick={() => { setExam(e.code); setSubjects([]); setTopic(""); setYear(""); }}
                aria-pressed={exam === e.code}
                className={`min-h-12 rounded-xl border px-3 text-sm font-semibold ${exam === e.code ? "border-transparent text-white" : "border-[var(--border)]"}`}
                style={exam === e.code ? { background: NAIJA_GREEN } : undefined}
              >
                {e.name}
              </button>
            ))}
          </div>
        </div>

        <div>
          <p className="mb-2 text-sm font-medium">
            2. Subjects <span className="text-[var(--muted-foreground)]">(up to {MAX_SUBJECTS}{exam === "JAMB" ? "; UTME uses English + 3" : ""})</span>
          </p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {subjectList.map((s) => {
              const on = subjects.includes(s.name);
              return (
                <button
                  key={s.name}
                  disabled={s.locked}
                  onClick={() => toggle(s.name)}
                  aria-pressed={on}
                  className={`flex min-h-12 items-center justify-between rounded-xl border px-3 text-left text-sm ${on ? "border-transparent text-white" : "border-[var(--border)]"} disabled:opacity-60`}
                  style={on ? { background: NAIJA_GREEN } : undefined}
                >
                  <span className="font-medium">{s.name}</span>
                  <span className="text-xs opacity-80">{s.locked ? "🔒 Premium" : `${s.available} questions`}</span>
                </button>
              );
            })}
          </div>
        </div>

        {single && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Topic (optional)">
              <select className={inputClass} value={topic} onChange={(e) => setTopic(e.target.value)}>
                <option value="">All topics</option>
                {single.topics.filter((t) => t.available > 0).map((t) => (
                  <option key={t.name} value={t.name}>{t.name} ({t.available})</option>
                ))}
              </select>
            </Field>
            {single.years.length > 0 && (
              <Field label="Year (licensed past questions)">
                <select className={inputClass} value={year} onChange={(e) => setYear(e.target.value)}>
                  <option value="">Any</option>
                  {single.years.map((y) => <option key={y} value={y}>{y}</option>)}
                </select>
              </Field>
            )}
          </div>
        )}

        <div>
          <p className="mb-2 text-sm font-medium">3. Mode</p>
          <div className="grid grid-cols-2 gap-2">
            {([
              ["practice", "Practice", "Check each answer as you go"],
              ["exam", "Mock exam", "Timed; answers shown at the end"],
            ] as const).map(([value, label, hint]) => (
              <button
                key={value}
                onClick={() => setMode(value)}
                aria-pressed={mode === value}
                className={`min-h-16 rounded-xl border px-3 py-2 text-left ${mode === value ? "border-transparent text-white" : "border-[var(--border)]"}`}
                style={mode === value ? { background: NAIJA_GREEN } : undefined}
              >
                <span className="block text-sm font-semibold">{label}</span>
                <span className="block text-xs opacity-80">{hint}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={`4. Number of questions (max ${catalog.max_questions_per_attempt})`}>
            <input
              className={inputClass}
              type="number"
              inputMode="numeric"
              min={1}
              max={catalog.max_questions_per_attempt}
              value={count}
              onChange={(e) => setCount(Math.max(1, Math.min(catalog.max_questions_per_attempt, Number(e.target.value) || 1)))}
            />
          </Field>
          {mode === "exam" && (
            <Field label="Time limit in minutes" hint={`Default: about ${Math.max(1, Math.round((count * catalog.seconds_per_question) / 60))} minutes`}>
              <input className={inputClass} type="number" inputMode="numeric" min={1} max={300} value={minutes} onChange={(e) => setMinutes(e.target.value)} placeholder="Auto" />
            </Field>
          )}
        </div>

        {subjects.length > 0 && available < count && (
          <Notice tone="warning">Only {available} questions are available for this choice, so the test will be shorter.</Notice>
        )}
        {startError && <Notice tone={startError.upgrade ? "warning" : "error"}>{startError.msg}</Notice>}
        {startError?.upgrade && <UpgradeCard />}

        <div className="flex flex-wrap gap-2">
          <Button onClick={start} disabled={busy || subjects.length === 0} className="flex-1 sm:flex-none">
            {busy ? "Preparing…" : mode === "exam" ? "Start mock exam" : "Start practice"}
          </Button>
          {exam === "JAMB" && catalog.plan === "premium" && (
            <Button
              variant="outline"
              onClick={() => { setMode("exam"); setCount(Math.min(180, catalog.max_questions_per_attempt)); setMinutes("120"); }}
            >
              Full UTME mock (180 questions, 2 hours)
            </Button>
          )}
        </div>
      </Card>

      {me && (
        <Card className="space-y-3">
          <Meter label="CBT questions today" entry={me.usage.usage.cbt_question} />
        </Card>
      )}
      <UpgradeCard reason="Free demo: limited questions, selected subjects and short tests." />

      <Card>
        <h2 className="mb-2 font-semibold">History</h2>
        {history.length === 0 ? (
          <p className="text-sm text-[var(--muted-foreground)]">Your attempts will appear here.</p>
        ) : (
          <ul className="divide-y divide-[var(--border)]">
            {history.map((h) => (
              <li key={h.id}>
                <Link href={`/naija/cbt/${h.id}`} className="flex items-center justify-between gap-3 py-3 text-sm">
                  <span>
                    <span className="font-medium">{h.exam_name}</span> · {h.subjects.join(", ")}
                    <span className="block text-xs text-[var(--muted-foreground)]">
                      {dateTime(h.started_at)} · {h.mode === "exam" ? "Mock exam" : "Practice"} · {h.total} questions
                    </span>
                  </span>
                  <span className="shrink-0 font-semibold">
                    {h.status === "submitted" ? `${h.score_percent}%` : "Continue →"}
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
