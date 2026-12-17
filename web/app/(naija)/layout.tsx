import { Suspense } from "react";
import NaijaShell from "@/components/naija/NaijaShell";

export const metadata = {
  title: "NaijaTutor AI",
  description: "JAMB, WAEC, NECO and Post-UTME practice with an AI tutor.",
};

export default function NaijaLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense>
      <NaijaShell>{children}</NaijaShell>
    </Suspense>
  );
}
