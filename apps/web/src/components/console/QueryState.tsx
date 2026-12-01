"use client";

import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { MetaLabel } from "@/components/audit";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

export function DataProblem({ sample, message, retry }: { sample?: boolean; message?: string; retry: () => void }) {
  const t = useTranslations("common");
  return (
    <div role="status" className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b px-5 py-2">
      {sample ? <MetaLabel>{t("offlineSample")}</MetaLabel> : <p className="text-sm">{message ?? t("loadError")}</p>}
      <Button variant="link" size="xs" onClick={retry}>{t("retry")}</Button>
    </div>
  );
}

export function DataSkeleton({ rows = 4 }: { rows?: number }) {
  const t = useTranslations("common");
  return (
    <div role="status" aria-label={t("loading")} className="grid gap-2 p-5">
      {Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-10 rounded-none" />)}
    </div>
  );
}

export function ReportUnavailable() {
  const router = useRouter();
  return <DataProblem retry={() => router.refresh()} />;
}
