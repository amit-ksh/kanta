"use client";

import { ArrowUpRight, Check } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";
import { MetaLabel } from "@/components/audit";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useReleaseMessage } from "@/hooks/use-bills";
import type { BillMessage } from "@/lib/api";
import { cn } from "@/lib/utils";

const tone: Record<string, string> = {
  sent: "text-approve", needs_review: "text-hold", blocked: "text-dispute", delivery_failed: "text-dispute", draft: "text-muted-foreground",
};

function ReleaseDialog({ message, onClose }: { message: BillMessage; onClose: () => void }) {
  const t = useTranslations("audit");
  const release = useReleaseMessage();
  const [approver, setApprover] = useState("");
  return (
    <Dialog open onOpenChange={(open) => { if (!open && !release.isPending) onClose(); }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="font-display text-2xl">{t("releaseTitle")}</DialogTitle>
          <DialogDescription>{t("releaseBody")}</DialogDescription>
        </DialogHeader>
        <p lang={message.lang ?? undefined} className={cn("max-h-40 overflow-auto wrap-anywhere whitespace-pre-wrap bg-card p-3 text-sm", message.lang === "hi" && "deva")}>
          {message.body}
        </p>
        <form className="grid gap-4" onSubmit={async (event) => {
          event.preventDefault();
          if (!approver.trim() || release.isPending) return;
          try {
            await release.mutateAsync({ id: message.id, approver: approver.trim() });
            onClose();
          } catch {
            // Keep the dialog open for retry.
          }
        }}>
          <label className="grid gap-1 text-sm">
            {t("releaseApprover")}
            <Input autoComplete="name" required maxLength={100} value={approver} onChange={(event) => setApprover(event.target.value)} />
          </label>
          {release.isError && <p role="alert" className="text-sm text-destructive">{t("releaseError")}</p>}
          <DialogFooter>
            <Button type="button" variant="ghost" disabled={release.isPending} onClick={onClose}>{t("cancel")}</Button>
            <Button arrow type="submit" disabled={!approver.trim() || release.isPending}>
              {t(release.isPending ? "releasing" : "releaseConfirm")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function MessagesPanel({ messages, canRelease }: { messages: BillMessage[]; canRelease: boolean }) {
  const t = useTranslations("audit");
  const format = useFormatter();
  const [target, setTarget] = useState<BillMessage>();
  const sorted = [...messages].sort((a, b) => a.seq - b.seq);
  return (
    <section className="p-4" aria-labelledby="audit-messages">
      <h2 id="audit-messages" className="font-display text-xl">{t("messages")}</h2>
      {!sorted.length ? <p className="mt-2 text-sm text-muted-foreground">{t("noMessages")}</p> : (
        <ul className="mt-2 divide-y border-y">
          {sorted.map((message) => (
            <li key={message.id} className={cn("py-3", message.status === "blocked" && "border-l-[3px] border-dispute pl-3",
              message.status === "needs_review" && "border-l-[3px] border-hold pl-3")}>
              <div className="flex flex-wrap items-center gap-2">
                <MetaLabel>{t.has(`messageKind.${message.kind}`) ? t(`messageKind.${message.kind}`) : message.kind}</MetaLabel>
                {message.lang && <MetaLabel>{t.has(`messageLanguage.${message.lang}`) ? t(`messageLanguage.${message.lang}`) : message.lang}</MetaLabel>}
                <MetaLabel className={cn("inline-flex items-center gap-1", tone[message.status])}>
                  {message.status === "sent" && <Check aria-hidden className="size-3" strokeWidth={3} />}
                  {t(`messageStatus.${message.status}`)}
                </MetaLabel>
                <span className="font-mono text-[11px] text-muted-foreground">
                  {format.dateTime(new Date(message.created_at), { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" })}
                </span>
                {message.status === "needs_review" && canRelease && (
                  <Button size="xs" className="ml-auto" onClick={() => setTarget(message)}>
                    {t("release")} <ArrowUpRight aria-hidden />
                  </Button>
                )}
              </div>
              {message.released_by && <p className="mt-1 text-xs text-muted-foreground">{t("releasedBy", { name: message.released_by })}</p>}
              {!!message.guard_reasons?.length && <ul className="mt-1 list-inside list-disc text-xs text-muted-foreground">
                {message.guard_reasons.map((item, i) => <li key={i}>{item}</li>)}
              </ul>}
              <p lang={message.lang ?? undefined} className={cn("mt-2 wrap-anywhere whitespace-pre-wrap text-sm", message.lang === "hi" && "deva",
                message.status === "blocked" && "text-muted-foreground line-through decoration-1")}>{message.body}</p>
            </li>
          ))}
        </ul>
      )}
      {target && <ReleaseDialog key={target.id} message={target} onClose={() => setTarget(undefined)} />}
    </section>
  );
}
