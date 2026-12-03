"use client";

import { useTranslations } from "next-intl";
import { Money } from "@/components/audit";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useSessionUser } from "@/components/session";
import { useExportApproved } from "@/hooks/use-bills";
import type { BillListItem } from "@/lib/api";

export function ExportDialog({ bills, onClose }: { bills: BillListItem[]; onClose: () => void }) {
  const t = useTranslations();
  const mutation = useExportApproved();
  const user = useSessionUser();
  const total = bills.reduce((sum, bill) => sum + Math.round(Number(bill.total_payable) * 100), 0) / 100;

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !mutation.isPending) onClose(); }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="font-display text-2xl">{t("approvals.exportTitle")}</DialogTitle>
          <DialogDescription>{t("approvals.exportBody", { count: bills.length })}</DialogDescription>
        </DialogHeader>
        <Money value={total} decimals className="bg-card p-4 text-xl font-semibold" />
        <form className="grid gap-4" onSubmit={(event) => {
          event.preventDefault();
          if (!bills.length || mutation.isPending) return;
          mutation.mutate(undefined, { onSuccess: onClose });
        }}>
          {user && <p className="text-sm text-muted-foreground">{t("approvals.signedApprover", { name: user.display_name })}</p>}
          {mutation.isError && <p role="alert" className="text-sm text-destructive">{t("approvals.exportError")}</p>}
          <DialogFooter>
            <Button type="button" variant="ghost" disabled={mutation.isPending} onClick={onClose}>{t("common.cancel")}</Button>
            <Button arrow type="submit" disabled={!bills.length || mutation.isPending}>
              {t(mutation.isPending ? "common.saving" : "approvals.confirmExport")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
