"use client";

import { useTranslations } from "next-intl";
import { Money } from "@/components/audit";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useSessionUser } from "@/components/session";
import { useApprove, useBill } from "@/hooks/use-bills";
import { DataProblem, DataSkeleton } from "./QueryState";

export function ApproveDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const t = useTranslations();
  const query = useBill(id);
  const { data: bill } = query;
  const mutation = useApprove();
  const user = useSessionUser();
  const canApprove = bill?.status === "PENDING_APPROVAL" && !bill.open_questions && !!bill.lines?.length && !query.isError && !query.isFetching;

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !mutation.isPending) onClose(); }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="font-display text-2xl">{t("approvals.approveTitle")}</DialogTitle>
          <DialogDescription>{bill
            ? t("approvals.confirmBill", { bill: bill.bill_no ?? bill.id, count: bill.lines?.length ?? 0 })
            : t("approvals.confirmDetails")}</DialogDescription>
        </DialogHeader>
        {query.isPending && <DataSkeleton rows={2} />}
        {query.isError && <DataProblem retry={() => void query.refetch()} />}
        {bill && <Money value={Number(bill.total_payable)} decimals className="bg-card p-4 text-xl font-semibold" />}
        <form className="grid gap-4" onSubmit={async (event) => {
          event.preventDefault();
          if (!canApprove || mutation.isPending) return;
          try {
            await mutation.mutateAsync({ id, });
            onClose();
          } catch {
            // Keep the form open for retry.
          }
        }}>
          {user && <p className="text-sm text-muted-foreground">{t("approvals.signedApprover", { name: user.display_name })}</p>}
          {bill && !canApprove && !query.isError && !query.isFetching && <p className="text-sm text-muted-foreground">{t("approvals.unavailable")}</p>}
          {mutation.isError && <p role="alert" className="text-sm text-destructive">{t("approvals.approveError")}</p>}
          <DialogFooter>
            <Button type="button" variant="ghost" disabled={mutation.isPending} onClick={onClose}>{t("common.cancel")}</Button>
            <Button arrow type="submit" disabled={!canApprove || mutation.isPending}>
              {t(mutation.isPending ? "common.saving" : "approvals.confirmApprove")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
