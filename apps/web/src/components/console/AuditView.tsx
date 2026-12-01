"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useEffectEvent, useState } from "react";
import { ConfidenceBar, MetaLabel, Money, VerdictChip } from "@/components/audit";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSubmitApproval } from "@/hooks/use-bills";
import type { AuditLine, BillDetail, EvidenceRef } from "@/lib/api";
import { lineTitle } from "@/lib/line-title";
import type { Bill, Verdict } from "@/lib/mock";
import { ApproveDialog } from "./ApproveDialog";
import { EvidenceViewer } from "./EvidenceViewer";
import { LineOverrideForm } from "./LineOverrideForm";
import { MessagesPanel } from "./MessagesPanel";

/** Amount, LR and numeric description tokens that a voice note would mention for this line. */
function lineTokens(line?: AuditLine) {
  if (!line) return undefined;
  const amount = (value?: string | null) => value != null && Number.isFinite(Number(value)) && Number(value) > 0 ? String(Math.round(Number(value))) : null;
  const numbers = (line.description ?? "").match(/\d{2,}/g) ?? [];
  return [amount(line.billed_amount), amount(line.payable_amount), line.lr_no, ...numbers].filter((token): token is string => !!token);
}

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
  const overrides = bill.overrides ?? [];
  const lastOverride = (lineNo: number) => overrides.findLast((item) => item.line_no === lineNo);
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
  const charge = (item: AuditLine) => sample && item.description ? item.description
    : lineTitle(item as Parameters<typeof lineTitle>[0], locale === "hi" ? "hi" : "en", (type) => t(`audit.chargeType.${type}`));
  const reason = (item: AuditLine) => sample && locale === "hi" ? sample.lines[item.line_no - 1]?.reasonHi ?? item.explanation : item.explanation;

  return (
    <div className="grid flex-1 grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <section className="flex min-w-0 flex-col gap-4 border-b bg-muted p-4 lg:border-r lg:border-b-0" aria-label={t("audit.evidence")}>
        <EvidenceViewer documents={documents} transcripts={bill.transcripts ?? undefined} docId={docId}
          onSelect={(id) => { setLocation({ id }); setSeek((n) => n + 1); }}
          refs={location?.ref ? [location.ref, ...refs.filter((ref) => ref !== location.ref)] : refs}
          selectedRef={selectedRef} runId={bill.run_id} sample={!!sample} seekKey={String(seek)} tokens={lineTokens(line)} />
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
                        {(why || !!item.rule_ids?.length) && <div className="mt-0.5 flex items-center gap-1.5 text-xs text-muted-foreground">
                          {item.rule_ids?.slice(0, 2).map((id) => <span key={id} className="shrink-0 bg-card px-1 font-mono text-[11px]">{id}</span>)}
                          {(item.rule_ids?.length ?? 0) > 2 && <span className="shrink-0 font-mono text-[11px]" title={item.rule_ids?.join(" · ")}>+{item.rule_ids!.length - 2}</span>}
                          <span className="line-clamp-1">{why}</span>
                        </div>}
                      </TableCell>
                      <TableCell>
                        <VerdictChip verdict={item.verdict.toLowerCase() as Verdict} />
                        {!!lastOverride(item.line_no) && <MetaLabel as="p" className="mt-1">{t("audit.human")}</MetaLabel>}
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
              {reason(line) && reason(line) !== lastOverride(line.line_no)?.note && (
                <p className="wrap-break-word">{reason(line)}</p>
              )}
              {lastOverride(line.line_no) && (
                <p className="border-l-[3px] border-foreground pl-3 wrap-anywhere text-xs">
                  <MetaLabel className="mr-2">{t("audit.human")}</MetaLabel>
                  {t("audit.overrideBy", { name: lastOverride(line.line_no)?.by ?? t("common.unknown"), verdict: t(`verdict.${lastOverride(line.line_no)!.verdict.toLowerCase()}`) })}
                  {" · "}{lastOverride(line.line_no)?.note}
                </p>
              )}
              {line.description && !sample && <p className="wrap-break-word text-xs text-muted-foreground">
                <MetaLabel className="mr-2">{t("audit.rawDescription")}</MetaLabel><span className="font-mono">{line.description}</span>
              </p>}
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
                  setEditing(null);
                  requestAnimationFrame(() => document.getElementById(`audit-line-${line.line_no}`)?.focus());
                }} />}
            </div>
          )}
          <MessagesPanel messages={bill.messages ?? []} canRelease={!sample} />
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
