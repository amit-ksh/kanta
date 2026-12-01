import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/console/PageHeader";
import { WhatsAppSimulator } from "@/components/console/WhatsAppSimulator";

export default function SimulatorPage() {
  const t = useTranslations("simulator");
  return (
    <>
      <PageHeader eyebrow={t("eyebrow")} title={t("title")} />
      <div className="flex flex-col items-center gap-6 p-6">
        <p className="max-w-md text-center text-sm text-muted-foreground">{t("subtitle")}</p>
        <WhatsAppSimulator />
      </div>
    </>
  );
}
