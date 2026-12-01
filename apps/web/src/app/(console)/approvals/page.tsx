"use client";

import { useFormatter, useTranslations } from "next-intl";
import { ApprovalsList } from "@/components/console/ApprovalsList";
import { KpiTile, Money } from "@/components/audit";
import { PageHeader } from "@/components/console/PageHeader";
import { DataProblem, DataSkeleton } from "@/components/console/QueryState";
import { useBills, useBillDetails } from "@/hooks/use-bills";
import { isOffline } from "@/lib/api";
import { approvalMetrics, isAudited, sampleBills } from "@/lib/bill-summary";
import { billTotals, bills } from "@/lib/mock";

export default function ApprovalsPage() {
  const t = useTranslations("approvals");
  const format = useFormatter();
  const query = useBills();
  const sample = !query.data && isOffline(query.error);
  const rows = query.data ?? (sample ? sampleBills : []);
  const audited = (query.data ?? []).filter(isAudited);
  const details = useBillDetails(audited.map((bill) => bill.id));
  const metrics = approvalMetrics(rows, details.flatMap((detail) => detail.data ? [detail.data] : []));
  const ready = details.every((detail) => detail.data);
  const detailError = details.some((detail) => detail.isError);
  const sampleQuestions = bills.reduce((total, bill) => total + billTotals(bill).asks, 0);

  return (
    <>
      <PageHeader eyebrow={t("eyebrow")} title={t("title")} />
      {query.isError && <DataProblem sample={sample} retry={() => void query.refetch()} />}
      {detailError && <DataProblem message={t("metricsError")} retry={() => details.forEach((detail) => {
        if (detail.isError) void detail.refetch();
      })} />}
      {query.isPending ? <DataSkeleton /> : (query.data || sample) && (
        <>
          <div className="grid gap-4 p-5 sm:grid-cols-2 xl:grid-cols-4">
            <KpiTile value={<Money value={metrics.saved} decimals className="text-center text-[length:var(--text-d3)]" />} label={t("kpiSavedTotal")} />
            <KpiTile value={format.number(metrics.audited)} label={t("kpiAudited")} />
            <KpiTile value={ready ? format.number(metrics.auto, { style: "percent", maximumFractionDigits: 1 }) : "–"} label={t("kpiAuto")} />
            <KpiTile value={ready ? format.number(sample ? sampleQuestions : metrics.questions) : "–"} label={t("openQuestions")} />
          </div>
          <h2 className="meta-label px-5 pb-2">{t("pending")}</h2>
          <ApprovalsList sample={sample} items={rows.filter((bill) => bill.status === "PENDING_APPROVAL")} />
        </>
      )}
    </>
  );
}
