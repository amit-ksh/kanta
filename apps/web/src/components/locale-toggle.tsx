"use client";

import { useLocale } from "next-intl";
import { useRouter } from "next/navigation";
import { setLocale } from "@/app/actions";
import { cn } from "@/lib/utils";

/** EN / हिं toggle. Stores the locale in a cookie (server action) read by src/i18n/request.ts. */
export function LocaleToggle({ dark = false, className }: { dark?: boolean; className?: string }) {
  const locale = useLocale();
  const router = useRouter();
  const set = async (l: "en" | "hi") => {
    await setLocale(l);
    router.refresh();
  };
  const btn = (l: "en" | "hi", label: string) => (
    <button
      type="button"
      onClick={() => set(l)}
      aria-pressed={locale === l}
      lang={l}
      className={cn(
        "px-2 py-1 text-[11px] font-semibold uppercase tracking-[0.08em] transition-colors",
        locale === l
          ? dark
            ? "bg-white text-ink"
            : "bg-ink text-white"
          : dark
            ? "text-[#BDBDBD] hover:text-white"
            : "text-muted-foreground hover:text-foreground",
      )}
    >
      {label}
    </button>
  );
  return (
    <div className={cn("inline-flex", className)} role="group" aria-label="Language">
      {btn("en", "EN")}
      {btn("hi", "हिं")}
    </div>
  );
}
