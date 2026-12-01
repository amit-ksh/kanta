"use client";

import { ArrowUpRight, Paperclip, SendHorizontal, X } from "lucide-react";
import Link from "next/link";
import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { useConversation } from "@/hooks/use-conversation";
import { isOffline, postMessage } from "@/lib/api";
import { simulatorSeed } from "@/lib/mock";
import { cn } from "@/lib/utils";
import { DataProblem, DataSkeleton } from "./QueryState";

// The seed catalog has no API endpoint. These are the current demo senders.
const senders = [
  { name: "Shree Ram Roadlines", phone: "+919800001204" },
  { name: "Western Axis Carriers", phone: "+919800001205" },
  { name: "Deccan Goods Express", phone: "+919800001206" },
];

export function WhatsAppSimulator() {
  const t = useTranslations("simulator");
  const [phone, setPhone] = useState(senders[0].phone);

  return (
    <div className="flex w-full max-w-sm flex-col gap-3">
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
  const messages = query.data?.map((message) => ({
    id: message.id,
    dir: message.direction === "in" ? "out" : "in",
    text: message.body ?? "",
    lang: message.lang,
    time: format.dateTime(new Date(message.created_at), { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" }),
    attachment: message.media_mime || message.media_uri
      ? t(message.media_mime === "application/pdf" ? "pdfAttachment"
        : message.media_mime?.startsWith("image/") ? "imageAttachment"
          : message.media_mime?.startsWith("audio/") ? "voiceAttachment" : "attachment")
      : undefined,
  })) ?? (sample && phone === senders[0].phone ? simulatorSeed.map((message) => ({ ...message, lang: undefined })) : []);
  const billId = query.data?.findLast((message) => !!message.bill_id)?.bill_id;
  const last = messages.at(-1)?.id;

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [last]);

  const clearFile = () => {
    setFile(null);
    if (fileRef.current) fileRef.current.value = "";
  };

  async function send() {
    if ((!text.trim() && !file) || post.isPending) return;
    try {
      await post.mutateAsync({ phone, text: text.trim(), file: file ?? undefined });
      setText("");
      clearFile();
      void client.invalidateQueries({ queryKey: ["conversation", phone] });
      void client.invalidateQueries({ queryKey: ["bills"] });
    } catch {
      // Keep the message and attachment in the composer for retry.
    }
  }

  return (
    <>
      {query.isError && <DataProblem sample={sample} retry={() => void query.refetch()} />}
      <div className="overflow-hidden rounded-[28px] border-[10px] border-ink bg-wa-canvas">
        <div className="bg-secondary px-3.5 py-2.5 text-[13px] font-semibold text-secondary-foreground">{t("contact")}</div>
        <div ref={logRef} className="flex h-[420px] flex-col gap-2 overflow-y-auto p-3 text-ink" role="log" aria-live="polite">
          {query.isPending && <DataSkeleton rows={3} />}
          {!query.isPending && !query.isError && messages.length === 0 && <p className="p-2 text-sm">{t("empty")}</p>}
          {messages.map((message) => {
            const hindi = message.lang === "hi" || /[\u0900-\u097F]/u.test(message.text);
            return (
              <div key={message.id} className={cn(
                "max-w-[82%] rounded-lg px-2.5 py-[7px] text-[13px] wrap-break-word whitespace-pre-wrap text-ink",
                message.dir === "in" ? "self-start bg-wa-in" : "self-end bg-wa-out",
              )}>
                {message.attachment && <div className="mb-1 flex items-center gap-1 rounded bg-muted px-2 py-1 font-mono text-xs">
                  <Paperclip className="size-3 shrink-0" aria-hidden />{message.attachment}
                </div>}
                <span lang={hindi ? "hi" : undefined} className={hindi ? "deva" : undefined}>{message.text}</span>
                <small className="block text-right text-[11px] text-steel-600">{message.time}</small>
              </div>
            );
          })}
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
    </>
  );
}
