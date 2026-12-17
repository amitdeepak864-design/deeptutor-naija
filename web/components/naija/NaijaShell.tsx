"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { NaijaProvider, useNaija } from "./NaijaContext";
import { NAIJA_GREEN, PlanBadge } from "./ui";

const NAV = [
  { href: "/naija", label: "Home", icon: "🏠" },
  { href: "/naija/cbt", label: "CBT", icon: "📝" },
  { href: "/naija/lessons", label: "Lessons", icon: "📚" },
  { href: "/chat", label: "AI Tutor", icon: "💬" },
  { href: "/naija/account", label: "Account", icon: "👤" },
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/naija") return pathname === "/naija";
  return pathname === href || pathname.startsWith(`${href}/`);
}

function Header() {
  const { me } = useNaija();
  const pathname = usePathname() || "";
  return (
    <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--background)]/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-5xl items-center justify-between gap-3 px-4">
        <Link href="/naija" className="flex items-center gap-2 font-semibold">
          <span
            aria-hidden
            className="flex h-8 w-8 items-center justify-center rounded-lg text-sm font-bold text-white"
            style={{ background: NAIJA_GREEN }}
          >
            NT
          </span>
          <span>
            NaijaTutor <span style={{ color: NAIJA_GREEN }}>AI</span>
          </span>
        </Link>
        <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`rounded-lg px-3 py-2 text-sm ${
                isActive(pathname, item.href) ? "bg-[var(--muted)] font-semibold" : "text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
              }`}
            >
              {item.label}
            </Link>
          ))}
          {me?.is_admin && (
            <Link href="/naija/admin" className="rounded-lg px-3 py-2 text-sm text-[var(--muted-foreground)] hover:bg-[var(--muted)]">
              Admin
            </Link>
          )}
        </nav>
        {me && <PlanBadge plan={me.plan} />}
      </div>
    </header>
  );
}

function BottomNav() {
  const pathname = usePathname() || "";
  // The exam screen has its own controls; keep the bottom of the screen for them.
  if (/^\/naija\/cbt\/[^/]+/.test(pathname)) return null;
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-[var(--border)] bg-[var(--card)] pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      {NAV.map((item) => (
        <Link
          key={item.href}
          href={item.href}
          className="flex min-h-14 flex-col items-center justify-center text-[11px]"
          style={isActive(pathname, item.href) ? { color: NAIJA_GREEN, fontWeight: 600 } : undefined}
        >
          <span aria-hidden className="text-lg leading-none">
            {item.icon}
          </span>
          {item.label}
        </Link>
      ))}
    </nav>
  );
}

export default function NaijaShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "";
  const isPublic = pathname === "/naija/terms";
  return (
    <NaijaProvider requireLogin={!isPublic}>
      <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
        <Header />
        <main className="mx-auto max-w-5xl px-4 pb-28 pt-4 md:pb-10">{children}</main>
        {!isPublic && <BottomNav />}
      </div>
    </NaijaProvider>
  );
}
