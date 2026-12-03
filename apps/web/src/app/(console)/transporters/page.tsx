import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { getFormatter, getTranslations } from "next-intl/server";
import { PageHeader } from "@/components/console/PageHeader";
import { ReportMoney, ReportUnavailable } from "@/components/console/ReportParts";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatINR } from "@/lib/format";
import { isOffline } from "@/lib/api";
import { getTransporters } from "@/lib/api-server";
import type { HeldFields } from "@/lib/report-fields";

export default async function TransportersPage() {
  const [t, format, rows] = await Promise.all([
    getTranslations("transporters"), getFormatter(),
    getTransporters().catch((error: unknown) => {
      if (isOffline(error)) return null;
      throw error;
    }),
  ]);
  return (
    <>
      <PageHeader title={t("title")} />
      {rows ? (
        <div className="min-w-0 bg-muted p-3 sm:p-5">
          <div className="border bg-background">
            {rows.length ? (
              <Table>
                <TableHeader><TableRow>
                  <TableHead>{t("name")}</TableHead>
                  <TableHead className="hidden lg:table-cell">{t("code")}</TableHead>
                  <TableHead className="hidden lg:table-cell">{t("phone")}</TableHead>
                  <TableHead className="hidden lg:table-cell">{t("language")}</TableHead>
                  <TableHead className="text-right">
                    {t("bills")}<span className="block lg:hidden">{t("openIssuesShort")}</span>
                  </TableHead>
                  <TableHead className="hidden text-right lg:table-cell">{t("openIssues")}</TableHead>
                  <TableHead className="text-right">{t("savings")}</TableHead>
                </TableRow></TableHeader>
                <TableBody>{rows.map((row) => {
                  const hindi = row.preferred_lang === "hi";
                  const lang = (
                    <span className="border bg-muted px-1.5 py-0.5 font-mono text-[11px]">
                      <span aria-hidden="true">{hindi ? "HI" : "EN"}</span>
                      <span className="sr-only">{t(hindi ? "hindi" : "english")}</span>
                    </span>
                  );
                  return (
                    <TableRow key={row.id}>
                      <TableCell className="py-2">
                        <Link href={`/transporters/${row.id}`} className="inline-flex items-center gap-1 font-semibold underline underline-offset-4">
                          {row.name}<ArrowUpRight aria-hidden="true" className="size-3 shrink-0" />
                        </Link>
                        <div className="mt-1 flex flex-wrap items-baseline gap-x-2 gap-y-1 font-mono text-[11px] text-muted-foreground lg:hidden">
                          {row.code && <span>{row.code}</span>}{lang}
                          {row.phone && <span className="basis-full">{row.phone}</span>}
                        </div>
                      </TableCell>
                      <TableCell className="hidden font-mono text-xs lg:table-cell">{row.code ?? "–"}</TableCell>
                      <TableCell className="hidden font-mono text-xs whitespace-nowrap lg:table-cell">{row.phone ?? "–"}</TableCell>
                      <TableCell className="hidden lg:table-cell">{lang}</TableCell>
                      <TableCell className="text-right font-mono">
                        {format.number(row.bills)}
                        <span className="block text-xs text-muted-foreground lg:hidden">{format.number(row.open_issues)}</span>
                      </TableCell>
                      <TableCell className="hidden text-right font-mono lg:table-cell">{format.number(row.open_issues)}</TableCell>
                      <TableCell className="text-xs whitespace-nowrap sm:text-sm">
                        <ReportMoney amount={row.savings} />
                        {(row as HeldFields).held != null && Number((row as HeldFields).held) > 0 && (
                          <span className="block text-right text-[11px] text-muted-foreground">{t("heldAmount", { amount: formatINR((row as HeldFields).held!, true) })}</span>
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}</TableBody>
              </Table>
            ) : <p className="p-4 text-muted-foreground">{t("empty")}</p>}
          </div>
        </div>
      ) : <ReportUnavailable />}
    </>
  );
}
