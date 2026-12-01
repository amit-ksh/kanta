"use client";

import { ArrowUpRight, FileText, Paperclip, SendHorizontal, X } from "lucide-react";
import Link from "next/link";
import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { useBill } from "@/hooks/use-bills";
import { useConversation } from "@/hooks/use-conversation";
import { absoluteUrl, isOffline, postMessage } from "@/lib/api";
import { simulatorSeed } from "@/lib/mock";
import { cn } from "@/lib/utils";
import { DataProblem, DataSkeleton } from "./QueryState";

// Sender choices for the existing offline simulator demo.
const offlineSenders = [
  { name: "Shree Ram Roadlines", phone: "+919800001204" },
  { name: "Western Axis Carriers", phone: "+919800001205" },
  { name: "Deccan Goods Express", phone: "+919800001206" },
];

export function WhatsAppSimulator({ senders = offlineSenders, initialPhone }: {
  senders?: { name: string; phone: string }[];
  initialPhone?: string;
}) {
  const t = useTranslations("simulator");
  const [phone, setPhone] = useState(() => senders.find((sender) => sender.phone === initialPhone)?.phone
    ?? senders[0]?.phone ?? "");
  if (!phone) return <p className="text-sm text-muted-foreground">{t("noSenders")}</p>;

  return (
    <div className="flex min-h-0 w-full max-w-sm flex-1 flex-col gap-3">
      <label className="grid gap-1 text-sm">
        {t("sender")}
        <select className="h-10 w-full border border-input bg-background px-3" value={phone} onChange={(event) => setPhone(event.target.value)}>
          {senders.map((sender) => <option key={sender.phone} value={sender.phone}>{sender.name} · {sender.phone}</option>)}
        </select>
      </label>
      <Conversation key={phone} phone={phone} />
    </div>
  );
}

function Conversation({ phone }: { phone: string }) {
  const t = useTranslations("simulator");
  const format = useFormatter();
  const client = useQueryClient();
  const query = useConversation(phone);
  const post = useMutation({ mutationFn: postMessage });
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const sample = !query.data && isOffline(query.error);
  const billId = query.data?.findLast((message) => !!message.bill_id)?.bill_id;
  const bill = useBill(billId ?? "", true);
  const [waiting, setWaiting] = useState<{ until: number; outCount: number; billId: string }>();
  const [now, setNow] = useState(() => Date.now());
  const timeOf = (iso: string) => format.dateTime(new Date(iso), { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" });
  const conversation = (query.data ?? []).map((message) => {
    const mime = message.attachment?.mime ?? message.media_mime;
    return {
      id: message.id,
      seq: message.seq,
      kind: message.status === "needs_review" || message.status === "blocked" ? message.status : "message" as const,
      dir: message.direction === "in" ? "out" : "in",
      text: message.body ?? "",
      lang: message.lang,
      time: timeOf(message.created_at),
      file: message.attachment ? { name: message.attachment.name, href: absoluteUrl(message.attachment.url) }
        : message.media_uri ? { name: t(mime === "application/pdf" ? "pdfAttachment" : mime?.startsWith("image/") ? "imageAttachment"
          : mime?.startsWith("audio/") ? "voiceAttachment" : "attachment"), href: absoluteUrl(message.media_uri) } : undefined,
    };
  });
  // Held / blocked agent drafts are not delivered, so they come from the bill detail rather than the conversation.
  const known = new Set(conversation.map((message) => message.id));
  const held = (bill.data?.messages ?? [])
    .filter((message) => (message.status === "needs_review" || message.status === "blocked") && !known.has(message.id))
    .map((message) => ({
      id: message.id, seq: message.seq, kind: message.status as "needs_review" | "blocked", dir: "in" as const,
      text: "", lang: message.lang, time: timeOf(message.created_at), file: undefined,
    }));
  const outCount = conversation.filter((message) => message.dir === "in").length + held.length;
  const live = [...conversation, ...held].sort((a, b) => a.seq - b.seq);
  const messages = query.data ? live
    : sample && phone === offlineSenders[0].phone ? simulatorSeed.map((message) => ({
      ...message, seq: 0, kind: "message" as const, lang: undefined, file: message.attachment ? { name: message.attachment, href: "" } : undefined,
    })) : [];
  const last = messages.at(-1)?.id;
  const countdown = waiting ? Math.max(0, Math.ceil((waiting.until - now) / 1000)) : 0;
  // The wait ends when the agent has answered (or held a draft), or after two minutes.
  const isWaiting = !!waiting && outCount <= waiting.outCount && now <= waiting.until + 120000;

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [last, isWaiting]);

  useEffect(() => {
    if (!isWaiting) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [isWaiting]);

  const clearFile = () => {
    setFile(null);
    if (fileRef.current) fileRef.current.value = "";
  };

  async function send() {
    if ((!text.trim() && !file) || post.isPending) return;
    try {
      const queued = await post.mutateAsync({ phone, text: text.trim(), file: file ?? undefined });
      setNow(Date.now());
      setWaiting({ until: Date.now() + (queued.runs_after_seconds ?? 0) * 1000, outCount, billId: queued.bill_id });
      setText("");
      clearFile();
      void client.invalidateQueries({ queryKey: ["conversation", phone] });
      void client.invalidateQueries({ queryKey: ["bills"] });
    } catch {
      // Keep the message and attachment in the composer for retry.
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {query.isError && <DataProblem sample={sample} retry={() => void query.refetch()} />}
      <div className="flex min-h-[380px] flex-1 flex-col overflow-hidden rounded-[28px] border-[10px] border-ink bg-wa-canvas">
        <div className="bg-secondary px-3.5 py-2.5 text-[13px] font-semibold text-secondary-foreground">{t("contact")}</div>
        <div ref={logRef} className="relative flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto p-3 text-ink" role="log" aria-live="polite">
          {query.isPending && <DataSkeleton rows={3} />}
          {!query.isPending && !query.isError && messages.length === 0 && <p className="p-2 text-sm">{t("empty")}</p>}
          {messages.map((message) => {
            if (message.kind !== "message") return (
              <p key={message.id} role="note" className="self-center bg-background/70 px-2.5 py-1 text-center text-[11px] text-steel-600">
                {t(message.kind === "blocked" ? "blocked" : "heldForReview")}
              </p>
            );
            const hindi = message.lang === "hi" || /[ऀ-ॿ]/u.test(message.text);
            return (
              <div key={message.id} className={cn(
                "max-w-[82%] rounded-[8px] px-2.5 py-[7px] text-[13px] wrap-break-word whitespace-pre-wrap text-ink",
                message.dir === "in" ? "self-start bg-wa-in" : "self-end bg-wa-out",
              )}>
                {message.file && (message.file.href
                  ? <a href={message.file.href} target="_blank" rel="noreferrer"
                    className="mb-1 flex items-center gap-1 rounded bg-muted px-2 py-1 font-mono text-xs underline-offset-2 hover:underline">
                    <FileText className="size-3 shrink-0" aria-hidden /><span className="truncate">{message.file.name}</span>
                    <span className="sr-only">{t("openFile")}</span><ArrowUpRight className="size-3 shrink-0" aria-hidden />
                  </a>
                  : <div className="mb-1 flex items-center gap-1 rounded bg-muted px-2 py-1 font-mono text-xs">
                    <Paperclip className="size-3 shrink-0" aria-hidden />{message.file.name}
                  </div>)}
                {message.text && <span lang={hindi ? "hi" : undefined} className={hindi ? "deva" : undefined}>{message.text}</span>}
                <small className="block text-right text-[11px] text-steel-600">{message.time}</small>
              </div>
            );
          })}
          {isWaiting && <p role="status" className="self-center bg-background/70 px-2.5 py-1 text-center text-[11px] text-steel-600">
            {countdown > 0 ? t("waiting", { seconds: countdown }) : t("working")}
          </p>}
        </div>
        {file && (
          <div className="flex items-center justify-between gap-2 bg-wa-in px-3 py-1 font-mono text-xs text-ink">
            <span className="truncate">{file.name}</span>
            <Button type="button" size="icon-xs" variant="ghost" aria-label={t("remove")} disabled={post.isPending} onClick={clearFile}>
              <X aria-hidden />
            </Button>
          </div>
        )}
        <form onSubmit={(event) => { event.preventDefault(); void send(); }} className="flex items-center gap-1.5 bg-wa-canvas p-2">
          <input ref={fileRef} type="file" className="hidden" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
          <Button type="button" variant="ghost" size="icon-sm" className="rounded-full text-ink" aria-label={t("attach")}
            disabled={post.isPending} onClick={() => fileRef.current?.click()}>
            <Paperclip aria-hidden />
          </Button>
          <input value={text} onChange={(event) => setText(event.target.value)} placeholder={t("placeholder")}
            aria-label={t("placeholder")} disabled={post.isPending}
            className="h-9 min-w-0 flex-1 rounded-full border-0 bg-background px-3 text-[13px] text-foreground" />
          <Button type="submit" variant="secondary" size="icon-sm" className="rounded-full" aria-label={t("send")}
            disabled={post.isPending || (!text.trim() && !file)}>
            <SendHorizontal aria-hidden />
          </Button>
        </form>
      </div>
      {post.isError && <DataProblem message={t("sendError")} retry={() => void send()} />}
      {billId && <Button asChild size="sm" className="self-start">
        <Link href={`/audits/${encodeURIComponent(billId)}`}>{t("viewAudit")} <ArrowUpRight aria-hidden /></Link>
      </Button>}
    </div>
  );
}
