"use client";

import { useState } from "react";
import { useFormatter, useTranslations } from "next-intl";
import { ApprovalsList } from "@/components/console/ApprovalsList";
import { ExportDialog } from "@/components/console/ExportDialog";
import { Button } from "@/components/ui/button";
import { KpiTile, Money } from "@/components/audit";
import { PageHeader } from "@/components/console/PageHeader";
import { DataProblem, DataSkeleton } from "@/components/console/QueryState";
import { useBills, usePaymentBills } from "@/hooks/use-bills";
import { isOffline } from "@/lib/api";
import { approvalMetrics, sampleBills } from "@/lib/bill-summary";
import { billTotals, bills } from "@/lib/mock";

export default function ApprovalsPage() {
  const t = useTranslations("approvals");
  const format = useFormatter();
  const query = useBills();
  const payments = usePaymentBills();
  const [exportOpen, setExportOpen] = useState(false);
  const approved = payments.data?.filter((bill) => bill.status === "APPROVED") ?? [];
  const exported = payments.data?.filter((bill) => bill.status === "PAID_EXPORTED") ?? [];
  const sample = !query.data && isOffline(query.error);
  const rows = query.data ?? (sample ? sampleBills : []);
  const metrics = approvalMetrics(rows);
  const sampleQuestions = bills.reduce((total, bill) => total + billTotals(bill).asks, 0);

  return (
    <>
      <PageHeader eyebrow={t("eyebrow")} title={t("title")} actions={
        <Button arrow disabled={!approved.length || payments.isError} onClick={() => setExportOpen(true)}>
          {t("exportApproved", { count: approved.length })}
        </Button>
      } />
      {query.isError && <DataProblem sample={sample} retry={() => void query.refetch()} />}
      {query.isPending ? <DataSkeleton /> : (query.data || sample) && (
        <>
          <div className="grid gap-4 p-5 sm:grid-cols-2 xl:grid-cols-[repeat(auto-fit,minmax(180px,1fr))]">
            <KpiTile value={<Money value={metrics.saved} decimals className="text-center text-[length:var(--text-d3)]" />} label={t("kpiSavedTotal")} />
            {metrics.held != null && <KpiTile value={<Money value={metrics.held} decimals className="text-center text-[length:var(--text-d3)]" />} label={t("kpiHeld")} />}
            <KpiTile value={format.number(metrics.audited)} label={t("kpiAudited")} />
            <KpiTile value={format.number(metrics.auto, { style: "percent", maximumFractionDigits: 1 })} label={t("kpiAuto")} />
            <KpiTile value={format.number(sample ? sampleQuestions : metrics.questions)} label={t("openQuestions")} />
          </div>
          <h2 className="meta-label px-5 pb-2">{t("pending")}</h2>
          <ApprovalsList sample={sample} items={rows.filter((bill) => bill.status === "PENDING_APPROVAL")} />
          {payments.isError && !query.isError && <DataProblem retry={() => void payments.refetch()} />}
          {exported.length > 0 && (
            <section className="pt-6" aria-labelledby="exported-bills">
              <h2 id="exported-bills" className="meta-label px-5 pb-2">{t("exported")}</h2>
              <ApprovalsList items={exported} />
            </section>
          )}
          {exportOpen && <ExportDialog bills={approved} onClose={() => setExportOpen(false)} />}
        </>
      )}
    </>
  );
}
