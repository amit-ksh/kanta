"use client";

import { Upload } from "lucide-react";
import { NextIntlClientProvider, useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { KantaLogo } from "@/components/brand/KantaMark";
import { VerdictChip } from "@/components/audit/VerdictChip";
import { Button } from "@/components/ui/button";
import { ApiError, getPublicBill, uploadPublicFile } from "@/lib/api";
import { formatINR } from "@/lib/format";
import { lineTitle } from "@/lib/line-title";
import type { Verdict } from "@/lib/mock";
import { cn } from "@/lib/utils";

type Lang = "hi" | "en";
type Messages = Record<string, unknown>;
type Upload = { kind: "idle" } | { kind: "sending"; name: string } | { kind: "done"; name: string } | { kind: "error"; status?: number };

function Toggle({ lang, setLang }: { lang: Lang; setLang: (lang: Lang) => void }) {
  const t = useTranslations("t");
  const button = (value: Lang, label: string) => (
    <button type="button" lang={value} aria-pressed={lang === value} onClick={() => setLang(value)}
      className={cn("px-2.5 py-1.5 text-xs font-semibold", lang === value ? "bg-white text-ink" : "text-[#BDBDBD]")}>
      {label}
    </button>
  );
  return <div className="inline-flex" role="group" aria-label={t("language")}>{button("en", t("langEn"))}{button("hi", t("langHi"))}</div>;
}

function NotFound({ lang, setLang }: { lang: Lang; setLang: (lang: Lang) => void }) {
  const t = useTranslations("t");
  return (
    <div lang={lang} className={cn("mx-auto min-h-screen w-full max-w-[460px] bg-white", lang === "hi" && "deva")}>
      <header className="flex items-center justify-between bg-ink px-4 py-3"><KantaLogo tone="dark" markClassName="size-7" className="[&>span:last-child]:text-[22px]" /><Toggle lang={lang} setLang={setLang} /></header>
      <main className="space-y-3 p-6">
        <h1 className="text-2xl font-bold">{t("notFoundTitle")}</h1>
        <p className="text-[15px]">{t("notFoundBody")}</p>
        {/* Both languages are always shown here: the person may not have chosen one yet. */}
        <p lang={lang === "hi" ? "en" : "hi"} className={cn("border-t pt-3 text-[13px] text-muted-foreground", lang === "en" && "deva")}>
          {lang === "hi" ? t("notFoundOther") : t("notFoundOtherHi")}
        </p>
      </main>
    </div>
  );
}

function Inner({ token, lang, query, choose }: {
  token: string; lang: Lang; query: ReturnType<typeof usePublicBill>; choose: (lang: Lang) => void;
}) {
  const t = useTranslations("t");
  const [upload, setUpload] = useState<Upload>({ kind: "idle" });
  const fileRef = useRef<HTMLInputElement>(null);

  async function send(file: File) {
    setUpload({ kind: "sending", name: file.name });
    try {
      await uploadPublicFile(token, file);
      setUpload({ kind: "done", name: file.name });
      // The audit re-runs after a short quiet window; refresh the lines a few times.
      for (const delay of [8000, 20000, 40000]) setTimeout(() => void query.refetch(), delay);
    } catch (error) {
      setUpload({ kind: "error", status: error instanceof ApiError ? error.status : undefined });
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  const missing = query.error instanceof ApiError && query.error.status === 404;
  if (missing) return <NotFound lang={lang} setLang={choose} />;

  const bill = query.data;
  const open = bill?.lines.filter((line) => line.verdict === "ASK").length ?? 0;
  const sending = upload.kind === "sending";
  return (
    <div lang={lang} className={cn("mx-auto min-h-screen w-full max-w-[460px] bg-white", lang === "hi" && "deva")}>
      <header className="bg-ink px-4 py-5 text-white">
        <div className="mb-4 flex items-center justify-between gap-2">
          <KantaLogo tone="dark" markClassName="size-7" className="[&>span:last-child]:text-[22px]" />
          <Toggle lang={lang} setLang={choose} />
        </div>
        <p className="meta-label mb-2 truncate text-[#9A9A9A]">
          {bill ? `${t("bill")} · ${bill.bill_no ?? ""}` : t("bill")}
        </p>
        {bill ? (
          <>
            {bill.transporter_name && <p className="mb-1 text-[13px] text-[#bbb]">{bill.transporter_name}</p>}
            <p className="meta-label text-[#9A9A9A]">{t("payable")}</p>
            <div className="font-mono text-[40px] leading-tight font-semibold">{formatINR(Number(bill.total_payable), true)}</div>
            <p className="mt-1 text-[13px] text-[#bbb]">{t("outOf", { billed: formatINR(Number(bill.total_billed), true).replace("₹", "") })}</p>
          </>
        ) : query.isError ? <p className="py-4 text-sm">{t("loadError")}</p> : <div className="h-20 animate-pulse bg-ink-700" role="status" aria-label={t("loading")} />}
      </header>
      <main className="flex flex-col gap-2.5 p-4">
        {query.isError && <Button variant="outline" onClick={() => void query.refetch()}>{t("retry")}</Button>}
        {bill && open > 0 && (
          <p role="status" className="border-l-[3px] border-ask bg-ask-bg p-3 text-[14px] font-semibold text-ink">{t("openQuestions", { count: open })}</p>
        )}
        {bill && <p className="meta-label">{t("lines")}</p>}
        {bill?.lines.map((line) => (
          <div key={line.line_no} className={cn("border p-3", line.verdict === "ASK" && "border-ask border-l-[3px] bg-ask-bg")}>
            <VerdictChip verdict={line.verdict.toLowerCase() as Verdict} />
            <div className="mt-1.5 flex items-baseline justify-between gap-3 text-[14px]">
              <span className="font-semibold">{lineTitle(line as Parameters<typeof lineTitle>[0], lang, (type) => t(`chargeType.${type}`))}</span>
              <span className="shrink-0 font-mono text-[13px]">{line.payable_amount == null ? "—" : formatINR(Number(line.payable_amount), true)}</span>
            </div>
            {line.payable_amount != null && Number(line.payable_amount) !== Number(line.billed_amount) && (
              <p className="font-mono text-[12px] text-muted-foreground">{t("billedAmount", { amount: formatINR(Number(line.billed_amount), true) })}</p>
            )}
            {/* Reasons come in both languages (template-built); an older API sends only `reason` in the reply language. */}
            {(() => {
              const both = line as typeof line & { reason_en?: string | null; reason_hi?: string | null };
              const localized = lang === "en" ? both.reason_en : both.reason_hi;
              const text = localized || both.reason;
              const shown = localized ? lang : bill.reply_lang;
              return text ? <p lang={shown} className={cn("mt-0.5 text-[13px] text-muted-foreground", shown === "hi" && "deva")}>{text}</p> : null;
            })()}
          </div>
        ))}
        {bill && (
          <>
            <input ref={fileRef} type="file" accept="image/*,application/pdf" capture="environment" className="sr-only" tabIndex={-1}
              aria-label={t("uploadPod")} onChange={(event) => { const file = event.target.files?.[0]; if (file) void send(file); }} />
            <Button size="lg" className="mt-2 w-full" arrow disabled={sending} onClick={() => fileRef.current?.click()}>
              <Upload aria-hidden />
              {t(sending ? "uploading" : "uploadPod")}
            </Button>
            <div role="status" aria-live="polite">
              {upload.kind === "done" && <p className="bg-approve-bg p-3 text-center text-[14px] font-semibold text-approve">{t("received")}</p>}
              {upload.kind === "error" && <p role="alert" className="bg-dispute-bg p-3 text-center text-[14px] text-dispute">
                {t(upload.status === 409 ? "uploadClosed" : upload.status === 413 ? "uploadTooLarge" : upload.status === 415 ? "uploadType" : "uploadError")}
              </p>}
            </div>
          </>
        )}
        <p className="meta-label mt-2 text-center normal-case tracking-normal">{t("helpline")}</p>
      </main>
    </div>
  );
}

const usePublicBill = (token: string) => useQuery({
  queryKey: ["public-bill", token],
  queryFn: ({ signal }) => getPublicBill(token, signal),
  retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  staleTime: 0,
});

/** Lightweight, no login, Hindi first. Own locale state independent of the console cookie. */
export function TransporterView({ token, messages }: { token: string; messages: { en: Messages; hi: Messages } }) {
  const query = usePublicBill(token);
  const [chosen, setChosen] = useState<Lang>();
  // Hindi until the bill is known; then its reply language, unless the person picked one.
  const lang = chosen ?? query.data?.reply_lang ?? "hi";
  return (
    <NextIntlClientProvider locale={lang} messages={messages[lang]} timeZone="Asia/Kolkata">
      <Inner token={token} lang={lang} query={query} choose={setChosen} />
    </NextIntlClientProvider>
  );
}
