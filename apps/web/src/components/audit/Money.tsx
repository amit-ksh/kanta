import { useTranslations } from "next-intl";
import { formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Mono, right-aligned, Indian grouping. Pass `billed` to show billed → payable with a strike. */
export function Money({
  value,
  billed,
  decimals = false,
  className,
}: {
  value: number | string | null;
  billed?: number;
  decimals?: boolean;
  className?: string;
}) {
  const t = useTranslations("common");
  const reduced = billed !== undefined && value !== null && billed !== Number(value);
  return (
    <span className={cn("block text-right font-mono tabular-nums", className)}>
      {reduced && (
        <span className="block text-[11px] text-muted-foreground line-through">{formatINR(billed, decimals)}</span>
      )}
      {value === null ? <span aria-label={t("pending")}>–</span> : formatINR(value, decimals)}
    </span>
  );
}
