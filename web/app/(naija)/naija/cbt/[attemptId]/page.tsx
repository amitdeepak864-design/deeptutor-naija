"use client";

import { useParams } from "next/navigation";
import CbtExam from "@/components/naija/CbtExam";

export default function CbtAttemptPage() {
  const params = useParams<{ attemptId: string }>();
  const id = String(params?.attemptId ?? "");
  return id ? <CbtExam attemptId={id} /> : null;
}
