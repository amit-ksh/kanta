import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowUpRight } from "lucide-react";
import { getFormatter, getTranslations } from "next-intl/server";
import { KpiTile } from "@/components/audit";
import { RateLinesTable } from "@/components/console/ContractsDirectory";
import { PageHeader } from "@/components/console/PageHeader";
import { AuditLink, MoneyTile, ReportMoney, ReportUnavailable, VerdictMix } from "@/components/console/ReportParts";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ApiError, isOffline } from "@/lib/api";
import { getTransporter } from "@/lib/api-server";
import type { HeldFields } from "@/lib/report-fields";

export default async function TransporterDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [t, c, statuses, format, row] = await Promise.all([
    getTranslations("transporters"), getTranslations("common"), getTranslations("status"), getFormatter(),
    getTransporter(id).catch((error: unknown) => {
      if (error instanceof ApiError && error.status === 404) notFound();
      if (isOffline(error)) return null;
      throw error;
    }),
  ]);
  if (!row) return <><PageHeader title={t("title")} /><ReportUnavailable /></>;
  const extra: HeldFields = row;
  const displayDate = (iso: string) => format.dateTime(new Date(iso), { dateStyle: "medium", timeZone: "Asia/Kolkata" });
  return (
    <>
      <PageHeader title={row.name} eyebrow={<Link href="/transporters" className="underline underline-offset-4">{t("title")}</Link>}
        actions={row.phone && <Button variant="outline" asChild>
          <Link href={`/simulator?phone=${encodeURIComponent(row.phone)}`}>{t("conversation")} <ArrowUpRight aria-hidden="true" /></Link>
        </Button>} />
      <div className="grid gap-4 bg-muted p-3 sm:gap-5 sm:p-5">
        <dl className="flex flex-wrap gap-x-6 gap-y-3 border bg-background p-4">
          {([[t("code"), row.code], [t("phone"), row.phone], [t("gstin"), row.gstin], [t("language"), t(row.preferred_lang === "hi" ? "hindi" : "english")]] as const).map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="meta-label">{label}</dt>
              <dd className="font-mono text-sm [overflow-wrap:anywhere]">{value ?? "–"}</dd>
            </div>
          ))}
        </dl>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-[repeat(auto-fit,minmax(125px,1fr))]">
          <KpiTile value={format.number(row.bills)} label={t("bills")} />
          <KpiTile value={format.number(row.open_issues)} label={t("openIssues")} />
          <MoneyTile amount={row.billed} label={c("billed")} />
          <MoneyTile amount={row.payable} label={c("payable")} />
          <MoneyTile amount={row.savings} label={t("savings")} signal />
          {extra.held != null && <MoneyTile amount={extra.held} label={t("held")} />}
          {extra.awaiting_info != null && <MoneyTile amount={extra.awaiting_info} label={t("awaitingInfo")} />}
          {row.avg_reply_hours != null && <KpiTile value={format.number(row.avg_reply_hours, { maximumFractionDigits: 1 })} label={t("replyHours")} />}
        </div>
        <section className="min-w-0 border bg-background p-4">
          <h2 className="font-display mb-4 text-[length:var(--text-d3)]">{t("verdictMix")}</h2>
          <VerdictMix counts={row.verdict_counts} />
        </section>
        <section className="min-w-0 border bg-background">
          <h2 className="font-display border-b px-4 py-3 text-[length:var(--text-d3)]">{t("recentBills")}</h2>
          {row.recent_bills.length ? (
            <>
            <ul className="grid divide-y sm:hidden">
              {row.recent_bills.map((bill) => (
                <li key={bill.id} className="grid gap-1 px-4 py-3">
                  <div className="flex items-baseline justify-between gap-3">
                    <AuditLink id={bill.id} billNo={bill.bill_no} />
                    <span className="shrink-0 text-xs text-muted-foreground">{statuses(bill.status)}</span>
                  </div>
                  <p className="font-mono text-xs text-muted-foreground">{displayDate(bill.created_at)}</p>
                  <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
                    <dt className="meta-label self-center">{c("billed")}</dt><dd><ReportMoney amount={bill.billed} /></dd>
                    <dt className="meta-label self-center">{c("payable")}</dt><dd><ReportMoney amount={bill.payable} /></dd>
                    <dt className="meta-label self-center">{t("savings")}</dt><dd><ReportMoney amount={bill.savings} /></dd>
                  </dl>
                </li>
              ))}
            </ul>
            <div className="hidden sm:block">
            <Table className="min-w-[560px]">
              <TableHeader><TableRow>
                <TableHead>{c("bill")}</TableHead><TableHead>{t("received")}</TableHead><TableHead>{c("status")}</TableHead>
                <TableHead className="text-right">{c("billed")}</TableHead><TableHead className="text-right">{c("payable")}</TableHead>
                <TableHead className="text-right">{t("savings")}</TableHead>
              </TableRow></TableHeader>
              <TableBody>{row.recent_bills.map((bill) => (
                <TableRow key={bill.id}>
                  <TableCell><AuditLink id={bill.id} billNo={bill.bill_no} /></TableCell>
                  <TableCell className="font-mono text-xs whitespace-nowrap">{displayDate(bill.created_at)}</TableCell>
                  <TableCell>{statuses(bill.status)}</TableCell>
                  <TableCell><ReportMoney amount={bill.billed} /></TableCell>
                  <TableCell><ReportMoney amount={bill.payable} /></TableCell>
                  <TableCell><ReportMoney amount={bill.savings} /></TableCell>
                </TableRow>
              ))}</TableBody>
            </Table>
            </div>
            </>
          ) : <p className="p-4 text-muted-foreground">{t("noBills")}</p>}
        </section>
        <section className="min-w-0 border bg-background">
          <h2 className="font-display border-b px-4 py-3 text-[length:var(--text-d3)]">{t("rates")}</h2>
          {row.rate_lines.length ? <RateLinesTable rates={row.rate_lines} /> : <p className="p-4 text-muted-foreground">{t("noRates")}</p>}
        </section>
      </div>
    </>
  );
}
