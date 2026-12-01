"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useOverrideLine } from "@/hooks/use-bills";
import type { AuditLine, BillDetail } from "@/lib/api";

type Verdict = AuditLine["verdict"];
const verdicts: Verdict[] = ["APPROVE", "REDUCE", "DISPUTE", "HOLD", "ASK"];

export function LineOverrideForm({ billId, line, preset, onClose, onSaved }: {
  billId: string;
  line: AuditLine;
  preset?: Verdict;
  onClose: () => void;
  onSaved: (updated: BillDetail) => void;
}) {
  const t = useTranslations();
  const mutation = useOverrideLine();
  const [verdict, setVerdict] = useState(preset ?? line.verdict);
  const [payable, setPayable] = useState(preset === "APPROVE" ? line.billed_amount
    : preset === "DISPUTE" ? "0.00" : line.payable_amount ?? "");
  const [note, setNote] = useState("");
  const amountValid = verdict === "ASK" || (/^\d+(\.\d{1,2})?$/.test(payable) && Number(payable) <= Number(line.billed_amount));

  return (
    <form className="grid gap-3 border-t pt-3" onSubmit={async (event) => {
      event.preventDefault();
      if (mutation.isPending || !amountValid || !note.trim()) return;
      try {
        onSaved(await mutation.mutateAsync({
          id: billId, line: line.line_no,
          patch: { verdict, payable_amount: verdict === "ASK" ? null : payable, note: note.trim() },
        }));
      } catch {
        // Retain the values entered so the user can retry.
      }
    }}>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm">
          {t("common.verdict")}
          <select value={verdict} onChange={(event) => setVerdict(event.target.value as Verdict)}
            className="h-10 border border-input bg-background px-3">
            {verdicts.map((value) => <option key={value} value={value}>{t(`verdict.${value.toLowerCase()}`)}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          {t("common.payable")}
          <Input inputMode="decimal" disabled={verdict === "ASK"} required={verdict !== "ASK"}
            value={verdict === "ASK" ? "" : payable} onChange={(event) => setPayable(event.target.value)}
            aria-invalid={!!payable && !amountValid} autoComplete="off" />
        </label>
      </div>
      {!amountValid && payable && <p className="text-sm text-destructive">{t("audit.amountRange")}</p>}
      <label className="grid gap-1 text-sm">
        {t("audit.overrideNote")}
        <textarea required maxLength={2000} rows={2} value={note} onChange={(event) => setNote(event.target.value)}
          className="min-h-14 border border-input bg-background px-3 py-2" />
      </label>
      {mutation.isError && <p className="text-sm text-destructive" role="alert">{t("audit.overrideError")}</p>}
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" disabled={mutation.isPending} onClick={onClose}>{t("common.cancel")}</Button>
        <Button type="submit" variant="secondary" size="sm" disabled={!note.trim() || !amountValid || mutation.isPending}>
          {t(mutation.isPending ? "common.saving" : "audit.saveOverride")}
        </Button>
      </div>
    </form>
  );
}
