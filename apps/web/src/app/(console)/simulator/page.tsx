import { getTranslations } from "next-intl/server";
import { isOffline } from "@/lib/api";
import { getTransporters } from "@/lib/api-server";
import { PageHeader } from "@/components/console/PageHeader";
import { WhatsAppSimulator } from "@/components/console/WhatsAppSimulator";

export default async function SimulatorPage({ searchParams }: { searchParams: Promise<{ phone?: string }> }) {
  const [t, query, transporters] = await Promise.all([
    getTranslations("simulator"), searchParams, getTransporters().catch((error: unknown) => {
      if (isOffline(error)) return null;
      throw error;
    }),
  ]);
  const senders = transporters?.flatMap(({ name, phone }) => phone ? [{ name, phone }] : []);
  return (
    <>
      <PageHeader eyebrow={t("eyebrow")} title={t("title")} />
      <div className="flex min-h-0 flex-1 flex-col items-center gap-3 p-4 md:p-5">
        <p className="hidden max-w-md text-center text-sm text-muted-foreground sm:block">{t("subtitle")}</p>
        <WhatsAppSimulator key={query.phone} senders={senders} initialPhone={query.phone} />
      </div>
    </>
  );
}
