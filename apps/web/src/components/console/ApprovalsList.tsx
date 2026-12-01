"use client";

import Link from "next/link";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Money } from "@/components/audit";
import { Button } from "@/components/ui/button";
import type { BillListItem } from "@/lib/api";
import { ApproveDialog } from "./ApproveDialog";

export function ApprovalsList({ items, sample = false }: { items: BillListItem[]; sample?: boolean }) {
  const t = useTranslations();
  const [target, setTarget] = useState<string | null>(null);
  return (
    <>
      {items.length === 0 && <p className="px-5 py-8 text-muted-foreground">{t("approvals.empty")}</p>}
      <ul>
        {items.map((bill) => (
          <li key={bill.id} className="flex flex-wrap items-center gap-4 border-t px-5 py-3">
            <div className="min-w-[200px] flex-1">
              <div className="font-medium">{bill.transporter ?? t("common.unknown")}</div>
              <div className="font-mono text-xs text-muted-foreground">{bill.bill_no ?? bill.id}</div>
            </div>
            <div className="w-28">
              <span className="meta-label block text-right">{t("common.billed")}</span>
              <Money value={Number(bill.total_billed)} decimals />
            </div>
            <div className="w-28">
              <span className="meta-label block text-right">{t("common.payable")}</span>
              <Money value={Number(bill.total_payable)} decimals />
            </div>
            <Button asChild variant="outline" size="sm">
              <Link href={`/audits/${encodeURIComponent(bill.id)}`}>{t("approvals.review")}</Link>
            </Button>
            <div className="flex w-32 justify-end">
              {bill.status === "PENDING_APPROVAL" ? (
                <Button variant="secondary" size="sm" disabled={sample} onClick={() => setTarget(bill.id)}>
                  {t("approvals.approve")}
                </Button>
              ) : (
                <span className="meta-label text-right text-approve">{t(`status.${bill.status}`)}</span>
              )}
            </div>
          </li>
        ))}
      </ul>
      {target && <ApproveDialog key={target} id={target} onClose={() => setTarget(null)} />}
    </>
  );
}
