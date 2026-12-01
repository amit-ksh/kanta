import { useTranslations } from "next-intl";
import { Money } from "@/components/audit";
import { PageHeader } from "@/components/console/PageHeader";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { contracts } from "@/lib/mock";

export default function ContractsPage() {
  const t = useTranslations("contracts");
  return (
    <>
      <PageHeader eyebrow={t("eyebrow")} title={t("title")} />
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("rateId")}</TableHead>
              <TableHead>{t("lane")}</TableHead>
              <TableHead>{t("vehicle")}</TableHead>
              <TableHead className="text-right">{t("baseRate")}</TableHead>
              <TableHead className="text-right">{t("freeHours")}</TableHead>
              <TableHead className="text-right">{t("detention")}</TableHead>
              <TableHead className="text-right">{t("freeDrops")}</TableHead>
              <TableHead className="text-right">{t("extraDrop")}</TableHead>
              <TableHead>{t("validTo")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {contracts.map((r) => (
              <TableRow key={r.id}>
                <TableCell className="font-mono text-[13px]">{r.id}</TableCell>
                <TableCell>{r.lane}</TableCell>
                <TableCell>{r.vehicle}</TableCell>
                <TableCell><Money value={r.baseRate} /></TableCell>
                <TableCell className="text-right font-mono">{r.freeHours}</TableCell>
                <TableCell><Money value={r.detention} /></TableCell>
                <TableCell className="text-right font-mono">{r.freeDrops}</TableCell>
                <TableCell><Money value={r.extraDrop} /></TableCell>
                <TableCell className="text-[13px]">{r.validTo}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </>
  );
}
