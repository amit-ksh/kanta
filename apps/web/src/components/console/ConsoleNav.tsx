"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { useTranslations } from "next-intl";
import { useBills } from "@/hooks/use-bills";
import { cn } from "@/lib/utils";
import { KantaLogo } from "@/components/brand/KantaMark";
import { LocaleToggle } from "@/components/locale-toggle";

const ITEMS = [
  { key: "dashboard", href: "/dashboard", match: ["/dashboard"] },
  { key: "inbox", href: "/inbox", match: ["/inbox"] },
  { key: "audits", href: "/audits/SRR-2611-0457", match: ["/audits"] },
  { key: "approvals", href: "/approvals", match: ["/approvals"] },
  { key: "transporters", href: "/transporters", match: ["/transporters"] },
  { key: "contracts", href: "/contracts", match: ["/contracts"] },
  { key: "trace", href: "/trace/demo", match: ["/trace"] },
  { key: "simulator", href: "/simulator", match: ["/simulator"] },
] as const;

function Brand() {
  const t = useTranslations("brand");
  return (
    <Link href="/" aria-label={`${t("name")} · ${t("tagline")}`} className="block px-5 pb-5">
      <KantaLogo tone="dark" />
    </Link>
  );
}

function SignOut({ user, compact = false }: { user?: { display_name: string }; compact?: boolean }) {
  const t = useTranslations("nav");
  if (!user) return null;
  return (
    <form method="post" action="/auth/logout" className={cn("flex min-w-0", compact ? "items-center gap-2" : "grid gap-2")}>
      <span className="min-w-0">
        {!compact && <span className="meta-label block !text-[#8a8a8a]">{t("signedInAs")}</span>}
        <span className="block truncate text-[13px] text-white" title={user.display_name}>{user.display_name}</span>
      </span>
      <button type="submit" className="shrink-0 border border-[#3a3a3a] px-2 py-1 text-[11px] font-semibold uppercase tracking-[0.08em] text-white hover:bg-sidebar-accent">
        {t("logout")}
      </button>
    </form>
  );
}

export function ConsoleNav({ user }: { user?: { display_name: string } }) {
  const t = useTranslations("nav");
  const pathname = usePathname();
  const mobileNav = useRef<HTMLElement>(null);
  useEffect(() => {
    const nav = mobileNav.current;
    const active = nav?.querySelector<HTMLElement>('[aria-current="page"]');
    if (!nav?.clientWidth || !active) return;
    nav.scrollLeft = active.offsetLeft - (nav.clientWidth - active.offsetWidth) / 2;
  }, [pathname]);
  const { data } = useBills();
  const latestBill = data?.[0];
  const lastRun = data?.find((bill) => bill.run_id)?.run_id;
  const hrefFor = (item: (typeof ITEMS)[number]) => item.key === "audits" && latestBill
    ? `/audits/${encodeURIComponent(latestBill.id)}`
    : item.key === "trace" && lastRun ? `/trace/${encodeURIComponent(lastRun)}` : item.href;
  return (
    <>
      {/* Desktop sidebar */}
      <aside className="hidden h-full w-[200px] shrink-0 flex-col bg-sidebar py-5 text-sidebar-foreground md:flex">
        <Brand />
        <nav aria-label={t("primary")} className="flex-1">
          {ITEMS.map((it, i) => {
            const active = it.match.some((m) => pathname.startsWith(m));
            return (
              <Link
                key={it.key}
                href={hrefFor(it)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "block border-l-[3px] px-5 py-2.5 text-[13px] transition-colors",
                  active
                    ? "border-primary bg-sidebar-accent text-white"
                    : "border-transparent text-[#BDBDBD] hover:bg-sidebar-accent/60 hover:text-white",
                )}
              >
                <b className={cn("font-display mr-2", active ? "text-primary" : "text-[#8a8a8a]")}>
                  {String(i + 1).padStart(2, "0")}/
                </b>
                {t(it.key)}
              </Link>
            );
          })}
        </nav>
        <div className="grid gap-4 px-5">
          <SignOut user={user} />
          <LocaleToggle dark />
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="bg-sidebar text-sidebar-foreground md:hidden">
        <div className="flex items-center justify-between pt-3 pr-4">
          <div className="-mb-2">
            <Brand />
          </div>
          <div className="flex items-center gap-3">
            <SignOut user={user} compact />
            <LocaleToggle dark />
          </div>
        </div>
        <nav ref={mobileNav} aria-label={t("primary")} className="relative flex overflow-x-auto">
          {ITEMS.map((it, i) => {
            const active = it.match.some((m) => pathname.startsWith(m));
            return (
              <Link
                key={it.key}
                href={hrefFor(it)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "shrink-0 border-b-[3px] px-4 py-2.5 text-[13px]",
                  active ? "border-primary text-white" : "border-transparent text-[#BDBDBD]",
                )}
              >
                <b className="font-display mr-1.5 text-primary">{String(i + 1).padStart(2, "0")}/</b>
                {t(it.key)}
              </Link>
            );
          })}
        </nav>
      </header>
    </>
  );
}
