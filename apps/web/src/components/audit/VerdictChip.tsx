"use client";

import { Check, CircleHelp, Minus, Pause, X, type LucideIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import { cn } from "@/lib/utils";
import type { Verdict } from "@/lib/mock";

const STYLE: Record<Verdict, { cls: string; Icon: LucideIcon }> = {
  approve: { cls: "text-approve bg-approve-bg", Icon: Check },
  reduce: { cls: "text-reduce bg-reduce-bg", Icon: Minus },
  dispute: { cls: "text-dispute bg-dispute-bg", Icon: X },
  hold: { cls: "text-hold bg-hold-bg", Icon: Pause },
  ask: { cls: "text-ask bg-ask-bg", Icon: CircleHelp },
};

/** Verdict = colour + icon + label. Never colour alone. */
export function VerdictChip({ verdict, count, className }: { verdict: Verdict; count?: number; className?: string }) {
  const t = useTranslations("verdict");
  const { cls, Icon } = STYLE[verdict];
  return (
    <span
      className={cn(
        "inline-flex h-[22px] items-center gap-1.5 border-l-[3px] border-current pr-2 pl-1.5 text-[11px] font-bold uppercase tracking-[0.06em] whitespace-nowrap",
        cls,
        className,
      )}
    >
      <Icon aria-hidden="true" className="size-3" strokeWidth={3} />
      {t(verdict)}
      {count != null && <span className="font-mono">{count}</span>}
    </span>
  );
}
