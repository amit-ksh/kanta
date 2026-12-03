import { getTranslations } from "next-intl/server";
import { ContractsDirectory } from "@/components/console/ContractsDirectory";
import { PageHeader } from "@/components/console/PageHeader";
import { ReportUnavailable } from "@/components/console/ReportParts";
import { isOffline } from "@/lib/api";
import { getContracts } from "@/lib/api-server";

export default async function ContractsPage() {
  const [t, contracts] = await Promise.all([
    getTranslations("contracts"),
    getContracts().catch((error: unknown) => {
      if (isOffline(error)) return null;
      throw error;
    }),
  ]);
  return (
    <>
      <PageHeader title={t("title")} />
      {contracts ? <ContractsDirectory contracts={contracts} /> : <ReportUnavailable />}
    </>
  );
}
