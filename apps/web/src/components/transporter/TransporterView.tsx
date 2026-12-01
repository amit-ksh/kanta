"use client";

import { Upload } from "lucide-react";
import { NextIntlClientProvider, useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { VerdictChip } from "@/components/audit";
import { Button } from "@/components/ui/button";
import { formatINR } from "@/lib/format";
import { billTotals, srrBill } from "@/lib/mock";
import { cn } from "@/lib/utils";

type Lang = "hi" | "en";
type Messages = Record<string, unknown>;

function Inner({ lang, setLang }: { lang: Lang; setLang: (l: Lang) => void }) {
  const t = useTranslations("t");
  const tc = useTranslations("common");
  const [picked, setPicked] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const tot = billTotals(srrBill);
  const toggle = (l: Lang, label: string) => (
    <button
      type="button"
      lang={l}
      aria-pressed={lang === l}
      onClick={() => setLang(l)}
      className={cn("px-2 py-1 text-xs font-semibold", lang === l ? "bg-white text-ink" : "text-[#BDBDBD]")}
    >
      {label}
    </button>
  );
  return (
    <div lang={lang} className={cn("mx-auto min-h-screen w-full max-w-[460px] bg-white", lang === "hi" && "deva")}>
      <header className="bg-ink px-4 py-5 text-white">
        <div className="mb-3 flex items-center justify-between">
          <span className="meta-label text-[#9A9A9A]">
            {t("bill")} · {srrBill.billNo}
          </span>
          <div className="inline-flex" role="group" aria-label="Language">
            {toggle("en", t("langEn"))}
            {toggle("hi", t("langHi"))}
          </div>
        </div>
        <div className="font-display text-[44px]">{formatINR(tot.payable)}</div>
        <p className="mt-1 text-[13px] text-[#bbb]">
          {t("sentForPayment")} · {t("outOf", { billed: formatINR(tot.billed).replace("₹", "") })}
        </p>
      </header>
      <main className="flex flex-col gap-2.5 p-4">
        <p className="meta-label">{t("lines")}</p>
        {srrBill.lines.map((l) => (
          <div key={l.id} className="border p-3">
            <VerdictChip verdict={l.verdict} />
            <div className="mt-1.5 flex items-baseline justify-between gap-3 text-[14px]">
              <span className="font-semibold">{l.charge}</span>
              <span className="font-mono text-[13px]">{l.payable === null ? "—" : formatINR(l.payable)}</span>
            </div>
            <p className="mt-0.5 text-[13px] text-muted-foreground">{lang === "hi" ? l.reasonHi : l.reason}</p>
          </div>
        ))}
        <input
          ref={fileRef}
          type="file"
          accept="image/*,application/pdf"
          capture="environment"
          className="sr-only"
          aria-label={t("uploadPod")}
          onChange={(e) => setPicked(e.target.files?.[0]?.name ?? null)}
        />
        <Button size="lg" className="mt-2 w-full" onClick={() => fileRef.current?.click()}>
          <Upload aria-hidden />
          {t("uploadPod")}
        </Button>
        {picked && <p className="text-center text-[13px]" role="status">{t("uploaded")} <span className="font-mono">{picked}</span></p>}
        <p className="meta-label mt-2 text-center normal-case tracking-normal">{t("helpline")}</p>
        <span className="sr-only">{tc("demoData")}</span>
      </main>
    </div>
  );
}

/** Lightweight, no login, Hindi first. Own locale state independent of the console cookie. */
export function TransporterView({ messages }: { messages: { en: Messages; hi: Messages } }) {
  const [lang, setLang] = useState<Lang>("hi");
  return (
    <NextIntlClientProvider locale={lang} messages={messages[lang]}>
      <Inner lang={lang} setLang={setLang} />
    </NextIntlClientProvider>
  );
}
