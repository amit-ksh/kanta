import Link from "next/link";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { getFormatter, getTranslations } from "next-intl/server";
import { KpiTile } from "@/components/audit";
import { PageHeader } from "@/components/console/PageHeader";
import { AuditLink, MoneyTile, ReportMoney, ReportUnavailable, VerdictMix } from "@/components/console/ReportParts";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { isOffline } from "@/lib/api";
import { getDashboard } from "@/lib/api-server";
import type { components } from "@/lib/api-types";
import { formatINR } from "@/lib/format";
import type { HeldFields } from "@/lib/report-fields";

type Dashboard = components["schemas"]["DashboardOut"];
const periods = [7, 30, 90];
const issueKinds = ["ask", "hold", "dispute", "needs_review_messages", "pending_approval"] as const;
const ruleIds = ["R-RATE-01", "R-DET-01", "R-DUP-02", "R-DRP-01", "R-VEH-01", "UNATTRIBUTED", "MANUAL_OVERRIDE"] as const;
type Sort = "savings" | "dispute_rate";
type Order = "asc" | "desc";
const percent = { style: "percent", maximumFractionDigits: 1 } as const;
const panel = "min-w-0 border bg-background p-4 sm:p-5";
const heading = "font-display mb-4 text-[length:var(--text-d3)]";

export default async function DashboardPage({ searchParams }: {
  searchParams: Promise<{ days?: string; sort?: string; order?: string }>;
}) {
  const params = await searchParams;
  const days = periods.find((period) => String(period) === params.days) ?? 30;
  const sort: Sort = params.sort === "dispute_rate" ? "dispute_rate" : "savings";
  const order: Order = params.order === "asc" ? "asc" : "desc";
  const [t, c, format, data] = await Promise.all([
    getTranslations("dashboard"), getTranslations("common"), getFormatter(), getDashboard(days).catch((error: unknown) => {
      if (isOffline(error)) return null;
      throw error;
    }),
  ]);
  const url = (period: number, key: Sort, dir: Order) => `/dashboard?days=${period}&sort=${key}&order=${dir}`;
  const rows = data?.by_transporter.toSorted((a, b) =>
    (order === "desc" ? 1 : -1) * (Number(b[sort]) - Number(a[sort])) || (a.name ?? "").localeCompare(b.name ?? ""),
  );
  const maxSavings = Math.max(0, ...(data?.savings_by_rule.map((rule) => Math.abs(Number(rule.amount))) ?? []));
  const attention = data?.attention ?? [];
  const extra: HeldFields = data ?? {};
  const noSie = data?.median_audit_seconds == null;
  const offlineNote = t("offlineData");
  return (
    <>
      <PageHeader title={t("title")} actions={
        <nav aria-label={t("period")} className="flex flex-wrap border divide-x">
          {periods.map((period) => <Link key={period} href={url(period, sort, order)} aria-current={days === period ? "true" : undefined}
            className="px-3 py-2 text-xs font-semibold hover:bg-accent aria-[current=true]:bg-ink aria-[current=true]:text-white">
            {t("days", { days: period })}
          </Link>)}
        </nav>
      } />
      {data && rows ? (
        <div className="grid gap-4 bg-muted p-3 sm:gap-5 sm:p-5">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <KpiTile value={format.number(data.bills_audited)} label={t("billsAudited")} />
            <MoneyTile amount={data.total_billed} label={c("billed")} />
            <MoneyTile amount={data.total_payable} label={c("payable")} />
            <MoneyTile amount={data.savings} label={t("savings")} signal />
            {extra.held != null && <MoneyTile amount={extra.held} label={t("held")} />}
            {extra.awaiting_info != null && <MoneyTile amount={extra.awaiting_info} label={t("awaitingInfo")} />}
            <KpiTile value={format.number(data.auto_decided_share, percent)} label={t("autoDecided")} />
            <KpiTile value={noSie ? "—" : t("seconds", { value: format.number(data.median_audit_seconds!, { maximumFractionDigits: 1 }) })}
              label={t("medianTime")} note={noSie ? offlineNote : undefined} />
          </div>
          <div className="grid min-w-0 gap-4 sm:gap-5 xl:grid-cols-[1.15fr_1fr]">
            <section className={panel}>
              <h2 className={heading}>{t("trend")}</h2>
              <DailyTrend data={data.daily} />
              <p className="meta-label mt-4">{!data.sie_calls
                ? t("activityOffline", { lines: data.lines_audited })
                : t("activity", { lines: data.lines_audited, calls: data.sie_calls })}</p>
            </section>
            <div className="grid min-w-0 gap-4 sm:gap-5">
              <section className={panel}>
                <h2 className={heading}>{t("verdictMix")}</h2>
                <VerdictMix counts={data.verdict_counts} />
              </section>
              <section className={panel}>
                <h2 className={heading}>{t("ruleSavings")}</h2>
                {maxSavings ? (
                  <ul className="grid gap-3">
                    {data.savings_by_rule.map((rule) => {
                      const label = ruleIds.find((key) => key === rule.rule_id);
                      return <li key={rule.rule_id} className="grid gap-1">
                        <div className="flex flex-wrap justify-between gap-x-3 text-sm">
                          <span>{label ? t(`rules.${label}`) : rule.label} <span className="font-mono text-xs text-muted-foreground">· {t("lineCount", { count: rule.lines })}</span></span>
                          <ReportMoney amount={rule.amount} />
                        </div>
                        <div aria-hidden="true" className="h-1.5 bg-steel-100">
                          <div className="h-1.5 bg-ink" style={{ width: `${Math.abs(Number(rule.amount)) / maxSavings * 100}%` }} />
                        </div>
                      </li>;
                    })}
                  </ul>
                ) : <p className="text-muted-foreground">{t("noSavings")}</p>}
                <p className="mt-4 text-xs text-muted-foreground">{t("savingsFormula")}</p>
              </section>
            </div>
          </div>

          <section className={panel}>
            <h2 className={heading}>{t("byTransporter")}</h2>
            {rows.length ? (
              <>
              <div className="sm:hidden">
                <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
                  {(["savings", "dispute_rate"] as const).map((key) => <Link key={key} href={url(days, key, sort === key && order === "desc" ? "asc" : "desc")}
                    aria-current={sort === key ? "true" : undefined} className="py-2 underline underline-offset-4 aria-[current=true]:font-semibold">
                    {t(key === "savings" ? "savings" : "disputeRate")}{sort === key ? (order === "asc" ? " ↑" : " ↓") : ""}
                  </Link>)}
                </div>
                <ul className="grid divide-y border-t">
                  {rows.map((row) => (
                    <li key={row.transporter_id ?? "unknown"} className="grid gap-1 py-3">
                      <div className="flex items-baseline justify-between gap-3">
                        {row.transporter_id ? <Link href={`/transporters/${row.transporter_id}`} className="min-w-0 font-semibold underline underline-offset-4 [overflow-wrap:anywhere]">{row.name ?? c("unknown")}</Link> : c("unknown")}
                        <span className="shrink-0 font-mono text-xs text-muted-foreground">{t("billCount", { count: row.bills })}</span>
                      </div>
                      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
                        <dt className="meta-label self-center">{t("savings")}</dt><dd><ReportMoney amount={row.savings} /></dd>
                        {(row as HeldFields).held != null && <><dt className="meta-label self-center">{t("held")}</dt><dd><ReportMoney amount={(row as HeldFields).held!} /></dd></>}
                        <dt className="meta-label self-center">{t("disputeRate")}</dt><dd className="text-right font-mono">{format.number(row.dispute_rate, percent)}</dd>
                      </dl>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="hidden sm:block">
              <Table>
                <TableHeader><TableRow>
                  <TableHead>{t("transporter")}</TableHead><TableHead className="hidden text-right sm:table-cell">{t("bills")}</TableHead>
                  <TableHead className="hidden text-right lg:table-cell">{c("billed")}</TableHead><TableHead className="hidden text-right lg:table-cell">{c("payable")}</TableHead>
                  {(["savings", "dispute_rate"] as const).map((key) => {
                    const active = sort === key;
                    const Icon = active ? order === "asc" ? ArrowUp : ArrowDown : ArrowUpDown;
                    return <TableHead key={key} className="px-2 text-right sm:px-3" aria-sort={active ? order === "asc" ? "ascending" : "descending" : "none"}>
                      <Link href={url(days, key, active && order === "desc" ? "asc" : "desc")} className="inline-flex items-center gap-1 py-2 hover:text-foreground">
                        {t(key === "savings" ? "savings" : "disputeRate")} <Icon aria-hidden="true" className="size-3" />
                      </Link>
                    </TableHead>;
                  })}
                </TableRow></TableHeader>
                <TableBody>{rows.map((row) => (
                  <TableRow key={row.transporter_id ?? "unknown"}>
                    <TableCell>{row.transporter_id ? <Link href={`/transporters/${row.transporter_id}`} className="font-semibold underline underline-offset-4">{row.name ?? c("unknown")}</Link> : c("unknown")}</TableCell>
                    <TableCell className="hidden text-right font-mono sm:table-cell">{format.number(row.bills)}</TableCell>
                    <TableCell className="hidden lg:table-cell"><ReportMoney amount={row.billed} /></TableCell>
                    <TableCell className="hidden lg:table-cell"><ReportMoney amount={row.payable} /></TableCell>
                    <TableCell className="px-2 text-xs whitespace-nowrap sm:px-3 sm:text-sm"><ReportMoney amount={row.savings} /></TableCell>
                    <TableCell className="px-2 text-right font-mono sm:px-3">{format.number(row.dispute_rate, percent)}</TableCell>
                  </TableRow>
                ))}</TableBody>
              </Table>
              </div>
              </>
            ) : <p className="text-muted-foreground">{t("noBills")}</p>}
          </section>

          <section className={panel}>
            <h2 className={heading}>{t("attention")}</h2>
            <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
              {issueKinds.map((kind) => (
                <li key={kind} className="min-w-0 border-t-2 border-ink bg-muted p-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-2">
                    <h3 className="text-sm font-semibold">{t(`issues.${kind}`)}</h3>
                    <span className="font-mono font-semibold">{format.number(data.open[kind] ?? 0)}</span>
                  </div>
                  <ul className="mt-2 grid divide-y text-xs">
                    {attention.filter((item) => item.kind === kind).map((item) => (
                      <li key={item.id} className="flex flex-wrap items-center justify-between gap-x-2 py-2">
                        <AuditLink id={item.id} billNo={item.bill_no} />
                        <span className="font-mono text-muted-foreground">{format.number(item.count)}</span>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
            {!attention.length && <p className="mt-4 text-muted-foreground">{t("noAttention")}</p>}
          </section>
        </div>
      ) : <ReportUnavailable />}
    </>
  );
}

async function DailyTrend({ data }: { data: Dashboard["daily"] }) {
  const [t, c, format] = await Promise.all([getTranslations("dashboard"), getTranslations("common"), getFormatter()]);
  const width = 480;
  const height = 172;
  const peak = Math.max(0, ...data.flatMap((day) => [Number(day.billed), Number(day.savings)]));
  const high = Math.max(1, peak);
  const low = Math.min(0, ...data.map((day) => Number(day.savings)));
  const y = (n: number) => (high - n) / (high - low) * (height - 16) + 8;
  const x = (i: number) => (i + 0.5) * width / data.length;
  const fmt = (iso: string) => format.dateTime(new Date(iso), { month: "short", day: "numeric", timeZone: "UTC" });
  const billedWidth = Math.max(2, width / data.length - 3);
  const savingsWidth = Math.max(2, billedWidth * 0.55);
  return (
    <figure>
      <figcaption className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
        <span className="inline-flex items-center gap-2"><i className="size-2.5 bg-[var(--steel-500)]" aria-hidden="true" />{c("billed")}</span>
        <span className="inline-flex items-center gap-2"><i className="size-2.5 bg-primary" aria-hidden="true" />{t("savings")}</span>
        <span className="ml-auto font-mono text-muted-foreground">{formatINR(peak, true)}</span>
      </figcaption>
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full bg-muted" role="img" aria-label={t("trendDescription")}>
        {[0, 0.5, 1].map((part) => <line key={part} x1={0} x2={width} y1={y(high * part)} y2={y(high * part)} stroke="var(--steel-200)" strokeWidth={1} vectorEffect="non-scaling-stroke" />)}
        {data.map((day, i) => <rect key={day.date} x={x(i) - billedWidth / 2} y={y(Number(day.billed))} width={billedWidth}
          height={Math.max(0, y(0) - y(Number(day.billed)))} fill="var(--steel-500)" />)}
        {data.map((day, i) => Number(day.savings) > 0 && <rect key={`s-${day.date}`} x={x(i) - savingsWidth / 2} y={y(Number(day.savings))} width={savingsWidth}
          height={Math.max(0, y(0) - y(Number(day.savings)))} fill="var(--signal-500)" />)}
      </svg>
      <div className="mt-2 flex justify-between gap-2 font-mono text-xs text-muted-foreground">
        <span>{fmt(data[0].date)}</span><span>{fmt(data[data.length - 1].date)}</span>
      </div>
      <details className="mt-3">
        <summary className="w-fit cursor-pointer text-sm font-semibold underline underline-offset-4">{t("dailyData")}</summary>
        <div className="mt-2 border [&_[data-slot=table-container]]:max-h-80 [&_[data-slot=table-container]]:overflow-y-auto">
        <Table>
          <TableHeader className="shadow-[0_1px_0_var(--border)]"><TableRow><TableHead>{t("date")}</TableHead><TableHead>{t("bills")}</TableHead>
            <TableHead className="text-right">{c("billed")}</TableHead><TableHead className="text-right">{t("savings")}</TableHead>
          </TableRow></TableHeader>
          <TableBody>{data.map((day) => (
            <TableRow key={day.date}><TableCell className="whitespace-nowrap">{fmt(day.date)}</TableCell>
              <TableCell className="font-mono">{format.number(day.bills)}</TableCell>
              <TableCell><ReportMoney amount={day.billed} /></TableCell><TableCell><ReportMoney amount={day.savings} /></TableCell>
            </TableRow>
          ))}</TableBody>
        </Table>
        </div>
      </details>
    </figure>
  );
}
