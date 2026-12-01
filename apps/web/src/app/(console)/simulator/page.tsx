import { getTranslations } from "next-intl/server";
import { getTransporters, isOffline } from "@/lib/api";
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
      <div className="flex flex-col items-center gap-6 p-6">
        <p className="max-w-md text-center text-sm text-muted-foreground">{t("subtitle")}</p>
        <WhatsAppSimulator key={query.phone} senders={senders} initialPhone={query.phone} />
      </div>
    </>
  );
}
