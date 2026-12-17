"use client";

import { useState } from "react";
import { useNaija } from "@/components/naija/NaijaContext";
import { ErrorBox, Loading, NAIJA_GREEN, PageTitle } from "@/components/naija/ui";
import {
  AiUsageTab, AuditTab, CalendarTab, LessonsTab, OverviewTab, PaymentsTab, QuestionsTab, SettingsTab, StudentsTab,
} from "@/components/naija/admin";

const TABS = [
  ["overview", "Overview"], ["students", "Students"], ["payments", "Payments"], ["questions", "Question bank"],
  ["lessons", "Lessons"], ["calendar", "Exam calendar"], ["settings", "Limits & features"], ["ai", "AI usage"], ["audit", "Audit log"],
] as const;

export default function AdminPage() {
  const { me, loading } = useNaija();
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("overview");
  if (loading) return <Loading />;
  if (!me?.is_admin) return <ErrorBox error="This page is for administrators only." />;
  return (
    <div>
      <PageTitle title="NaijaTutor admin" />
      <div className="-mx-4 mb-4 flex gap-1 overflow-x-auto px-4 pb-1" role="tablist">
        {TABS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
            className={`min-h-10 shrink-0 rounded-full px-3 text-sm ${tab === key ? "font-semibold text-white" : "border border-[var(--border)]"}`}
            style={tab === key ? { background: NAIJA_GREEN } : undefined}>
            {label}
          </button>
        ))}
      </div>
      {tab === "overview" && <OverviewTab />}
      {tab === "students" && <StudentsTab />}
      {tab === "payments" && <PaymentsTab />}
      {tab === "questions" && <QuestionsTab />}
      {tab === "lessons" && <LessonsTab />}
      {tab === "calendar" && <CalendarTab />}
      {tab === "settings" && <SettingsTab />}
      {tab === "ai" && <AiUsageTab />}
      {tab === "audit" && <AuditTab />}
    </div>
  );
}
