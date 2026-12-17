"use client";

import { useEffect, useState } from "react";
import { naijaApi } from "@/lib/naija/api";
import { Card, ErrorBox, Loading, MathText } from "@/components/naija/ui";

export default function TermsPage() {
  const [doc, setDoc] = useState<{ terms: string; privacy: string } | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    naijaApi.terms().then(setDoc).catch((e) => setError(e.message));
  }, []);
  if (error) return <ErrorBox error={error} />;
  if (!doc) return <Loading />;
  return (
    <div className="space-y-4">
      <Card><MathText text={doc.terms} /></Card>
      <Card><MathText text={doc.privacy} /></Card>
    </div>
  );
}
