"use client";

import { useTranslations } from "next-intl";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { confBand } from "@/lib/format";
import { cn } from "@/lib/utils";

const FILL = { high: "bg-conf-high", mid: "bg-conf-mid", low: "bg-conf-low", none: "bg-steel-200" } as const;

/** 5 segments; bands >=0.85 / 0.60-0.85 / <0.60. Number only on hover. `null` = no match. */
export function ConfidenceBar({ value, className }: { value: number | null; className?: string }) {
  const t = useTranslations("confidence");
  const band = confBand(value);
  const filled = value === null ? 0 : Math.max(1, Math.round(value * 5));
  const label = value === null ? t("noMatch") : `${t(band === "none" ? "low" : band)} · ${value.toFixed(2)}`;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          tabIndex={0}
          role="img"
          aria-label={label}
          className={cn("inline-flex items-center gap-[2px] align-middle", className)}
        >
          {Array.from({ length: 5 }, (_, i) => (
            <i key={i} className={cn("block h-3 w-[7px]", i < filled ? FILL[band] : "bg-steel-200 dark:bg-ink-700")} />
          ))}
          {value === null && <span className="meta-label ml-2 normal-case tracking-normal">{t("noMatch")}</span>}
        </span>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}

/** First-class empty state for a missing match. */
export function NoMatchCard() {
  const t = useTranslations("confidence");
  return (
    <div className="bg-card p-4">
      <div className="font-display text-xl">{t("noMatchTitle")}</div>
      <p className="mt-1 text-sm text-muted-foreground">{t("noMatchBody")}</p>
    </div>
  );
}
