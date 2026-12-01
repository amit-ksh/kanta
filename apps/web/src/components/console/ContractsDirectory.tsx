"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowUpRight, X } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AuditLink, ReportMoney } from "@/components/console/ReportParts";
import type { components } from "@/lib/api-types";

type Contract = components["schemas"]["ContractOut"];
type RateLine = components["schemas"]["RateLineOut"];
const laneOf = (rate: RateLine) => `${rate.lane_from} → ${rate.lane_to}`;

export function ContractsDirectory({ contracts }: { contracts: Contract[] }) {
  const t = useTranslations("contracts");
  const tr = useTranslations("transporters");
  const [transporter, setTransporter] = useState("");
  const [lane, setLane] = useState("");
  const [vehicle, setVehicle] = useState("");
  const carriers = [...new Map(contracts.map((c) => [c.transporter_id, c.transporter]))];
  const rates = contracts.flatMap((c) => c.rate_lines);
  const lanes = [...new Set(rates.map(laneOf))].sort();
  const vehicles = [...new Set(rates.map((r) => r.vehicle_type))].sort();
  const groups = contracts.filter((c) => !transporter || c.transporter_id === transporter).map((c) => ({
    ...c,
    rate_lines: c.rate_lines.filter((r) => (!lane || laneOf(r) === lane) && (!vehicle || r.vehicle_type === vehicle)),
  })).filter((c) => c.rate_lines.length);
  const count = groups.reduce((total, contract) => total + contract.rate_lines.length, 0);

  return (
    <div className="grid gap-4 bg-muted p-3 sm:gap-5 sm:p-5">
      <div className="grid items-end gap-3 border bg-background p-4 sm:grid-cols-3 lg:grid-cols-[1fr_1fr_1fr_auto]">
        <RateFilter label={t("transporter")} value={transporter} setValue={setTransporter} options={carriers} />
        <RateFilter label={t("lane")} value={lane} setValue={setLane} options={lanes.map((name) => [name, name])} />
        <RateFilter label={t("vehicle")} value={vehicle} setValue={setVehicle} options={vehicles.map((name) => [name, name])} />
        <Button variant="outline" type="button" disabled={!transporter && !lane && !vehicle} onClick={() => {
          setTransporter("");
          setLane("");
          setVehicle("");
        }}>{t("clearFilters")}</Button>
      </div>
      <p className="meta-label" role="status">{t("rateCount", { count })}</p>
      {groups.length ? groups.map((contract) => (
        <section key={contract.id} className="min-w-0 border bg-background">
          <div className="flex flex-wrap items-end justify-between gap-2 border-b bg-steel-100 px-4 py-3">
            <div className="min-w-0">
              <h2 className="font-display text-[length:var(--text-d3)]">{contract.transporter}</h2>
              <p className="mt-1 text-sm text-muted-foreground">{contract.name}</p>
            </div>
            <Link href={`/transporters/${contract.transporter_id}`} className="inline-flex items-center gap-1 text-xs font-semibold underline underline-offset-4">
              {tr("view")} <ArrowUpRight aria-hidden="true" className="size-3" />
            </Link>
          </div>
          <RateLinesTable rates={contract.rate_lines} />
        </section>
      )) : <p className="border bg-background p-4 text-muted-foreground">{rates.length ? t("noMatches") : t("empty")}</p>}
    </div>
  );
}

function RateFilter({ label, value, setValue, options }: {
  label: string;
  value: string;
  setValue: (value: string) => void;
  options: [string, string][];
}) {
  const t = useTranslations("contracts");
  return <label className="grid min-w-0 gap-1">
    <span className="meta-label">{label}</span>
    <select value={value} onChange={(event) => setValue(event.target.value)}
      className="h-10 min-w-0 border border-input bg-background px-2 text-sm">
      <option value="">{t("all")}</option>
      {options.map(([id, name]) => <option value={id} key={id}>{name}</option>)}
    </select>
  </label>;
}

export function RateLinesTable({ rates }: { rates: RateLine[] }) {
  const t = useTranslations("contracts");
  const format = useFormatter();
  return (
    <Table>
      <TableHeader><TableRow>
        <TableHead>{t("rateId")}</TableHead>
        <TableHead>{t("lane")}</TableHead>
        <TableHead className="hidden sm:table-cell">{t("vehicle")}</TableHead>
        <TableHead className="text-right">{t("baseRate")}</TableHead>
        <TableHead className="hidden text-right md:table-cell">{t("linesBilled")}</TableHead>
      </TableRow></TableHeader>
      <TableBody>{rates.map((r) => (
        <TableRow key={r.id}>
          <TableCell><RateLineDrawer rate={r} /></TableCell>
          <TableCell><span className="text-sm">{laneOf(r)}</span><span className="block text-xs text-muted-foreground sm:hidden">{r.vehicle_type}</span></TableCell>
          <TableCell className="hidden sm:table-cell">{r.vehicle_type}</TableCell>
          <TableCell className="text-xs whitespace-nowrap sm:text-sm"><ReportMoney amount={r.base_rate} /></TableCell>
          <TableCell className="hidden text-right font-mono md:table-cell">{format.number(r.lines_billed)}</TableCell>
        </TableRow>
      ))}</TableBody>
    </Table>
  );
}

function RateLineDrawer({ rate }: { rate: RateLine }) {
  const t = useTranslations("contracts");
  const common = useTranslations("common");
  const format = useFormatter();
  const date = (value: string | null) => value ? format.dateTime(new Date(value), { dateStyle: "medium", timeZone: "Asia/Kolkata" }) : t("unspecified");
  const values = [
    [t("baseRate"), <ReportMoney key="base" amount={rate.base_rate} />],
    [t("freeHours"), format.number(rate.free_hours)],
    [t("detention"), <ReportMoney key="detention" amount={rate.detention_per_day} />],
    [t("freeDrops"), format.number(rate.free_drops)],
    [t("extraDrop"), <ReportMoney key="drop" amount={rate.extra_drop_rate} />],
    [t("validFrom"), date(rate.valid_from)],
    [t("validTo"), date(rate.valid_to)],
    [t("aliases"), rate.aliases.length ? rate.aliases.join(" · ") : t("unspecified")],
  ];
  return (
    <Sheet>
      <SheetTrigger className="inline-flex min-h-8 max-w-full cursor-pointer items-center gap-1 text-left font-mono text-xs font-semibold [overflow-wrap:anywhere] underline underline-offset-4 hover:text-[var(--signal-700)]">
        {rate.code ?? t("details")}<ArrowUpRight aria-hidden="true" className="size-3 shrink-0" />
      </SheetTrigger>
      <SheetContent className="w-full overflow-y-auto sm:max-w-md" showCloseButton={false}>
        <SheetHeader className="border-b pt-5 pr-16">
          <SheetTitle className="font-display text-[length:var(--text-d3)]">{t("details")}</SheetTitle>
          <SheetDescription>{laneOf(rate)} · {rate.vehicle_type}</SheetDescription>
          {rate.code && <p className="font-mono text-xs">{rate.code}</p>}
        </SheetHeader>
        <SheetClose asChild><Button variant="ghost" size="icon-sm" className="absolute top-3 right-3" aria-label={common("close")}><X aria-hidden="true" /></Button></SheetClose>
        <div className="grid gap-5 px-4 pb-5">
          <dl className="grid divide-y border-y">
            {values.map(([label, value], index) => (
              <div key={index} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)] gap-2 py-2.5 text-sm">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="text-right font-mono [overflow-wrap:anywhere]">{value}</dd>
              </div>
            ))}
          </dl>
          <section>
            <h3 className="font-display mb-3 text-xl">{t("usage")}</h3>
            <dl className="grid grid-cols-2 gap-2 bg-muted p-3 text-sm">
              <dt>{t("linesBilled")}</dt><dd className="text-right font-mono">{format.number(rate.lines_billed)}</dd>
              <dt>{t("lastBilled")}</dt><dd className="text-right font-mono">{rate.last_billed_at ? date(rate.last_billed_at) : t("neverBilled")}</dd>
            </dl>
          </section>
          <section>
            <h3 className="font-display mb-3 text-xl">{t("recentAudits")}</h3>
            {rate.recent_audits.length ? <ul className="divide-y border-y">
              {rate.recent_audits.map((audit) => (
                <li key={audit.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-xs">
                  <AuditLink id={audit.id} billNo={audit.bill_no} />
                  <time dateTime={audit.created_at} className="font-mono text-muted-foreground">{date(audit.created_at)}</time>
                </li>
              ))}
            </ul> : <p className="text-sm text-muted-foreground">{t("noAudits")}</p>}
          </section>
        </div>
      </SheetContent>
    </Sheet>
  );
}
