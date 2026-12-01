import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/console/PageHeader";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { transporters } from "@/lib/mock";

export default function TransportersPage() {
  const t = useTranslations("transporters");
  return (
    <>
      <PageHeader eyebrow={t("eyebrow")} title={t("title")} />
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("name")}</TableHead>
              <TableHead>{t("gstin")}</TableHead>
              <TableHead>{t("phone")}</TableHead>
              <TableHead>{t("language")}</TableHead>
              <TableHead className="text-right">{t("bills")}</TableHead>
              <TableHead className="text-right">{t("disputed")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {transporters.map((r) => (
              <TableRow key={r.id}>
                <TableCell className="font-medium">{r.name}</TableCell>
                <TableCell className="font-mono text-[13px]">{r.gstin}</TableCell>
                <TableCell className="font-mono text-[13px]">{r.phone}</TableCell>
                <TableCell className="uppercase">{r.lang}</TableCell>
                <TableCell className="text-right font-mono">{r.bills}</TableCell>
                <TableCell className="text-right font-mono">{r.disputed}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </>
  );
}
