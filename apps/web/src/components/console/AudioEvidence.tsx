"use client";

import { Pause, Play } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import WaveSurfer from "wavesurfer.js";
import { Button } from "@/components/ui/button";
import { useRunEvents, type RunStep } from "@/hooks/use-run-events";
import { DataProblem, DataSkeleton } from "./QueryState";

type Segment = { text: string; start: number; end: number };
type Transcript = { text?: string; segments?: Segment[] | null };

function transcriptOf(steps: RunStep[], id: string): Transcript | undefined {
  const classified = steps.find(({ key }) => key === "classify")?.output as { reads?: Record<string, Transcript> } | undefined;
  const read = classified?.reads?.[id];
  if (read?.text || read?.segments?.length) return read;
  const extracted = steps.find(({ key }) => key === "extract")?.output as {
    refs?: { text?: string; evidence?: { evidence_id?: string } }[];
  } | undefined;
  return extracted?.refs?.find((ref) => ref.evidence?.evidence_id === id);
}

export default function AudioEvidence({ url, runId, docId, lang, start, end, seekKey }: {
  url: string;
  runId?: string | null;
  docId: string;
  lang?: string | null;
  start?: number | null;
  end?: number | null;
  seekKey: string;
}) {
  const t = useTranslations("audit");
  const host = useRef<HTMLDivElement>(null);
  const wave = useRef<WaveSurfer | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [ready, setReady] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  const { steps, done, error, retry } = useRunEvents(runId ?? undefined, { allowSample: false });
  const transcript = transcriptOf(steps, docId);

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const styles = getComputedStyle(element);
    const instance = WaveSurfer.create({
      container: element, height: 48, barWidth: 2, barGap: 2,
      waveColor: styles.getPropertyValue("--steel-500").trim(),
      progressColor: styles.getPropertyValue("--signal-500").trim(),
      cursorColor: styles.getPropertyValue("--signal-700").trim(),
    });
    wave.current = instance;
    instance.on("ready", () => setReady(true));
    instance.on("play", () => setPlaying(true));
    instance.on("pause", () => setPlaying(false));
    instance.on("finish", () => setPlaying(false));
    instance.on("error", () => setFailed(true));
    void instance.load(url).catch((cause: Error) => {
      if (cause.name !== "AbortError") setFailed(true);
    });
    return () => {
      instance.destroy();
      wave.current = null;
    };
  }, [url, attempt]);

  useEffect(() => {
    if (ready && start != null && Number.isFinite(start) && wave.current) {
      wave.current.setTime(Math.max(0, Math.min(start, wave.current.getDuration())));
    }
  }, [ready, start, seekKey]);

  const inRange = (segment: Segment) =>
    start != null && (end == null
      ? segment.start <= start && start < segment.end
      : segment.start < end && segment.end > start);
  return (
    <div className="space-y-3">
      {failed && <DataProblem message={t("fileError")} retry={() => {
        setReady(false);
        setPlaying(false);
        setFailed(false);
        setAttempt((n) => n + 1);
      }} />}
      {!ready && !failed && <DataSkeleton rows={1} />}
      <div className="flex items-center gap-3 border bg-background p-2">
        <Button size="icon-sm" variant="secondary" aria-label={t(playing ? "pauseVoice" : "playVoice")} disabled={!ready || failed}
          onClick={() => void wave.current?.playPause().catch(() => setFailed(true))}>
          {playing ? <Pause aria-hidden /> : <Play aria-hidden />}
        </Button>
        <div ref={host} className="min-w-0 flex-1" aria-hidden />
      </div>
      <div className="space-y-1">
        <p className="meta-label">{t("transcript")}</p>
        {transcript?.segments?.length ? (
          <p lang={lang === "mixed" ? undefined : lang ?? undefined} className="whitespace-pre-wrap text-sm">
            {transcript.segments.map((segment, i) => inRange(segment)
              ? <mark key={i} className="bg-[var(--evidence-fill)] text-foreground">{segment.text} </mark>
              : <span key={i}>{segment.text} </span>)}
          </p>
        ) : transcript?.text ? (
          <p lang={lang === "mixed" ? undefined : lang ?? undefined} className="whitespace-pre-wrap text-sm">{transcript.text}</p>
        ) : error ? <DataProblem message={t("noTranscript")} retry={retry} />
          : done || !runId ? <p className="text-sm text-muted-foreground">{t("noTranscript")}</p> : <DataSkeleton rows={1} />}
      </div>
    </div>
  );
}
