"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { askTutor, naijaApi, NaijaApiError, type CbtAttempt, type CbtQuestion } from "@/lib/naija/api";
import { clock } from "@/lib/naija/format";
import { clearLocal, readLocal, writeLocal } from "./cbtStore";
import { useNaija } from "./NaijaContext";
import { Button, Card, ErrorBox, Loading, MathText, NAIJA_GREEN, Notice, UpgradeCard } from "./ui";

type SaveState = "saved" | "saving" | "offline" | "error";

const LETTERS = ["A", "B", "C", "D", "E"];

export default function CbtExam({ attemptId }: { attemptId: string }) {
  const [attempt, setAttempt] = useState<CbtAttempt | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    naijaApi.attempt(attemptId).then((a) => { setError(""); setAttempt(a); }).catch((e) => setError(e.message));
  }, [attemptId]);
  useEffect(load, [load]);

  if (error) return <ErrorBox error={error} onRetry={load} />;
  if (!attempt) return <Loading label="Loading your test…" />;
  if (attempt.status === "submitted") return <CbtResults attempt={attempt} />;
  return <ExamRunner initial={attempt} onSubmitted={setAttempt} />;
}

// ── exam runner ──────────────────────────────────────────────────────────

function ExamRunner({ initial, onSubmitted }: { initial: CbtAttempt; onSubmitted: (a: CbtAttempt) => void }) {
  const id = initial.id;
  const total = initial.questions.length;
  const local = typeof window !== "undefined" ? readLocal(id) : null;
  const useLocal = local?.dirty ?? false;

  const [answers, setAnswers] = useState<Record<string, string | null>>(
    useLocal ? { ...initial.answers, ...local!.answers } : initial.answers,
  );
  const [flags, setFlags] = useState<number[]>(useLocal ? local!.flags : initial.flags);
  const [index, setIndex] = useState(Math.min(useLocal ? local!.current_index : initial.current_index, total - 1));
  const [checked, setChecked] = useState<Record<number, { answer: string; correct: boolean; explanation: string }>>(() => {
    const out: Record<number, { answer: string; correct: boolean; explanation: string }> = {};
    for (const q of initial.questions) {
      if (initial.checked.includes(q.id) && q.answer) {
        out[q.id] = { answer: q.answer, correct: initial.answers[String(q.id)] === q.answer, explanation: q.explanation ?? "" };
      }
    }
    return out;
  });
  const [saveState, setSaveState] = useState<SaveState>("saved");
  const [confirming, setConfirming] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [bigText, setBigText] = useState(false);
  const [checkError, setCheckError] = useState("");

  // Server-synchronised clock: the deadline is the server's, never the device's.
  const offsetRef = useRef(new Date(initial.server_time).getTime() - Date.now());
  const deadline = new Date(initial.deadline_at).getTime();
  const [now, setNow] = useState(() => Date.now() + offsetRef.current);
  const remaining = Math.max(0, Math.floor((deadline - now) / 1000));
  const timed = initial.mode === "exam";

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now() + offsetRef.current), 1000);
    return () => clearInterval(t);
  }, []);

  // ── autosave ──
  const pendingRef = useRef<{ answers: Record<string, string | null>; flags: number[]; current_index: number } | null>(null);
  const inflightRef = useRef(false);
  const retryRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const flush = useCallback(async (): Promise<boolean> => {
    if (inflightRef.current) return false;
    const body = pendingRef.current;
    if (!body) return true;
    inflightRef.current = true;
    setSaveState("saving");
    try {
      await naijaApi.saveAttempt(id, body);
      if (pendingRef.current === body) {
        pendingRef.current = null;
        writeLocal(id, { ...body, dirty: false, updated_at: Date.now() });
      }
      retryRef.current = 0;
      setSaveState(pendingRef.current ? "saving" : "saved");
      return true;
    } catch (e) {
      const status = e instanceof NaijaApiError ? e.status : 0;
      if (status === 409) {
        // Time is up or already submitted: let the server finish the attempt.
        pendingRef.current = null;
        setSaveState("saved");
        return true;
      }
      setSaveState(status === 0 ? "offline" : "error");
      retryRef.current = Math.min(retryRef.current + 1, 6);
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => void flush(), 1000 * 2 ** retryRef.current);
      return false;
    } finally {
      inflightRef.current = false;
    }
  }, [id]);

  const queueSave = useCallback(
    (next: { answers: Record<string, string | null>; flags: number[]; current_index: number }) => {
      pendingRef.current = next;
      writeLocal(id, { ...next, dirty: true, updated_at: Date.now() });
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => void flush(), 700);
    },
    [flush, id],
  );

  // Push a dirty local backup (e.g. answers made while offline before a reload).
  useEffect(() => {
    if (useLocal && local) queueSave({ answers: local.answers, flags: local.flags, current_index: local.current_index });
    const online = () => void flush();
    const hide = () => {
      if (document.visibilityState === "hidden") void flush();
    };
    window.addEventListener("online", online);
    document.addEventListener("visibilitychange", hide);
    return () => {
      window.removeEventListener("online", online);
      document.removeEventListener("visibilitychange", hide);
      if (timerRef.current) clearTimeout(timerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (pendingRef.current) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);

  const update = (patch: Partial<{ answers: Record<string, string | null>; flags: number[]; index: number }>) => {
    const nextAnswers = patch.answers ?? answers;
    const nextFlags = patch.flags ?? flags;
    const nextIndex = patch.index ?? index;
    if (patch.answers) setAnswers(nextAnswers);
    if (patch.flags) setFlags(nextFlags);
    if (patch.index !== undefined) setIndex(nextIndex);
    queueSave({ answers: nextAnswers, flags: nextFlags, current_index: nextIndex });
  };

  const q = initial.questions[index];
  const chosen = answers[String(q.id)] ?? null;
  const locked = Boolean(checked[q.id]);
  const answeredCount = initial.questions.filter((x) => answers[String(x.id)]).length;
  const unanswered = total - answeredCount;

  const choose = (letter: string) => {
    if (locked) return;
    update({ answers: { ...answers, [String(q.id)]: chosen === letter ? null : letter } });
  };
  const go = (i: number) => {
    setPaletteOpen(false);
    update({ index: Math.max(0, Math.min(total - 1, i)) });
  };
  const toggleFlag = () =>
    update({ flags: flags.includes(q.id) ? flags.filter((f) => f !== q.id) : [...flags, q.id] });

  const submit = useCallback(async () => {
    setSubmitting(true);
    setSubmitError("");
    // Make sure every answer has reached the server first.
    for (let i = 0; i < 5 && pendingRef.current; i++) {
      if (await flush()) break;
      await new Promise((r) => setTimeout(r, 800));
    }
    if (pendingRef.current) {
      setSubmitError("Your latest answers have not reached the server yet. Check your connection; they are kept on this device.");
      setSubmitting(false);
      return;
    }
    try {
      const done = await naijaApi.submitAttempt(id);
      clearLocal(id);
      onSubmitted(done);
    } catch (e) {
      setSubmitError(e instanceof Error ? e.message : "Could not submit. Try again.");
      setSubmitting(false);
    }
  }, [flush, id, onSubmitted]);

  // Auto-submit when the exam clock reaches zero.
  const autoRef = useRef(false);
  useEffect(() => {
    if (timed && remaining === 0 && !autoRef.current) {
      autoRef.current = true;
      void submit();
    }
  }, [timed, remaining, submit]);

  // Keyboard shortcuts for laptops: A–E choose, ←/→ move, F flags.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (confirming || e.metaKey || e.ctrlKey || (e.target as HTMLElement)?.tagName === "INPUT") return;
      const k = e.key.toUpperCase();
      if (LETTERS.includes(k) && q.options[k]) choose(k);
      else if (e.key === "ArrowRight") go(index + 1);
      else if (e.key === "ArrowLeft") go(index - 1);
      else if (k === "F") toggleFlag();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const check = async () => {
    setCheckError("");
    // The server needs the answer before it can check it.
    if (pendingRef.current) await flush();
    try {
      const res = await naijaApi.checkAnswer(id, q.id);
      setChecked((c) => ({ ...c, [q.id]: { answer: res.answer, correct: res.correct, explanation: res.explanation } }));
    } catch (e) {
      setCheckError(e instanceof Error ? e.message : "Could not check this answer.");
    }
  };

  const totalSeconds = Math.max(1, Math.round((deadline - new Date(initial.started_at).getTime()) / 1000));
  const lowTime = timed && remaining <= Math.min(300, Math.ceil(totalSeconds * 0.2));
  const progress = Math.round((100 * answeredCount) / total);
  const subjectsInOrder = useMemo(() => Array.from(new Set(initial.questions.map((x) => x.subject))), [initial.questions]);

  return (
    <div className={`mx-auto max-w-3xl ${bigText ? "text-lg" : "text-base"}`}>
      {/* Top bar: timer, progress, save state */}
      <div className="sticky top-14 z-20 -mx-4 mb-3 border-b border-[var(--border)] bg-[var(--background)] px-4 py-2">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{initial.exam_name} · {initial.mode === "exam" ? "Mock exam" : "Practice"}</p>
            <p className="text-xs text-[var(--muted-foreground)]">
              {answeredCount}/{total} answered · {flags.length} flagged ·{" "}
              <span aria-live="polite">
                {saveState === "saved" ? "Saved ✓" : saveState === "saving" ? "Saving…" : saveState === "offline" ? "Offline — kept on this device" : "Not saved yet — retrying"}
              </span>
            </p>
          </div>
          <div className="flex items-center gap-2">
            {timed && (
              <span
                role="timer"
                aria-label={`Time left ${clock(remaining)}`}
                className={`rounded-lg px-2.5 py-1 font-mono text-base font-bold tabular-nums ${lowTime ? "bg-red-600 text-white" : "bg-[var(--muted)]"}`}
              >
                ⏱ {clock(remaining)}
              </span>
            )}
            <button className="min-h-10 rounded-lg border border-[var(--border)] px-2.5 text-sm" onClick={() => setBigText((b) => !b)} aria-pressed={bigText} aria-label="Larger text">
              A+
            </button>
          </div>
        </div>
        <div className="mt-2 h-1.5 rounded-full bg-[var(--muted)]" aria-hidden>
          <div className="h-1.5 rounded-full" style={{ width: `${progress}%`, background: NAIJA_GREEN }} />
        </div>
      </div>

      {saveState === "offline" && (
        <div className="mb-3"><Notice tone="warning">No internet connection. Keep going — your answers are kept on this phone and will be sent when you are back online.</Notice></div>
      )}

      {/* Question */}
      <Card>
        <div className="mb-2 flex items-center justify-between gap-2 text-sm text-[var(--muted-foreground)]">
          <span>
            Question <strong className="text-[var(--foreground)]">{index + 1}</strong> of {total} · {q.subject}
            {q.topic ? ` · ${q.topic}` : ""}
          </span>
          <button
            onClick={toggleFlag}
            aria-pressed={flags.includes(q.id)}
            className={`min-h-10 rounded-lg px-3 text-sm font-medium ${flags.includes(q.id) ? "bg-amber-500 text-white" : "border border-[var(--border)]"}`}
          >
            {flags.includes(q.id) ? "⚑ Flagged" : "⚐ Flag"}
          </button>
        </div>
        <div className="leading-relaxed">
          <MathText text={q.stem} />
        </div>
        {q.image_url && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={q.image_url} alt={`Diagram for question ${index + 1}`} className="mt-3 max-h-80 w-auto rounded-lg border border-[var(--border)]" />
        )}
        <div className="mt-4 space-y-2.5" role="radiogroup" aria-label="Options">
          {Object.entries(q.options).map(([letter, text]) => {
            const isChosen = chosen === letter;
            const result = checked[q.id];
            const isRight = result && result.answer === letter;
            const isWrongPick = result && isChosen && !result.correct;
            return (
              <button
                key={letter}
                role="radio"
                aria-checked={isChosen}
                disabled={locked}
                onClick={() => choose(letter)}
                className={`flex w-full min-h-14 items-start gap-3 rounded-xl border-2 px-3 py-3 text-left transition ${
                  isRight ? "border-green-600 bg-green-600/10" : isWrongPick ? "border-red-600 bg-red-600/10" : isChosen ? "bg-[#0b7a3e]/10" : "border-[var(--border)] hover:bg-[var(--muted)]"
                }`}
                style={isChosen && !result ? { borderColor: NAIJA_GREEN } : undefined}
              >
                <span
                  className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-bold ${isChosen ? "text-white" : "bg-[var(--muted)]"}`}
                  style={isChosen ? { background: NAIJA_GREEN } : undefined}
                >
                  {letter}
                </span>
                <span className="min-w-0 flex-1 pt-1"><MathText text={text} className="[&_p]:my-0" /></span>
              </button>
            );
          })}
        </div>

        {initial.mode === "practice" && (
          <div className="mt-4 space-y-3">
            {!checked[q.id] ? (
              <Button variant="outline" onClick={check} disabled={!chosen} className="w-full sm:w-auto">Check answer</Button>
            ) : (
              <Notice tone={checked[q.id].correct ? "success" : "warning"}>
                <p className="font-semibold">{checked[q.id].correct ? "Correct! 🎉" : `Not quite. The answer is ${checked[q.id].answer}.`}</p>
                <div className="mt-1"><MathText text={checked[q.id].explanation} /></div>
                <CoachButtons question={{ ...q, answer: checked[q.id].answer, explanation: checked[q.id].explanation }} yourAnswer={chosen} />
              </Notice>
            )}
            {checkError && <Notice tone="error">{checkError}</Notice>}
          </div>
        )}
      </Card>

      {/* Navigation */}
      <div className="sticky bottom-0 z-20 -mx-4 mt-3 grid grid-cols-3 gap-2 border-t border-[var(--border)] bg-[var(--background)] px-4 py-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))]">
        <Button variant="outline" onClick={() => go(index - 1)} disabled={index === 0}>← Prev</Button>
        <Button variant="outline" onClick={() => setPaletteOpen((o) => !o)} aria-expanded={paletteOpen}>☰ {index + 1}/{total}</Button>
        {index < total - 1 ? (
          <Button onClick={() => go(index + 1)}>Next →</Button>
        ) : (
          <Button onClick={() => setConfirming(true)}>Submit</Button>
        )}
      </div>

      {/* Palette */}
      {(
        <div className={`${paletteOpen ? "block" : "hidden md:block"} mt-3`}>
          <Card>
            <div className="mb-2 flex flex-wrap gap-3 text-xs text-[var(--muted-foreground)]">
              <Legend color={NAIJA_GREEN} label="Answered" />
              <Legend color="#f59e0b" label="Flagged" />
              <Legend color="transparent" border label="Not answered" />
            </div>
            {subjectsInOrder.map((subject) => (
              <div key={subject} className="mb-3">
                {subjectsInOrder.length > 1 && <p className="mb-1 text-xs font-semibold">{subject}</p>}
                <div className="grid grid-cols-8 gap-1.5 sm:grid-cols-10">
                  {initial.questions.map((x, i) =>
                    x.subject !== subject ? null : (
                      <button
                        key={x.id}
                        onClick={() => go(i)}
                        aria-label={`Question ${i + 1}${answers[String(x.id)] ? ", answered" : ", not answered"}${flags.includes(x.id) ? ", flagged" : ""}`}
                        aria-current={i === index}
                        className={`relative h-10 rounded-lg text-sm font-semibold ${i === index ? "ring-2 ring-offset-1 ring-[var(--foreground)]" : ""} ${answers[String(x.id)] ? "text-white" : "border border-[var(--border)]"}`}
                        style={answers[String(x.id)] ? { background: NAIJA_GREEN } : undefined}
                      >
                        {i + 1}
                        {flags.includes(x.id) && <span className="absolute -right-1 -top-1 h-3 w-3 rounded-full bg-amber-500" />}
                      </button>
                    ),
                  )}
                </div>
              </div>
            ))}
            <Button variant="outline" className="mt-1 w-full" onClick={() => setConfirming(true)}>Submit test</Button>
          </Card>
        </div>
      )}

      {/* Submit confirmation */}
      {confirming && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-[var(--overlay)] p-4 sm:items-center" role="dialog" aria-modal="true" aria-labelledby="submit-title">
          <div className="w-full max-w-md rounded-2xl bg-[var(--card)] p-5 shadow-xl">
            <h2 id="submit-title" className="text-lg font-semibold">Submit your test?</h2>
            <ul className="mt-2 space-y-1 text-sm">
              <li>Answered: <strong>{answeredCount}</strong> of {total}</li>
              {unanswered > 0 && <li className="text-red-600">Not answered: <strong>{unanswered}</strong></li>}
              {flags.length > 0 && <li className="text-amber-600">Flagged for review: <strong>{flags.length}</strong></li>}
              {timed && <li>Time left: {clock(remaining)}</li>}
            </ul>
            <p className="mt-2 text-sm text-[var(--muted-foreground)]">You cannot change your answers after submitting.</p>
            {submitError && <div className="mt-3"><Notice tone="error">{submitError}</Notice></div>}
            <div className="mt-4 grid grid-cols-2 gap-2">
              <Button variant="outline" onClick={() => setConfirming(false)} disabled={submitting}>Keep working</Button>
              <Button onClick={submit} disabled={submitting}>{submitting ? "Submitting…" : "Submit"}</Button>
            </div>
          </div>
        </div>
      )}
      {submitting && !confirming && <div className="mt-3"><Notice tone="info">Time is up — submitting your answers…</Notice></div>}
      {submitError && !confirming && <div className="mt-3"><Notice tone="error">{submitError} <button className="underline" onClick={submit}>Retry</button></Notice></div>}
    </div>
  );
}

function Legend({ color, label, border }: { color: string; label: string; border?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1">
      <span className={`inline-block h-3 w-3 rounded ${border ? "border border-[var(--border)]" : ""}`} style={{ background: color }} />
      {label}
    </span>
  );
}

// ── AI coach ─────────────────────────────────────────────────────────────

function optionsText(q: CbtQuestion): string {
  return Object.entries(q.options).map(([k, v]) => `${k}. ${v}`).join("\n");
}

function CoachButtons({ question, yourAnswer }: { question: CbtQuestion; yourAnswer: string | null }) {
  const router = useRouter();
  const base = `${question.subject}${question.topic ? ` (${question.topic})` : ""} question:\n\n${question.stem}\n\n${optionsText(question)}\n\nCorrect answer: ${question.answer}. ${yourAnswer ? `I chose ${yourAnswer}.` : "I did not answer."}`;
  const ask = (instruction: string) => askTutor(`${instruction}\n\n${base}`, (href) => router.push(href));
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      <CoachChip onClick={() => ask("Explain step by step why the correct answer is right and why the others are wrong.")}>💡 Explain</CoachChip>
      <CoachChip onClick={() => ask("Explain this again in very simple words, like you are teaching a beginner, with an everyday Nigerian example.")}>🙂 Simpler please</CoachChip>
      <CoachChip onClick={() => ask("Give me 3 new, original practice questions like this one (same topic and level) with options A–D. Show the answers and short explanations at the end.")}>➕ Similar questions</CoachChip>
    </div>
  );
}

function CoachChip({ children, onClick }: { children: React.ReactNode; onClick: () => void }) {
  return (
    <button onClick={onClick} className="min-h-10 rounded-full border border-[var(--border)] bg-[var(--card)] px-3 text-sm text-[var(--foreground)] hover:bg-[var(--muted)]">
      {children}
    </button>
  );
}

// ── results and review ───────────────────────────────────────────────────

function CbtResults({ attempt }: { attempt: CbtAttempt }) {
  const router = useRouter();
  const { refresh } = useNaija();
  const r = attempt.result!;
  const [filter, setFilter] = useState<"all" | "wrong" | "unanswered" | "flagged">("all");
  const [saved, setSaved] = useState<Record<number, boolean>>({});
  const [saveMsg, setSaveMsg] = useState("");

  useEffect(() => {
    clearLocal(attempt.id);
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt.id]);

  const list = attempt.questions.filter((q) => {
    const a = attempt.answers[String(q.id)];
    if (filter === "wrong") return a && a !== q.answer;
    if (filter === "unanswered") return !a;
    if (filter === "flagged") return attempt.flags.includes(q.id);
    return true;
  });

  const toggleSave = async (qid: number) => {
    try {
      const next = !saved[qid];
      await naijaApi.setSaved(qid, next);
      setSaved((s) => ({ ...s, [qid]: next }));
      setSaveMsg(next ? "Saved to your revision list." : "Removed from your revision list.");
    } catch (e) {
      setSaveMsg(e instanceof Error ? e.message : "Could not save.");
    }
  };

  const revisionPlan = () =>
    askTutor(
      `I just finished a ${attempt.exam_name} ${attempt.mode} test and scored ${r.correct}/${r.total} (${r.percent}%).\n` +
        `By subject: ${Object.entries(r.subjects).map(([s, v]) => `${s} ${v.percent}%`).join(", ")}.\n` +
        `Weak topics: ${r.weak_topics.map((t) => `${t.subject} – ${t.topic}`).join("; ") || "none identified"}.\n\n` +
        "Make me a focused 2-week revision plan (daily tasks, about 3 hours a day) that fixes my weak topics first, and tell me what to practise next.",
      (href) => router.push(href),
    );

  const verdict = r.percent >= 70 ? "Excellent work! 🎉" : r.percent >= 50 ? "Good effort — keep going 💪" : "Keep practising — you will improve 📚";

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Card className="text-center">
        <p className="text-sm text-[var(--muted-foreground)]">{attempt.exam_name} · {attempt.mode === "exam" ? "Mock exam" : "Practice"}</p>
        <p className="mt-2 text-5xl font-bold" style={{ color: NAIJA_GREEN }}>{r.percent}%</p>
        <p className="mt-1 text-lg font-semibold">{verdict}</p>
        <div className="mt-4 grid grid-cols-3 gap-2 text-sm">
          <div className="rounded-xl bg-[var(--muted)] p-3"><p className="text-xs text-[var(--muted-foreground)]">Correct</p><p className="text-xl font-semibold text-green-700">{r.correct}</p></div>
          <div className="rounded-xl bg-[var(--muted)] p-3"><p className="text-xs text-[var(--muted-foreground)]">Wrong / blank</p><p className="text-xl font-semibold text-red-600">{r.wrong}</p></div>
          <div className="rounded-xl bg-[var(--muted)] p-3"><p className="text-xs text-[var(--muted-foreground)]">Score</p><p className="text-xl font-semibold">{r.scaled_score}/{r.scaled_out_of}</p></div>
        </div>
        {r.auto_submitted && <p className="mt-3 text-sm text-amber-600">Time ran out, so your answers were submitted automatically.</p>}
      </Card>

      <Card>
        <h2 className="mb-3 font-semibold">By subject</h2>
        <ul className="space-y-3">
          {Object.entries(r.subjects).map(([name, s]) => (
            <li key={name}>
              <div className="flex justify-between text-sm"><span>{name}</span><span className="font-semibold">{s.correct}/{s.total} · {s.scaled_100}/100</span></div>
              <div className="mt-1 h-2 rounded-full bg-[var(--muted)]"><div className="h-2 rounded-full" style={{ width: `${s.percent}%`, background: s.percent < 50 ? "var(--destructive)" : NAIJA_GREEN }} /></div>
            </li>
          ))}
        </ul>
        {r.weak_topics.length > 0 && (
          <div className="mt-4 text-sm">
            <p className="font-semibold">Revise these topics</p>
            <ul className="mt-1 list-disc pl-5 text-[var(--muted-foreground)]">
              {r.weak_topics.map((t) => <li key={`${t.subject}-${t.topic}`}>{t.subject}: {t.topic} ({t.correct}/{t.total})</li>)}
            </ul>
          </div>
        )}
        <div className="mt-4 flex flex-wrap gap-2">
          <Button onClick={revisionPlan}>🗓 Make me a revision plan</Button>
          <Button variant="outline" onClick={() => router.push("/naija/cbt")}>New test</Button>
        </div>
      </Card>

      <UpgradeCard reason="Want full-length timed mocks in every subject?" />

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">Review answers</h2>
          <div className="flex flex-wrap gap-1 text-sm">
            {(["all", "wrong", "unanswered", "flagged"] as const).map((f) => (
              <button key={f} onClick={() => setFilter(f)} aria-pressed={filter === f}
                className={`min-h-9 rounded-full px-3 capitalize ${filter === f ? "text-white" : "border border-[var(--border)]"}`}
                style={filter === f ? { background: NAIJA_GREEN } : undefined}>
                {f}
              </button>
            ))}
          </div>
        </div>
        {saveMsg && <div className="mb-3"><Notice tone="info">{saveMsg}</Notice></div>}
        {list.length === 0 && <p className="text-sm text-[var(--muted-foreground)]">Nothing here.</p>}
        <ol className="space-y-4">
          {list.map((q) => {
            const mine = attempt.answers[String(q.id)];
            const right = mine === q.answer;
            return (
              <li key={q.id} className="rounded-xl border border-[var(--border)] p-3">
                <div className="mb-1 flex items-center justify-between text-xs text-[var(--muted-foreground)]">
                  <span>Q{q.number} · {q.subject}{q.topic ? ` · ${q.topic}` : ""}</span>
                  <span className={right ? "font-semibold text-green-700" : "font-semibold text-red-600"}>{right ? "✓ Correct" : mine ? "✗ Wrong" : "— Not answered"}</span>
                </div>
                <MathText text={q.stem} />
                {q.image_url && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={q.image_url} alt="" className="mt-2 max-h-64 rounded-lg" />
                )}
                <ul className="mt-2 space-y-1 text-sm">
                  {Object.entries(q.options).map(([k, v]) => (
                    <li key={k} className={`flex gap-2 rounded-lg px-2 py-1 ${k === q.answer ? "bg-green-600/10 font-medium" : k === mine ? "bg-red-600/10" : ""}`}>
                      <span className="font-bold">{k}.</span><span className="min-w-0 flex-1"><MathText text={v} /></span>
                      {k === q.answer && <span>✓</span>}{k === mine && k !== q.answer && <span>✗</span>}
                    </li>
                  ))}
                </ul>
                {q.explanation && <div className="mt-2 rounded-lg bg-[var(--muted)] p-2 text-sm"><MathText text={q.explanation} /></div>}
                <div className="flex flex-wrap items-center gap-2">
                  <CoachButtons question={q} yourAnswer={mine ?? null} />
                  <button onClick={() => toggleSave(q.id)} className="mt-3 min-h-10 rounded-full border border-[var(--border)] px-3 text-sm">
                    {saved[q.id] ? "★ Saved" : "☆ Save"}
                  </button>
                </div>
              </li>
            );
          })}
        </ol>
      </Card>
      <p className="text-center text-sm"><Link className="underline" href="/naija/cbt">Back to CBT</Link></p>
    </div>
  );
}
