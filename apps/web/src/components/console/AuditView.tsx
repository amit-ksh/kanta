"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useEffectEvent, useState } from "react";
import { ConfidenceBar, MetaLabel, Money, VerdictChip } from "@/components/audit";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSubmitApproval } from "@/hooks/use-bills";
import type { AuditLine, BillDetail, EvidenceRef } from "@/lib/api";
import type { Bill, Verdict } from "@/lib/mock";
import { ApproveDialog } from "./ApproveDialog";
import { EvidenceViewer } from "./EvidenceViewer";
import { LineOverrideForm } from "./LineOverrideForm";

export function AuditView({ bill, sample }: { bill: BillDetail; sample?: Bill }) {
  const t = useTranslations();
  const locale = useLocale();
  const lines = bill.lines ?? [];
  const documents = bill.documents ?? [];
  const [selected, setSelected] = useState(() => lines.find((line) => line.verdict === "HOLD")?.line_no ?? lines[0]?.line_no);
  const index = lines.findIndex((line) => line.line_no === selected);
  const line = lines[index] ?? lines[0];
  const [location, setLocation] = useState<{ id: string; ref?: EvidenceRef }>();
  const [editing, setEditing] = useState<{ verdict?: AuditLine["verdict"] } | null>(null);
  const [help, setHelp] = useState(false);
  const [approval, setApproval] = useState(false);
  const [seek, setSeek] = useState(0);
  const storageKey = `freight-audit:human:${bill.id}:${bill.run_id ?? ""}`;
  const [human, setHuman] = useState<number[]>(() => {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
      return Array.isArray(saved) ? saved.filter((n) => Number.isInteger(n)) : [];
    } catch {
      return [];
    }
  });
  const submit = useSubmitApproval();
  const billReady = !sample && lines.length > 0;
  const pending = bill.status === "PENDING_APPROVAL";
  const canEdit = billReady && !submit.isPending && ["AUDITED", "WAITING_ON_TRANSPORTER", "PENDING_APPROVAL"].includes(bill.status);

  const refs = (line?.evidence ?? []).filter((ref) => documents.some((doc) => doc.evidence_id === ref.evidence_id));
  const initialRef = refs.find((ref) => ref.t_start != null && documents.some((doc) =>
    doc.evidence_id === ref.evidence_id && (doc.kind === "voice_note" || doc.mime?.startsWith("audio/")))) ?? refs[0];
  const docId = location?.id ?? initialRef?.evidence_id ?? documents[0]?.evidence_id;
  const selectedRef = location?.ref ?? refs.find((ref) => ref.evidence_id === docId);

  function selectLine(next: AuditLine) {
    if (editing) return;
    setSelected(next.line_no);
    setLocation(undefined);
    setSeek((n) => n + 1);
  }

  function showRef(ref: EvidenceRef) {
    if (!ref.evidence_id) return;
    setLocation({ id: ref.evidence_id, ref });
    setSeek((n) => n + 1);
  }

  const onShortcut = useEffectEvent((event: KeyboardEvent) => {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || help || approval) return;
    if (event.target instanceof HTMLElement && event.target.closest("input, textarea, select, [contenteditable=true], [role=dialog]")) return;
    if (event.key === "?") {
      event.preventDefault();
      setHelp(true);
      return;
    }
    if (editing || !line) return;
    switch (event.key.toLowerCase()) {
      case "j":
      case "k": {
        event.preventDefault();
        const next = Math.max(0, Math.min(lines.length - 1, index + (event.key.toLowerCase() === "j" ? 1 : -1)));
        selectLine(lines[next]);
        document.getElementById(`audit-line-${lines[next].line_no}`)?.focus();
        break;
      }
      case "a":
      case "d":
      case "e":
        if (canEdit) {
          event.preventDefault();
          setEditing({ verdict: event.key.toLowerCase() === "a" ? "APPROVE" : event.key.toLowerCase() === "d" ? "DISPUTE" : undefined });
        }
        break;
    }
  });
  useEffect(() => {
    const listener = (event: KeyboardEvent) => onShortcut(event);
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, []);

  const actionReason = sample ? t("audit.sampleReadOnly") : editing ? t("audit.finishEdit")
    : !billReady ? t("audit.noCompletedLines") : bill.open_questions > 0 ? t("audit.resolveQuestions")
      : !pending && bill.status !== "AUDITED" ? t("audit.statusPreventsApproval") : undefined;
  const charge = (item: AuditLine) => item.description || t(`audit.chargeType.${item.charge_type}`);
  const reason = (item: AuditLine) => sample && locale === "hi" ? sample.lines[item.line_no - 1]?.reasonHi ?? item.explanation : item.explanation;

  return (
    <div className="grid flex-1 grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <section className="flex min-w-0 flex-col gap-4 border-b bg-muted p-4 lg:border-r lg:border-b-0" aria-label={t("audit.evidence")}>
        <EvidenceViewer documents={documents} docId={docId}
          onSelect={(id) => { setLocation({ id }); setSeek((n) => n + 1); }}
          refs={location?.ref ? [location.ref, ...refs.filter((ref) => ref !== location.ref)] : refs}
          selectedRef={selectedRef} runId={bill.run_id} sample={!!sample} seekKey={String(seek)} />
        {!!bill.extracted_fields?.length && (
          <details className="border-t pt-3">
            <summary className="cursor-pointer text-sm font-medium">{t("audit.extractedFields")}</summary>
            <dl className="mt-2 divide-y">
              {bill.extracted_fields.map((field, i) => (
                <div key={i} className="grid grid-cols-2 gap-3 py-1.5 text-xs">
                  <dt className="break-all font-mono text-muted-foreground">{field.name}</dt>
                  <dd className="min-w-0 break-words">
                    {documents.some((doc) => doc.evidence_id === field.evidence.evidence_id) ? (
                      <button type="button" className="text-left underline underline-offset-4" onClick={() => showRef(field.evidence)}>
                        {field.value ?? t("common.unknown")}
                      </button>
                    ) : field.value}
                  </dd>
                </div>
              ))}
            </dl>
          </details>
        )}
        <Button variant="link" size="xs" className="mt-auto w-fit px-0" onClick={() => setHelp(true)}>{t("audit.help")}</Button>
      </section>

      <section className="flex min-w-0 flex-col" aria-label={t("audit.lineItems")}>
        <div className="flex-1">
          {lines.length ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("common.charge")}</TableHead>
                  <TableHead>{t("common.verdict")}</TableHead>
                  <TableHead>{t("common.match")}</TableHead>
                  <TableHead className="text-right">{t("common.payable")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {lines.map((item) => {
                  const active = item.line_no === line?.line_no;
                  const why = reason(item);
                  return (
                    <TableRow key={item.line_no} data-state={active ? "selected" : undefined}
                      onClick={() => selectLine(item)} className={active ? "bg-muted shadow-[inset_3px_0_0_var(--signal-500)]" : "cursor-pointer"}>
                      <TableCell className="min-w-36 whitespace-normal">
                        <button id={`audit-line-${item.line_no}`} type="button" aria-pressed={active} className="text-left font-medium"
                          onClick={(event) => { event.stopPropagation(); selectLine(item); }}>
                          {charge(item)}
                        </button>
                        {(why || !!item.rule_ids?.length) && <p className="line-clamp-1 text-xs text-muted-foreground">
                          <span className="font-mono">{item.rule_ids?.join(" · ")}</span>{item.rule_ids?.length && why ? " · " : ""}{why}
                        </p>}
                      </TableCell>
                      <TableCell>
                        <VerdictChip verdict={item.verdict.toLowerCase() as Verdict} />
                        {human.includes(item.line_no) && <MetaLabel as="p" className="mt-1">{t("audit.human")}</MetaLabel>}
                      </TableCell>
                      <TableCell><ConfidenceBar value={item.match_score ?? null} /></TableCell>
                      <TableCell><Money value={item.payable_amount == null ? null : Number(item.payable_amount)} billed={Number(item.billed_amount)} decimals /></TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          ) : <p className="p-4 text-sm text-muted-foreground">{t("audit.noCompletedLines")}</p>}
          {line && (
            <div className="space-y-3 border-b bg-muted px-4 py-3 text-sm">
              {reason(line) && <p className="wrap-break-word">{reason(line)}</p>}
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                {line.matched_rate_line_code && <span>
                  <MetaLabel className="mr-2">{t("audit.matchedRate")}</MetaLabel><code>{line.matched_rate_line_code}</code>
                </span>}
                {line.matched_shipment_lr && <span><MetaLabel className="mr-2">{t("audit.matchedLr")}</MetaLabel><code>{line.matched_shipment_lr}</code></span>}
                {refs.map((ref, i) => {
                  const doc = documents.find((item) => item.evidence_id === ref.evidence_id);
                  return doc && <Button key={i} variant="link" size="xs" className="px-0" onClick={() => showRef(ref)}>
                    {t(`audit.documentKind.${doc.kind}`)}
                  </Button>;
                })}
                {canEdit && !editing && <Button variant="outline" size="xs" className="ml-auto" onClick={() => setEditing({})}>
                  {t("audit.editLine")}
                </Button>}
              </div>
              {line.payable_amount != null && Number(line.payable_amount) !== Number(line.billed_amount) && (
                <p className="flex flex-wrap items-center gap-2 text-xs">
                  <MetaLabel>{t("common.computed")}</MetaLabel>
                  <Money value={Number(line.billed_amount)} decimals /> →
                  <Money value={Number(line.payable_amount)} decimals /> ({t("audit.formula")})
                </p>
              )}
              {canEdit && editing && <LineOverrideForm key={line.line_no} billId={bill.id} line={line}
                preset={editing.verdict} onClose={() => setEditing(null)} onSaved={() => {
                  const updated = [...new Set([...human, line.line_no])];
                  setHuman(updated);
                  try {
                    localStorage.setItem(storageKey, JSON.stringify(updated));
                  } catch {
                    // The marker is kept in memory if storage is unavailable.
                  }
                  setEditing(null);
                  requestAnimationFrame(() => document.getElementById(`audit-line-${line.line_no}`)?.focus());
                }} />}
            </div>
          )}
          <section className="p-4" aria-labelledby="audit-messages">
            <h2 id="audit-messages" className="font-display text-xl">{t("audit.messages")}</h2>
            {!bill.messages?.length ? <p className="mt-2 text-sm text-muted-foreground">{t("audit.noMessages")}</p> : (
              <ul className="mt-2 divide-y border-y">
                {bill.messages.map((message, i) => (
                  <li key={i} className="py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <MetaLabel>{t(`audit.messageKind.${message.kind}`)}</MetaLabel>
                      <MetaLabel>{t(`audit.messageLanguage.${message.lang}`)}</MetaLabel>
                      <MetaLabel className={message.guard_passed ? "text-approve" : "text-dispute"}>
                        {t(message.guard_passed ? "audit.guardPassed" : "audit.guardBlocked")}
                      </MetaLabel>
                    </div>
                    {!!message.guard_reasons?.length && <ul className="mt-1 list-inside list-disc text-xs text-muted-foreground">
                      {message.guard_reasons.map((item, i) => <li key={i}>{item}</li>)}
                    </ul>}
                    <p lang={message.lang} className="mt-2 whitespace-pre-wrap text-sm">{message.body}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <footer className="sticky bottom-0 z-10 flex flex-wrap items-center justify-between gap-3 border-t-2 border-foreground bg-background px-4 py-3">
          <div className="flex flex-wrap items-center gap-4">
            <div><MetaLabel as="p">{t("common.billed")}</MetaLabel><Money value={Number(bill.total_billed)} decimals className="text-left" /></div>
            <div><MetaLabel as="p">{t("common.payable")}</MetaLabel><Money value={Number(bill.total_payable)} decimals className="text-left text-lg font-semibold" /></div>
          </div>
          <div className="space-y-1">
            {pending ? <Button arrow disabled={!!actionReason} aria-describedby={actionReason ? "approval-unavailable" : undefined} onClick={() => setApproval(true)}>
              {t("approvals.approve")} <Money value={Number(bill.total_payable)} decimals />
            </Button> : <Button arrow disabled={!!actionReason || submit.isPending} aria-describedby={actionReason ? "approval-unavailable" : undefined}
              onClick={() => submit.mutate(bill.id)}>
              {t(submit.isPending ? "common.saving" : "audit.sendForApproval")}
            </Button>}
            {actionReason && <p id="approval-unavailable" className="text-xs text-muted-foreground">{actionReason}</p>}
            {submit.isError && <p role="alert" className="text-xs text-destructive">{t("audit.submitError")}</p>}
          </div>
        </footer>
      </section>

      {approval && <ApproveDialog id={bill.id} onClose={() => setApproval(false)} />}
      <Dialog open={help} onOpenChange={setHelp}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle className="font-display text-2xl">{t("audit.help")}</DialogTitle>
            <DialogDescription>{t("audit.helpDescription")}</DialogDescription>
          </DialogHeader>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
            {(["jk", "a", "d", "e", "question"] as const).map((key) => (
              <div key={key} className="contents">
                <dt><kbd className="border bg-card px-1.5 py-0.5 font-mono">{key === "jk" ? "j / k" : key === "question" ? "?" : key}</kbd></dt>
                <dd>{t(`audit.keys.${key}`)}</dd>
              </div>
            ))}
          </dl>
        </DialogContent>
      </Dialog>
    </div>
  );
}
