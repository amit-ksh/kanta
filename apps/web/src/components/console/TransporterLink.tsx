"use client";

import { ArrowUpRight, Check, Copy } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export function TransporterLink({ url }: { url: string }) {
  const t = useTranslations("audit");
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard can be blocked; the url stays selectable in the dialog.
    }
  }
  return (
    <>
      <Button variant="outline" size="sm" onClick={() => setOpen(true)}>{t("transporterLink")} <ArrowUpRight aria-hidden /></Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle className="font-display text-2xl">{t("transporterLink")}</DialogTitle>
            <DialogDescription>{t("transporterLinkBody")}</DialogDescription>
          </DialogHeader>
          <input readOnly value={url} aria-label={t("transporterLink")} onFocus={(event) => event.currentTarget.select()}
            className="h-10 w-full border border-input bg-background px-3 font-mono text-xs" />
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => void copy()}>
              {copied ? <Check aria-hidden /> : <Copy aria-hidden />}{t(copied ? "copied" : "copyLink")}
            </Button>
            <Button asChild variant="outline" size="sm">
              <a href={url} target="_blank" rel="noreferrer">{t("openLink")} <ArrowUpRight aria-hidden /></a>
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
