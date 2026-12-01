"use client";

import { ArrowUpRight } from "lucide-react";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { use } from "react";
import { AuditView } from "@/components/console/AuditView";
import { PageHeader } from "@/components/console/PageHeader";
import { TransporterLink } from "@/components/console/TransporterLink";
import { DataProblem, DataSkeleton } from "@/components/console/QueryState";
import { Button } from "@/components/ui/button";
import { useBill } from "@/hooks/use-bills";
import { ApiError, isOffline } from "@/lib/api";
import { sampleAudit } from "@/lib/sample-audit";
import { bills, srrBill } from "@/lib/mock";

export default function AuditPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const t = useTranslations();
  const query = useBill(id);
  const known = bills.find((bill) => bill.id === id);
  const offline = !query.data && isOffline(query.error);
  const sample = offline ? known ?? srrBill : query.error instanceof ApiError && query.error.status === 404 ? known : undefined;
  const bill = query.data ?? (sample && sampleAudit(sample));
  const runId = sample ? "demo" : bill?.run_id;

  return (
    <>
      <PageHeader
        eyebrow={bill && `${bill.transporter_name ?? t("common.unknown")} · ${t(`status.${bill.status}`)} · ${t("audit.documentCount", { count: bill.documents?.length ?? 0 })}`}
        title={bill ? `${t("common.bill")} #${bill.bill_no ?? bill.id}` : t("common.bill")}
        actions={<>
          {bill?.public_url && !sample && <TransporterLink url={bill.public_url} />}
          {runId && <Button asChild variant="secondary" size="sm">
            <Link href={`/trace/${encodeURIComponent(runId)}`}>{t("common.viewTrace")} <ArrowUpRight aria-hidden /></Link>
          </Button>}
        </>}
      />
      {query.isError && (offline || !sample) && <DataProblem sample={offline} retry={() => void query.refetch()}
        message={query.error instanceof ApiError && query.error.status === 404 ? t("audit.notFound") : undefined} />}
      {sample && !offline && <p className="meta-label border-b px-5 py-2">{t("common.demoData")}</p>}
      {query.isPending && <DataSkeleton />}
      {bill && <AuditView key={`${bill.id}:${bill.run_id ?? ""}:${!!sample}`} bill={bill} sample={sample} />}
    </>
  );
}
