"use client";

import { useCallback, useEffect, useState } from "react";
import { naijaApi } from "@/lib/naija/api";
import { dateTime, naira, shortDate } from "@/lib/naija/format";
import { Button, Card, ErrorBox, Field, Loading, MathText, Notice, PlanBadge, inputClass } from "./ui";

type Row = Record<string, any>;

function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    fn().then((d) => { setError(""); setData(d); }).catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(reload, [reload]);
  return { data, error, reload };
}

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <Card>
      <p className="text-xs text-[var(--muted-foreground)]">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
    </Card>
  );
}

function Table({ head, children }: { head: string[]; children: React.ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-[var(--border)]">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead className="bg-[var(--muted)] text-xs text-[var(--muted-foreground)]">
          <tr>{head.map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-[var(--border)]">{children}</tbody>
      </table>
    </div>
  );
}

// ── overview ─────────────────────────────────────────────────────────────

export function OverviewTab() {
  const { data, error, reload } = useLoad(() => naijaApi.admin.overview());
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <Loading />;
  const p = data.payments || {};
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Students" value={data.students_total} />
        <Stat label="Premium" value={data.premium_students} />
        <Stat label="Free demo" value={data.demo_students} />
        <Stat label="Sign-ups (7 days)" value={data.signups_last_7_days} />
        <Stat label="Revenue" value={naira(data.revenue_kobo)} />
        <Stat label="Pending payments" value={p.pending?.count ?? 0} />
        <Stat label="Failed payments" value={(p.failed?.count ?? 0) + (p.abandoned?.count ?? 0)} />
        <Stat label="AI questions today" value={data.ai_questions_today} />
        <Stat label="CBT questions today" value={data.cbt_questions_today} />
        <Stat label="CBT attempts (all time)" value={data.cbt_attempts_total} />
        <Stat label="Published questions" value={data.published_questions} />
      </div>
      <Card>
        <h2 className="mb-2 font-semibold">Revenue by day</h2>
        {data.revenue_by_day.length === 0 ? <p className="text-sm text-[var(--muted-foreground)]">No successful payments yet.</p> : (
          <Table head={["Day", "Payments", "Amount"]}>
            {data.revenue_by_day.map((r: Row) => (
              <tr key={r.day}><td className="px-3 py-2">{r.day}</td><td className="px-3 py-2">{r.payments}</td><td className="px-3 py-2">{naira(r.kobo)}</td></tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  );
}

// ── students ─────────────────────────────────────────────────────────────

export function StudentsTab() {
  const [q, setQ] = useState("");
  const [plan, setPlan] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const { data, error, reload } = useLoad(() => naijaApi.admin.students(q, plan, page), [q, plan, page]);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <input className={`${inputClass} max-w-xs`} placeholder="Search name, username, email, phone" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <select className={`${inputClass} max-w-[10rem]`} value={plan} onChange={(e) => { setPlan(e.target.value); setPage(1); }}>
          <option value="">All plans</option><option value="premium">Premium</option><option value="demo">Free demo</option>
        </select>
      </div>
      {error && <ErrorBox error={error} onRetry={reload} />}
      {!data ? <Loading /> : (
        <>
          <p className="text-sm text-[var(--muted-foreground)]">{data.total} students</p>
          <Table head={["Student", "Exam", "Plan", "AI today", "Joined", ""]}>
            {data.items.map((s: Row) => (
              <tr key={s.user_id}>
                <td className="px-3 py-2"><b>{s.full_name || s.username}</b><span className="block text-xs text-[var(--muted-foreground)]">{s.username} · {s.email || s.phone}</span></td>
                <td className="px-3 py-2">{s.exam_category}</td>
                <td className="px-3 py-2"><PlanBadge plan={s.plan} />{s.premium_source === "admin" && <span className="ml-1 text-xs">(manual)</span>}</td>
                <td className="px-3 py-2">{s.ai_questions_today}</td>
                <td className="px-3 py-2">{shortDate(s.created_at)}</td>
                <td className="px-3 py-2"><button className="underline" onClick={() => setSelected(s.user_id)}>Open</button></td>
              </tr>
            ))}
          </Table>
          <div className="flex gap-2">
            <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
            <Button variant="outline" disabled={page * 50 >= data.total} onClick={() => setPage(page + 1)}>Next</Button>
          </div>
        </>
      )}
      {selected && <StudentDetail id={selected} onClose={() => { setSelected(null); reload(); }} />}
    </div>
  );
}

function StudentDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error, reload } = useLoad(() => naijaApi.admin.student(id), [id]);
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const premium = data?.entitlement?.status === "active";
  const change = async (active: boolean) => {
    setMsg(null);
    try {
      await naijaApi.admin.setPremium(id, active, reason);
      setReason("");
      setMsg({ tone: "success", text: active ? "Premium granted." : "Premium revoked." });
      reload();
    } catch (e) {
      setMsg({ tone: "error", text: e instanceof Error ? e.message : "Failed" });
    }
  };
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-[var(--overlay)]" role="dialog" aria-modal="true">
      <div className="h-full w-full max-w-xl overflow-y-auto bg-[var(--background)] p-4 shadow-xl">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Student</h2>
          <Button variant="ghost" onClick={onClose}>Close ✕</Button>
        </div>
        {error && <ErrorBox error={error} />}
        {!data ? <Loading /> : (
          <div className="space-y-3 text-sm">
            <Card>
              <p className="text-base font-semibold">{data.profile.full_name || data.user.username}</p>
              <p className="text-[var(--muted-foreground)]">{data.user.username} · {data.profile.email} · {data.profile.phone}</p>
              <p>Exam: {data.profile.exam_category} · Subjects: {(data.profile.subjects || []).join(", ")}</p>
              {data.profile.guardian_name && <p>Guardian: {data.profile.guardian_name} ({data.profile.guardian_email || data.profile.guardian_phone})</p>}
              <p className="mt-2">Plan: <PlanBadge plan={premium ? "premium" : "demo"} /> {data.entitlement && <span className="text-xs">({data.entitlement.source}, {dateTime(data.entitlement.granted_at)})</span>}</p>
            </Card>
            <Card className="space-y-2">
              <p className="font-semibold">{premium ? "Revoke Premium" : "Grant Premium manually"}</p>
              <Field label="Reason (required, kept in the audit log)">
                <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Paid by bank transfer, receipt #123" />
              </Field>
              {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
              <Button variant={premium ? "danger" : "primary"} disabled={reason.trim().length < 5} onClick={() => change(!premium)}>
                {premium ? "Revoke Premium" : "Grant Premium"}
              </Button>
            </Card>
            <Card>
              <p className="mb-1 font-semibold">Payments</p>
              {data.payments.length === 0 ? <p className="text-[var(--muted-foreground)]">None</p> : data.payments.map((p: Row) => (
                <p key={p.reference}>{p.reference} · {p.amount_display} · {p.status} · {dateTime(p.created_at)}</p>
              ))}
            </Card>
            <Card>
              <p className="mb-1 font-semibold">Recent CBT</p>
              {data.cbt.length === 0 ? <p className="text-[var(--muted-foreground)]">None</p> : data.cbt.map((a: Row) => (
                <p key={a.id}>{a.exam_name} · {a.subjects.join(", ")} · {a.status === "submitted" ? `${a.score_percent}%` : "in progress"} · {dateTime(a.started_at)}</p>
              ))}
            </Card>
            <Card>
              <p className="mb-1 font-semibold">Audit</p>
              {data.audit.length === 0 ? <p className="text-[var(--muted-foreground)]">None</p> : data.audit.map((a: Row) => (
                <p key={a.id}>{dateTime(a.created_at)} · {a.actor_name} · {a.action} · {a.reason}</p>
              ))}
            </Card>
          </div>
        )}
      </div>
    </div>
  );
}

// ── payments ─────────────────────────────────────────────────────────────

export function PaymentsTab() {
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [msg, setMsg] = useState("");
  const { data, error, reload } = useLoad(() => naijaApi.admin.payments(status, q), [status, q]);
  const reverify = async (ref: string) => {
    setMsg("");
    try {
      const p = await naijaApi.admin.reverify(ref);
      setMsg(`${ref}: ${p.status}`);
      reload();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Failed");
    }
  };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <select className={`${inputClass} max-w-[10rem]`} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option><option value="success">Successful</option><option value="pending">Pending</option>
          <option value="failed">Failed</option><option value="abandoned">Abandoned</option>
        </select>
        <input className={`${inputClass} max-w-xs`} placeholder="Reference, email or username" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {msg && <Notice>{msg}</Notice>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {!data ? <Loading /> : (
        <Table head={["Reference", "Student", "Amount", "Status", "Paid by", "Created", ""]}>
          {data.items.map((p: Row) => (
            <tr key={p.reference}>
              <td className="px-3 py-2 font-mono text-xs">{p.reference}{p.receipt_number && <span className="block">{p.receipt_number}</span>}</td>
              <td className="px-3 py-2">{p.username}<span className="block text-xs text-[var(--muted-foreground)]">{p.payer_email}</span></td>
              <td className="px-3 py-2">{naira(p.amount_kobo)}</td>
              <td className="px-3 py-2 capitalize">{p.status}{p.gateway_response && <span className="block text-xs text-[var(--muted-foreground)]">{p.gateway_response}</span>}</td>
              <td className="px-3 py-2">{p.paid_by}{p.guardian_name ? ` (${p.guardian_name})` : ""}</td>
              <td className="px-3 py-2">{dateTime(p.created_at)}</td>
              <td className="px-3 py-2">
                {p.status !== "success" ? <button className="underline" onClick={() => reverify(p.reference)}>Re-check with Paystack</button>
                  : <a className="underline" href={naijaApi.receiptUrl(p.reference)} target="_blank" rel="noopener">Receipt</a>}
              </td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  );
}

// ── question bank ────────────────────────────────────────────────────────

const EMPTY_Q = {
  exam: "JAMB", subject: "", topic: "", year: "", stem: "", options: { A: "", B: "", C: "", D: "" } as Record<string, string>,
  answer: "A", explanation: "", image_url: "", difficulty: "medium", is_demo: false, source: "original", license_note: "", status: "published",
};

export function QuestionsTab() {
  const [filters, setFilters] = useState({ exam: "", subject: "", q: "", status: "", page: 1 });
  const { data, error, reload } = useLoad(() => naijaApi.admin.questions(filters), [JSON.stringify(filters)]);
  const [editing, setEditing] = useState<{ id?: number; q: typeof EMPTY_Q } | null>(null);
  const [importing, setImporting] = useState(false);
  return (
    <div className="space-y-3">
      <Notice tone="info">Use only original, licensed or authorised questions. Past-paper years require a licence note.</Notice>
      <div className="flex flex-wrap gap-2">
        <select className={`${inputClass} max-w-[9rem]`} value={filters.exam} onChange={(e) => setFilters({ ...filters, exam: e.target.value, page: 1 })}>
          <option value="">All exams</option>{["JAMB", "WAEC", "NECO", "POST_UTME", "GENERAL"].map((x) => <option key={x}>{x}</option>)}
        </select>
        <input className={`${inputClass} max-w-[12rem]`} placeholder="Subject" value={filters.subject} onChange={(e) => setFilters({ ...filters, subject: e.target.value, page: 1 })} />
        <input className={`${inputClass} max-w-xs`} placeholder="Search text" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value, page: 1 })} />
        <Button onClick={() => setEditing({ q: { ...EMPTY_Q, options: { ...EMPTY_Q.options } } })}>+ New question</Button>
        <Button variant="outline" onClick={() => setImporting(true)}>Bulk import</Button>
      </div>
      {error && <ErrorBox error={error} onRetry={reload} />}
      {!data ? <Loading /> : (
        <>
          <p className="text-sm text-[var(--muted-foreground)]">{data.total} questions</p>
          <Table head={["Question", "Exam / subject", "Answer", "Free", "Status", ""]}>
            {data.items.map((q: Row) => (
              <tr key={q.id}>
                <td className="max-w-md px-3 py-2"><span className="line-clamp-2">{q.stem}</span></td>
                <td className="px-3 py-2">{q.exam} · {q.subject}<span className="block text-xs text-[var(--muted-foreground)]">{q.topic}{q.year ? ` · ${q.year}` : ""}</span></td>
                <td className="px-3 py-2">{q.answer}</td>
                <td className="px-3 py-2">{q.is_demo ? "Yes" : ""}</td>
                <td className="px-3 py-2">{q.status}</td>
                <td className="px-3 py-2">
                  <button className="underline" onClick={() => setEditing({ id: q.id, q: { ...EMPTY_Q, ...q, year: q.year ? String(q.year) : "", options: typeof q.options === "string" ? JSON.parse(q.options) : q.options } })}>Edit</button>
                </td>
              </tr>
            ))}
          </Table>
          <div className="flex gap-2">
            <Button variant="outline" disabled={filters.page <= 1} onClick={() => setFilters({ ...filters, page: filters.page - 1 })}>Previous</Button>
            <Button variant="outline" disabled={filters.page * 50 >= data.total} onClick={() => setFilters({ ...filters, page: filters.page + 1 })}>Next</Button>
          </div>
        </>
      )}
      {editing && <QuestionEditor initial={editing.q} id={editing.id} onClose={() => { setEditing(null); reload(); }} />}
      {importing && <ImportDialog onClose={() => { setImporting(false); reload(); }} />}
    </div>
  );
}

function QuestionEditor({ initial, id, onClose }: { initial: typeof EMPTY_Q; id?: number; onClose: () => void }) {
  const [q, setQ] = useState(initial);
  const [error, setError] = useState("");
  const set = (k: string, v: unknown) => setQ((cur) => ({ ...cur, [k]: v }));
  const letters = Object.keys(q.options);
  const save = async () => {
    setError("");
    try {
      const options = Object.fromEntries(Object.entries(q.options).filter(([, v]) => v.trim()));
      await naijaApi.admin.saveQuestion({ ...q, options, year: q.year ? Number(q.year) : null }, id);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save");
    }
  };
  const remove = async () => {
    if (!id || !window.confirm("Delete this question? Questions already used in tests are archived instead.")) return;
    await naijaApi.admin.deleteQuestion(id);
    onClose();
  };
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-[var(--overlay)]" role="dialog" aria-modal="true">
      <div className="h-full w-full max-w-2xl space-y-3 overflow-y-auto bg-[var(--background)] p-4">
        <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">{id ? "Edit question" : "New question"}</h2><Button variant="ghost" onClick={onClose}>Close ✕</Button></div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Exam"><select className={inputClass} value={q.exam} onChange={(e) => set("exam", e.target.value)}>{["JAMB", "WAEC", "NECO", "POST_UTME", "GENERAL"].map((x) => <option key={x}>{x}</option>)}</select></Field>
          <Field label="Subject"><input className={inputClass} value={q.subject} onChange={(e) => set("subject", e.target.value)} /></Field>
          <Field label="Topic"><input className={inputClass} value={q.topic} onChange={(e) => set("topic", e.target.value)} /></Field>
        </div>
        <Field label="Question" hint="Markdown. Maths with $...$, e.g. $x^2 + 3x$"><textarea className={`${inputClass} min-h-28`} value={q.stem} onChange={(e) => set("stem", e.target.value)} /></Field>
        {q.stem && <Card><p className="mb-1 text-xs text-[var(--muted-foreground)]">Preview</p><MathText text={q.stem} /></Card>}
        <Field label="Image or diagram URL (https:// or /path)"><input className={inputClass} value={q.image_url} onChange={(e) => set("image_url", e.target.value)} /></Field>
        {letters.map((l) => (
          <Field key={l} label={`Option ${l}`}>
            <input className={inputClass} value={q.options[l]} onChange={(e) => set("options", { ...q.options, [l]: e.target.value })} />
          </Field>
        ))}
        {letters.length < 5 && <Button variant="outline" onClick={() => set("options", { ...q.options, E: "" })}>+ Option E</Button>}
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Correct answer"><select className={inputClass} value={q.answer} onChange={(e) => set("answer", e.target.value)}>{letters.map((l) => <option key={l}>{l}</option>)}</select></Field>
          <Field label="Difficulty"><select className={inputClass} value={q.difficulty} onChange={(e) => set("difficulty", e.target.value)}><option>easy</option><option>medium</option><option>hard</option></select></Field>
          <Field label="Status"><select className={inputClass} value={q.status} onChange={(e) => set("status", e.target.value)}><option>published</option><option>draft</option><option>archived</option></select></Field>
        </div>
        <Field label="Explanation"><textarea className={`${inputClass} min-h-24`} value={q.explanation} onChange={(e) => set("explanation", e.target.value)} /></Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Source"><select className={inputClass} value={q.source} onChange={(e) => set("source", e.target.value)}><option value="original">Original</option><option value="licensed">Licensed</option><option value="authorised">Authorised</option></select></Field>
          <Field label="Year (licensed only)"><input className={inputClass} inputMode="numeric" value={q.year} onChange={(e) => set("year", e.target.value)} /></Field>
          <label className="flex items-center gap-2 pt-7 text-sm"><input type="checkbox" className="h-5 w-5" checked={q.is_demo} onChange={(e) => set("is_demo", e.target.checked)} /> Free in demo</label>
        </div>
        {q.source !== "original" && <Field label="Licence / permission note"><input className={inputClass} value={q.license_note} onChange={(e) => set("license_note", e.target.value)} /></Field>}
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex gap-2"><Button onClick={save}>Save</Button>{id && <Button variant="danger" onClick={remove}>Delete</Button>}</div>
      </div>
    </div>
  );
}

function ImportDialog({ onClose }: { onClose: () => void }) {
  const [format, setFormat] = useState<"json" | "csv">("csv");
  const [content, setContent] = useState("");
  const [result, setResult] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const run = async (dry: boolean) => {
    setError("");
    try {
      setResult(await naijaApi.admin.importQuestions({ format, content, dry_run: dry }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import failed");
    }
  };
  const onFile = async (f: File | undefined) => {
    if (!f) return;
    setFormat(f.name.toLowerCase().endsWith(".json") ? "json" : "csv");
    setContent(await f.text());
  };
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-[var(--overlay)]" role="dialog" aria-modal="true">
      <div className="h-full w-full max-w-2xl space-y-3 overflow-y-auto bg-[var(--background)] p-4">
        <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">Bulk import</h2><Button variant="ghost" onClick={onClose}>Close ✕</Button></div>
        <p className="text-sm text-[var(--muted-foreground)]">
          CSV columns: <code>exam, subject, topic, year, stem, option_a, option_b, option_c, option_d, option_e, answer, explanation, image_url, difficulty, is_demo, source, license_note, status</code>.
          JSON: a list of objects with <code>options</code> as {"{A: ..., B: ...}"}. Nothing is imported if any row has an error. Up to 2,000 rows.
        </p>
        <input type="file" accept=".csv,.json,text/csv,application/json" onChange={(e) => onFile(e.target.files?.[0])} />
        <textarea className={`${inputClass} min-h-48 font-mono text-xs`} value={content} onChange={(e) => setContent(e.target.value)} placeholder="…or paste CSV / JSON here" />
        <div className="flex gap-2">
          <Button variant="outline" disabled={!content} onClick={() => run(true)}>Check (dry run)</Button>
          <Button disabled={!content} onClick={() => run(false)}>Import</Button>
        </div>
        {error && <Notice tone="error">{error}</Notice>}
        {result && (
          <Notice tone={result.errors.length ? "warning" : "success"}>
            <p>{result.dry_run ? "Dry run: " : ""}{result.valid} valid, {result.imported} imported.</p>
            {result.errors.length > 0 && <ul className="mt-1 list-disc pl-5">{result.errors.map((e: Row) => <li key={e.row}>Row {e.row}: {e.error}</li>)}</ul>}
          </Notice>
        )}
      </div>
    </div>
  );
}

// ── lessons ──────────────────────────────────────────────────────────────

export function LessonsTab() {
  const { data, error, reload } = useLoad(() => naijaApi.lessons());
  const [editing, setEditing] = useState<{ id?: number; l: Row } | null>(null);
  const [msg, setMsg] = useState("");
  const open = async (id?: number) => {
    if (!id) return setEditing({ l: { subject: "", topic: "", title: "", exam: "GENERAL", body: "", is_demo: false, status: "published" } });
    const full = await naijaApi.lesson(id);
    setEditing({ id, l: full as Row });
  };
  const save = async () => {
    if (!editing) return;
    try {
      await naijaApi.admin.saveLesson(editing.l, editing.id);
      setEditing(null);
      setMsg("Lesson saved.");
      reload();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Could not save");
    }
  };
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-3">
      <Button onClick={() => open()}>+ New lesson</Button>
      {msg && <Notice>{msg}</Notice>}
      <Table head={["Title", "Subject", "Free", ""]}>
        {data.map((l) => (
          <tr key={l.id}><td className="px-3 py-2">{l.title}</td><td className="px-3 py-2">{l.subject}</td><td className="px-3 py-2">{l.is_demo ? "Yes" : ""}</td>
            <td className="px-3 py-2"><button className="underline" onClick={() => open(l.id)}>Edit</button></td></tr>
        ))}
      </Table>
      {editing && (
        <div className="fixed inset-0 z-50 flex justify-end bg-[var(--overlay)]" role="dialog" aria-modal="true">
          <div className="h-full w-full max-w-2xl space-y-3 overflow-y-auto bg-[var(--background)] p-4">
            <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">Lesson</h2><Button variant="ghost" onClick={() => setEditing(null)}>Close ✕</Button></div>
            {(["title", "subject", "topic", "exam"] as const).map((k) => (
              <Field key={k} label={k[0].toUpperCase() + k.slice(1)}>
                <input className={inputClass} value={editing.l[k] ?? ""} onChange={(e) => setEditing({ ...editing, l: { ...editing.l, [k]: e.target.value } })} />
              </Field>
            ))}
            <Field label="Body (Markdown, maths with $...$)">
              <textarea className={`${inputClass} min-h-72 font-mono text-xs`} value={editing.l.body ?? ""} onChange={(e) => setEditing({ ...editing, l: { ...editing.l, body: e.target.value } })} />
            </Field>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-5 w-5" checked={Boolean(editing.l.is_demo)} onChange={(e) => setEditing({ ...editing, l: { ...editing.l, is_demo: e.target.checked } })} /> Free in demo</label>
            <Button onClick={save}>Save lesson</Button>
          </div>
        </div>
      )}
    </div>
  );
}

// ── calendar ─────────────────────────────────────────────────────────────

const EMPTY_EVENT = { exam: "JAMB", title: "", starts_on: "", ends_on: "", details: "", source_url: "", confirmed: false };

export function CalendarTab() {
  const { data, error, reload } = useLoad(() => naijaApi.calendar());
  const [editing, setEditing] = useState<{ id?: number; e: Row } | null>(null);
  const [msg, setMsg] = useState("");
  const save = async () => {
    if (!editing) return;
    try {
      await naijaApi.admin.saveEvent(editing.e, editing.id);
      setEditing(null);
      setMsg("Saved. Students see the change immediately.");
      reload();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Could not save");
    }
  };
  const remove = async (id: number) => {
    if (!window.confirm("Delete this event?")) return;
    await naijaApi.admin.deleteEvent(id);
    reload();
  };
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-3">
      <Notice tone="info">Exam dates, registration windows and cut-off marks change every year. Edit them here; no code change is needed.</Notice>
      <Button onClick={() => setEditing({ e: { ...EMPTY_EVENT } })}>+ New event</Button>
      {msg && <Notice>{msg}</Notice>}
      {editing && (
        <Card className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Exam"><select className={inputClass} value={editing.e.exam} onChange={(ev) => setEditing({ ...editing, e: { ...editing.e, exam: ev.target.value } })}>{["JAMB", "WAEC", "NECO", "POST_UTME", "GENERAL"].map((x) => <option key={x}>{x}</option>)}</select></Field>
            <Field label="Title"><input className={inputClass} value={editing.e.title} onChange={(ev) => setEditing({ ...editing, e: { ...editing.e, title: ev.target.value } })} /></Field>
            <Field label="Starts"><input type="date" className={inputClass} value={editing.e.starts_on} onChange={(ev) => setEditing({ ...editing, e: { ...editing.e, starts_on: ev.target.value } })} /></Field>
            <Field label="Ends"><input type="date" className={inputClass} value={editing.e.ends_on} onChange={(ev) => setEditing({ ...editing, e: { ...editing.e, ends_on: ev.target.value } })} /></Field>
          </div>
          <Field label="Details"><textarea className={`${inputClass} min-h-20`} value={editing.e.details} onChange={(ev) => setEditing({ ...editing, e: { ...editing.e, details: ev.target.value } })} /></Field>
          <Field label="Official source link (https://)"><input className={inputClass} value={editing.e.source_url} onChange={(ev) => setEditing({ ...editing, e: { ...editing.e, source_url: ev.target.value } })} /></Field>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-5 w-5" checked={editing.e.confirmed} onChange={(ev) => setEditing({ ...editing, e: { ...editing.e, confirmed: ev.target.checked } })} /> Confirmed by the official body</label>
          <div className="flex gap-2"><Button onClick={save}>Save</Button><Button variant="ghost" onClick={() => setEditing(null)}>Cancel</Button></div>
        </Card>
      )}
      <Table head={["Event", "Dates", "Status", ""]}>
        {data.map((e) => (
          <tr key={e.id}>
            <td className="px-3 py-2"><b>{e.title}</b><span className="block text-xs text-[var(--muted-foreground)]">{e.exam}</span></td>
            <td className="px-3 py-2">{e.starts_on ? shortDate(e.starts_on) : "TBA"}{e.ends_on ? ` – ${shortDate(e.ends_on)}` : ""}</td>
            <td className="px-3 py-2">{e.confirmed ? "Confirmed" : "Unconfirmed"}</td>
            <td className="px-3 py-2 space-x-3">
              <button className="underline" onClick={() => setEditing({ id: e.id, e: { ...EMPTY_EVENT, ...e } })}>Edit</button>
              <button className="underline text-red-600" onClick={() => remove(e.id)}>Delete</button>
            </td>
          </tr>
        ))}
      </Table>
    </div>
  );
}

// ── settings ─────────────────────────────────────────────────────────────

const LABELS: Record<string, string> = {
  ai_questions_per_day: "AI questions per day",
  cbt_questions_per_day: "CBT questions per day",
  cbt_questions_total: "CBT questions in total (demo)",
  cbt_attempts_total: "CBT attempts in total (demo)",
  cbt_max_questions_per_attempt: "Max questions per test",
  device_ai_questions_per_day: "AI questions per device per day",
  network_ai_questions_per_day: "AI questions per network per day",
  open: "Sign-ups open",
  max_per_network_per_day: "Sign-ups per network per day",
  max_per_device_per_day: "Sign-ups per device per day",
  premium_lessons: "Lock non-free lessons behind Premium",
  theory_marking: "AI theory marking",
  study_plan: "Study plans",
  admission_guidance: "Admission guidance",
};

export function SettingsTab() {
  const { data, error, reload } = useLoad(() => naijaApi.admin.settings());
  const [edited, setDraft] = useState<Row | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <Loading />;
  const draft: Row = edited ?? data.settings;
  const setVal = (section: string, key: string, value: unknown) => setDraft({ ...draft, [section]: { ...draft[section], [key]: value } });
  const save = async () => {
    setMsg(null);
    try {
      await naijaApi.admin.saveSettings(draft);
      setMsg({ tone: "success", text: "Saved. New limits apply immediately." });
      setDraft(null);
      reload();
    } catch (e) {
      setMsg({ tone: "error", text: e instanceof Error ? e.message : "Could not save" });
    }
  };
  return (
    <div className="space-y-3">
      {!data.payments_configured && <Notice tone="warning">Paystack keys are not set on the server (PAYSTACK_SECRET_KEY). Students cannot pay yet.</Notice>}
      <p className="text-sm">Premium price: <b>{naira(data.premium_price_kobo)}</b> (set by NAIJATUTOR_PREMIUM_PRICE_KOBO on the server).</p>
      {(["demo", "premium", "signup", "features"] as const).map((section) => (
        <Card key={section}>
          <h2 className="mb-3 font-semibold capitalize">{section === "demo" ? "Free demo limits" : section === "premium" ? "Premium fair use" : section}</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {Object.entries(draft[section] ?? {}).map(([key, value]) =>
              typeof value === "boolean" ? (
                <label key={key} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" className="h-5 w-5" checked={value} onChange={(e) => setVal(section, key, e.target.checked)} />{LABELS[key] ?? key}
                </label>
              ) : typeof value === "number" ? (
                <Field key={key} label={LABELS[key] ?? key}>
                  <input className={inputClass} type="number" min={0} value={value} onChange={(e) => setVal(section, key, Number(e.target.value))} />
                </Field>
              ) : null,
            )}
          </div>
        </Card>
      ))}
      <Card>
        <h2 className="mb-2 font-semibold">AI model for students</h2>
        <p className="mb-2 text-xs text-[var(--muted-foreground)]">Leave both boxes empty (recommended): students automatically use the AI model you set up in Settings. Fill them in only to give students a different model.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Profile id"><input className={inputClass} value={draft.student_model_grant?.profile_id ?? ""} onChange={(e) => setVal("student_model_grant", "profile_id", e.target.value)} /></Field>
          <Field label="Model ids (comma separated)"><input className={inputClass} value={(draft.student_model_grant?.model_ids ?? []).join(", ")} onChange={(e) => setVal("student_model_grant", "model_ids", e.target.value.split(",").map((s) => s.trim()).filter(Boolean))} /></Field>
        </div>
      </Card>
      {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
      <Button onClick={save}>Save settings</Button>
    </div>
  );
}

// ── AI usage & audit ─────────────────────────────────────────────────────

export function AiUsageTab() {
  const { data, error, reload } = useLoad(() => naijaApi.admin.aiUsage());
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <Loading />;
  const days: Record<string, Row> = {};
  for (const r of data.by_day) (days[r.day] ??= { day: r.day })[r.kind] = r.total;
  return (
    <div className="space-y-4">
      <Card>
        <h2 className="mb-2 font-semibold">Daily usage since {data.since}</h2>
        <Table head={["Day", "AI questions", "CBT questions"]}>
          {Object.values(days).map((d) => (
            <tr key={d.day}><td className="px-3 py-2">{d.day}</td><td className="px-3 py-2">{d.ai_question ?? 0}</td><td className="px-3 py-2">{d.cbt_question ?? 0}</td></tr>
          ))}
        </Table>
      </Card>
      <Card>
        <h2 className="mb-2 font-semibold">Top AI users</h2>
        <Table head={["Student", "AI questions"]}>
          {data.top_users.map((u: Row) => <tr key={u.user_id}><td className="px-3 py-2">{u.username ?? u.user_id}</td><td className="px-3 py-2">{u.total}</td></tr>)}
        </Table>
      </Card>
    </div>
  );
}

export function AuditTab() {
  const { data, error, reload } = useLoad(() => naijaApi.admin.audit());
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <Loading />;
  return (
    <Table head={["When", "Who", "Action", "Student", "Reason"]}>
      {data.map((a) => (
        <tr key={a.id}>
          <td className="px-3 py-2">{dateTime(a.created_at)}</td><td className="px-3 py-2">{a.actor_name}</td>
          <td className="px-3 py-2">{a.action}</td><td className="px-3 py-2 font-mono text-xs">{a.target_user_id}</td><td className="px-3 py-2">{a.reason}</td>
        </tr>
      ))}
    </Table>
  );
}
