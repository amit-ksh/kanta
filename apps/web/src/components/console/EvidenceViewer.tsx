"use client";

import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { EvidenceHighlight } from "@/components/audit";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { evidenceUrl, type DocumentLink, type EvidenceRef, type TranscriptOut } from "@/lib/api";
import { evidenceDoc, voiceTranscript, type EvidenceTab } from "@/lib/mock";
import { DataProblem, DataSkeleton } from "./QueryState";

const PdfEvidence = dynamic(() => import("./PdfEvidence"), { ssr: false, loading: () => <DataSkeleton rows={3} /> });
const AudioEvidence = dynamic(() => import("./AudioEvidence"), { ssr: false, loading: () => <DataSkeleton rows={2} /> });

const sampleDocs: Record<Exclude<EvidenceTab, "voice">, string[]> = {
  lr: evidenceDoc,
  pod: ["PROOF OF DELIVERY    LR 458821", "Gate-in: 26/11/2026 08:10", "Unloaded: 27/11/2026 02:10 (18h)", "Receiver: Nashik DC"],
  bill: ["BILL SRR/2611/0457", "Base freight     18,400.00", "Detention 2 days   6,000.00",
    "Extra drop Sinnar  2,500.00", "Loading charges    1,200.00", "Toll (return)    as actual"],
};

type Size = { width: number; height: number };
export function evidenceBox(bbox?: number[] | null, size?: Size) {
  if (bbox?.length !== 4 || !bbox.every(Number.isFinite)) return;
  const [left, top, right, bottom] = bbox;
  if (left < 0 || top < 0 || right <= left || bottom <= top) return;
  const normalized = right <= 1 && bottom <= 1;
  const width = normalized ? 1 : size?.width;
  const height = normalized ? 1 : size?.height;
  if (!width || !height || right > width || bottom > height) return;
  return {
    left: `${100 * left / width}%`, top: `${100 * top / height}%`,
    width: `${100 * (right - left) / width}%`, height: `${100 * (bottom - top) / height}%`,
  };
}

function revealBox(box: HTMLDivElement | null) {
  if (!box) return;
  const viewer = box.closest("[data-evidence-scroll]");
  if (!viewer) return;
  const visible = viewer.getBoundingClientRect();
  const target = box.getBoundingClientRect();
  if (target.top < visible.top + 20 || target.bottom > visible.bottom) {
    viewer.scrollTop += target.top - visible.top - 20;
  }
}

function ImageEvidence({ url, label, overlay }: { url: string; label: string; overlay: (size?: Size) => React.ReactNode }) {
  const t = useTranslations("audit");
  const [size, setSize] = useState<Size>();
  const [attempt, setAttempt] = useState(0);
  const [failed, setFailed] = useState(false);
  return failed ? <DataProblem message={t("fileError")} retry={() => { setFailed(false); setAttempt((n) => n + 1); }} /> : (
    <div className="relative mx-auto w-fit max-w-full">
      {!size && <DataSkeleton rows={3} />}
      {/* Keep the original aspect ratio so evidence boxes align with the source. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img key={attempt} src={url} alt={label} className="block h-auto max-w-full"
        onLoad={({ currentTarget: image }) => setSize({ width: image.naturalWidth, height: image.naturalHeight })}
        onError={() => setFailed(true)} />
      {size && overlay(size)}
    </div>
  );
}

export function EvidenceViewer({ documents, transcripts, docId, onSelect, refs, selectedRef, runId, sample, seekKey, tokens }: {
  documents: DocumentLink[];
  transcripts?: TranscriptOut[];
  docId: string | undefined;
  onSelect: (id: string) => void;
  refs: EvidenceRef[];
  selectedRef?: EvidenceRef;
  runId?: string | null;
  sample: boolean;
  seekKey: string;
  tokens?: string[];
}) {
  const t = useTranslations("audit");
  const document = documents.find((doc) => doc.evidence_id === docId);
  const page = Math.max(1, Math.trunc(selectedRef?.page ?? 1));
  const overlay = (size?: Size, renderedPage?: number) => refs
    .filter((ref) => ref.evidence_id === docId && (renderedPage == null || (ref.page ?? 1) === renderedPage))
    .flatMap((ref) => evidenceBox(ref.bbox, size) ?? [])
    .map((box, i) => <EvidenceHighlight key={seekKey + ":" + i} box={{ ...box, label: t("source") }} ref={i === 0 ? revealBox : undefined} />);

  if (!document) return <p className="text-sm text-muted-foreground">{t("noEvidence")}</p>;

  const kind = document.kind;
  const url = evidenceUrl(document.evidence_id);
  const label = t(`documentKind.${kind}`);
  return (
    <Tabs value={document.evidence_id} onValueChange={onSelect} className="gap-4">
      <TabsList variant="line" className="h-auto flex-wrap justify-start">
        {documents.map((doc) => {
          const siblings = documents.filter((other) => other.kind === doc.kind);
          return <TabsTrigger key={doc.evidence_id} value={doc.evidence_id}>
            {t(`documentKind.${doc.kind}`)}{siblings.length > 1 ? ` ${siblings.indexOf(doc) + 1}` : ""}
          </TabsTrigger>;
        })}
      </TabsList>
      <TabsContent value={document.evidence_id} key={document.evidence_id} className="min-w-0">
        <div data-evidence-scroll tabIndex={0} role="region" aria-label={t("evidence")} className="max-h-[67vh] overflow-auto">
          {sample ? document.evidence_id === "voice" ? (
            <p lang="hi" className="deva border bg-background p-4">
              {voiceTranscript.before}{voiceTranscript.highlight}{voiceTranscript.after}
            </p>
          ) : (
            <div className="space-y-2 border bg-background p-4 font-mono text-sm">
              {sampleDocs[document.evidence_id as Exclude<EvidenceTab, "voice">]?.map((row) => <div key={row}>{row}</div>)}
            </div>
          ) : document.mime?.startsWith("audio/") || kind === "voice_note" ? (
            <AudioEvidence url={url} transcript={transcripts?.find((item) => item.evidence_id === document.evidence_id)} runId={runId} docId={document.evidence_id} lang={document.lang}
              start={selectedRef?.t_start} end={selectedRef?.t_end} seekKey={seekKey} tokens={tokens} />
          ) : document.mime === "application/pdf" || kind === "bill_pdf" ? (
            <PdfEvidence key={page} url={url} initialPage={page} overlay={(p, size) => overlay(size, p)} />
          ) : document.mime?.startsWith("image/") || kind === "lr_photo" || kind === "pod_photo" ? (
            <ImageEvidence url={url} label={label} overlay={(size) => overlay(size)} />
          ) : <p className="text-sm text-muted-foreground">{t("unsupportedEvidence")}</p>}
        </div>
        {!sample && <Button asChild variant="link" size="sm" className="mt-2 px-0">
          <a href={url} target="_blank" rel="noreferrer">{t("openFile")} ↗</a>
        </Button>}
      </TabsContent>
    </Tabs>
  );
}
