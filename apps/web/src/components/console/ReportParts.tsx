import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { KpiTile, Money, VerdictChip } from "@/components/audit";
import type { VerdictCounts } from "@/lib/api";
import { cn } from "@/lib/utils";

export function AuditLink({ id, billNo }: { id: string; billNo: string | null }) {
  return <Link href={`/audits/${encodeURIComponent(id)}`} className="inline-flex items-center gap-1 break-all font-mono font-semibold underline underline-offset-4 hover:text-[var(--signal-700)]">
    {billNo ?? id}<ArrowUpRight aria-hidden="true" className="size-3 shrink-0" />
  </Link>;
}

export function ReportMoney({ amount }: { amount: string }) {
  return <Money value={amount} decimals />;
}

export function MoneyTile({ amount, label, signal, className }: { amount: string; label: string; signal?: boolean; className?: string }) {
  return <KpiTile value={<Money value={amount} className="text-center text-[clamp(1rem,12cqw,1.65rem)] [overflow-wrap:anywhere]" decimals />} label={label} signal={signal} className={cn("px-3 [container-type:inline-size]", className)} />;
}

export function VerdictMix({ counts }: { counts: VerdictCounts }) {
  const verdicts = ["approve", "reduce", "dispute", "hold", "ask"] as const;
  const count = (verdict: (typeof verdicts)[number]) => counts[verdict.toUpperCase() as keyof VerdictCounts] ?? 0;
  return (
    <>
      <div className="mb-4 flex h-2 bg-steel-100" aria-hidden="true">
        {verdicts.map((verdict) => count(verdict) > 0 && (
          <span key={verdict} style={{ flexGrow: count(verdict), backgroundColor: `var(--verdict-${verdict})` }} />
        ))}
      </div>
      <ul className="flex flex-wrap gap-2">
        {verdicts.map((verdict) => <li key={verdict}><VerdictChip verdict={verdict} count={count(verdict)} /></li>)}
      </ul>
    </>
  );
}

export { ReportUnavailable } from "@/components/console/QueryState";
