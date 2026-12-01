"use client";

import Link from "next/link";
import { MessageCircle, Upload } from "lucide-react";
import { useTranslations } from "next-intl";
import { Money } from "@/components/audit";
import { PageHeader } from "@/components/console/PageHeader";
import { DataProblem, DataSkeleton } from "@/components/console/QueryState";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useBills, useBillDetails } from "@/hooks/use-bills";
import { isOffline } from "@/lib/api";
import { needsAttention, sampleBills, sampleNeedsAttention } from "@/lib/bill-summary";
import { bills } from "@/lib/mock";

export default function InboxPage() {
  const t = useTranslations();
  const query = useBills();
  const sample = !query.data && isOffline(query.error);
  const flagged = (query.data ?? []).filter((bill) => bill.flagged_count > 0);
  const details = useBillDetails(flagged.map((bill) => bill.id));
  const attention = new Set(sample
    ? bills.filter(sampleNeedsAttention).map((bill) => bill.id)
    : flagged.filter((_, i) => needsAttention(details[i].data)).map((bill) => bill.id));
  const rows = [...(query.data ?? (sample ? sampleBills : []))]
    .sort((a, b) => Number(attention.has(b.id)) - Number(attention.has(a.id)));
  const sorting = details.some((detail) => detail.isPending);
  const detailError = details.some((detail) => detail.isError);

  return (
    <>
      <PageHeader eyebrow={t("inbox.eyebrow")} title={t("inbox.title")} />
      {query.isError && <DataProblem sample={sample} retry={() => void query.refetch()} />}
      {detailError && <DataProblem message={t("inbox.sortError")} retry={() => details.forEach((detail) => {
        if (detail.isError) void detail.refetch();
      })} />}
      {query.isPending || sorting ? <DataSkeleton /> : rows.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("inbox.transporter")}</TableHead>
              <TableHead>{t("inbox.billNo")}</TableHead>
              <TableHead>{t("common.via")}</TableHead>
              <TableHead className="text-right">{t("common.lines")}</TableHead>
              <TableHead className="text-right">{t("common.billed")}</TableHead>
              <TableHead className="text-right">{t("common.payable")}</TableHead>
              <TableHead className="text-right">{t("common.flagged")}</TableHead>
              <TableHead>{t("common.status")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((bill) => {
              const flagged = attention.has(bill.id);
              const href = `/audits/${encodeURIComponent(bill.id)}`;
              const whatsapp = bill.received_via === "whatsapp" || bill.received_via === "simulator";
              return (
                <TableRow key={bill.id} className={flagged ? "relative bg-muted" : "relative"}>
                  <TableCell className="font-medium">{bill.transporter ?? t("common.unknown")}</TableCell>
                  <TableCell className="font-mono text-[13px]">
                    <Link href={href} className="underline underline-offset-4 after:absolute after:inset-0">{bill.bill_no ?? bill.id}</Link>
                  </TableCell>
                  <TableCell>
                    <span className="inline-flex items-center gap-1.5 text-[13px]">
                      {whatsapp ? <MessageCircle aria-hidden className="size-4" /> : <Upload aria-hidden className="size-4" />}
                      {t(whatsapp ? `common.${bill.received_via === "simulator" ? "simulator" : "whatsapp"}` : bill.received_via === "cli" ? "common.cli" : bill.received_via === "upload" ? "common.upload" : "common.unknown")}
                    </span>
                  </TableCell>
                  <TableCell className="text-right font-mono">{bill.line_count}</TableCell>
                  <TableCell><Money value={Number(bill.total_billed)} decimals /></TableCell>
                  <TableCell><Money value={Number(bill.total_payable)} decimals /></TableCell>
                  <TableCell className="text-right font-mono">{bill.flagged_count}</TableCell>
                  <TableCell>
                    <span className="meta-label">{t(`status.${bill.status}`)}</span>
                    {flagged && <span className="meta-label block text-foreground">{t("status.needs_attention")}</span>}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      ) : !query.isError && <p className="p-5 text-muted-foreground">{t("inbox.empty")}</p>}
    </>
  );
}
