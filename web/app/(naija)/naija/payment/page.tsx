"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { naijaApi, type Payment } from "@/lib/naija/api";
import { useNaija } from "@/components/naija/NaijaContext";
import { Button, Card, Loading, Notice, PageTitle } from "@/components/naija/ui";

function PaymentStatus() {
  const params = useSearchParams();
  const reference = params?.get("reference") || params?.get("trxref") || "";
  const { refresh } = useNaija();
  const [payment, setPayment] = useState<Payment | null>(null);
  const [error, setError] = useState("");
  const tries = useRef(0);

  useEffect(() => {
    if (!reference) return;
    let timer: ReturnType<typeof setTimeout>;
    const check = async () => {
      try {
        // Asks OUR server, which asks Paystack. Returning here alone grants nothing.
        const p = await naijaApi.verifyPayment(reference);
        setPayment(p);
        setError("");
        if (p.status === "success") {
          void refresh();
          return;
        }
        if (p.status === "pending" || (p.status === "abandoned" && tries.current < 3)) {
          tries.current += 1;
          if (tries.current < 12) timer = setTimeout(check, 5000);
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : "Could not check the payment.");
        tries.current += 1;
        if (tries.current < 6) timer = setTimeout(check, 5000);
      }
    };
    void check();
    return () => clearTimeout(timer);
  }, [reference, refresh]);

  if (!reference) return <Notice tone="error">No payment reference was given.</Notice>;
  return (
    <div className="mx-auto max-w-lg space-y-4">
      <PageTitle title="Payment status" subtitle={`Reference ${reference}`} />
      {!payment && !error && <Loading label="Confirming your payment with Paystack…" />}
      {error && <Notice tone="warning">{error}</Notice>}
      {payment && (
        <Card className="space-y-3">
          <Notice tone={payment.status === "success" ? "success" : payment.status === "pending" ? "info" : "warning"}>
            <p className="font-semibold">
              {payment.status === "success" ? "Payment successful 🎉" : payment.status === "pending" ? "Payment pending" : "Payment not completed"}
            </p>
            <p>{payment.message}</p>
          </Notice>
          <p className="text-sm">Amount: <strong>{payment.amount_display}</strong></p>
          {payment.status === "success" ? (
            <div className="flex flex-wrap gap-2">
              <a href={naijaApi.receiptUrl(reference)} target="_blank" rel="noopener" className="underline">View / print receipt</a>
              <Link href="/naija" className="underline">Go to dashboard</Link>
            </div>
          ) : payment.status !== "pending" ? (
            <Link href="/naija/upgrade"><Button>Try again</Button></Link>
          ) : (
            <p className="text-xs text-[var(--muted-foreground)]">
              Bank transfers can take a few minutes. You can leave this page; Premium switches on automatically once Paystack confirms.
            </p>
          )}
        </Card>
      )}
    </div>
  );
}

export default function PaymentPage() {
  return (
    <Suspense fallback={<Loading />}>
      <PaymentStatus />
    </Suspense>
  );
}
