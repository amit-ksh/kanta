"use client";

import { Pause, Play } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import WaveSurfer from "wavesurfer.js";
import { Button } from "@/components/ui/button";
import { useRunEvents, type RunStep } from "@/hooks/use-run-events";
import type { TranscriptOut, TranscriptSpan } from "@/lib/api";
import { cn } from "@/lib/utils";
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

type Span = { text: string; start: number | null; end: number | null };
const spans = (items?: TranscriptSpan[]): Span[] =>
  (items ?? []).filter((item) => item.text).map((item) => ({ text: item.text, start: item.t_start, end: item.t_end }));

const DEVANAGARI_ZERO = 0x966;
const normalize = (text: string) => text
  .replace(/\.0+(?!\d)/g, "")
  .replace(/[०-९]/g, (digit) => String(digit.charCodeAt(0) - DEVANAGARI_ZERO))
  .replace(/(?<=\d)[,.](?=\d{3})/g, "")
  .replace(/[^\p{L}\p{N}]/gu, "")
  .toLowerCase();

/** Indexes of words that spell out one of the line's tokens (amount, LR number, ...), also across split words ("4 5 2 1"). */
export function supportingWords(words: Span[], tokens: string[]): Set<number> {
  const wanted = new Set(tokens.map(normalize).filter((token) => token.length >= 2));
  const hits = new Set<number>();
  const norm = words.map((word) => normalize(word.text));
  for (let i = 0; i < norm.length; i++) {
    let joined = "";
    for (let j = i; j < Math.min(norm.length, i + 6); j++) {
      joined += norm[j];
      if (joined.length > 24) break;
      if (wanted.has(joined)) {
        for (let k = i; k <= j; k++) hits.add(k);
        break;
      }
    }
  }
  return hits;
}

export default function AudioEvidence({ url, transcript: stored, runId, docId, lang, start, end, seekKey, tokens }: {
  url: string;
  transcript?: TranscriptOut;
  runId?: string | null;
  docId: string;
  lang?: string | null;
  start?: number | null;
  end?: number | null;
  seekKey: string;
  /** Amount / LR / time tokens of the selected line, used to highlight only the words that support it. */
  tokens?: string[];
}) {
  const t = useTranslations("audit");
  const host = useRef<HTMLDivElement>(null);
  const wave = useRef<WaveSurfer | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [ready, setReady] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  const [time, setTime] = useState(0);
  const words = spans(stored?.words);
  const lines = spans(stored?.segments);
  const timed = words.length ? words : lines;
  // The run-event fallback only matters for an older API that sends no transcripts.
  const { steps, done, error, retry } = useRunEvents(timed.length || stored?.text ? undefined : runId ?? undefined, { allowSample: false });
  const transcript = timed.length || stored?.text ? undefined : transcriptOf(steps, docId);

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
    instance.on("timeupdate", (seconds) => setTime(seconds));
    instance.on("interaction", (seconds) => setTime(seconds));
    instance.on("error", () => setFailed(true));
    void instance.load(url).catch((cause: Error) => {
      if (cause.name !== "AbortError") setFailed(true);
    });
    return () => {
      instance.destroy();
      wave.current = null;
    };
  }, [url, attempt]);

  const tokenKey = (tokens ?? []).join("|");
  const matched = words.length && tokenKey ? supportingWords(words, tokenKey.split("|")) : new Set<number>();
  const firstMatch = matched.size ? words[Math.min(...matched)].start : null;
  const seekStart = firstMatch ?? start;

  useEffect(() => {
    if (ready && seekStart != null && Number.isFinite(seekStart) && wave.current) {
      wave.current.setTime(Math.max(0, Math.min(seekStart, wave.current.getDuration())));
    }
  }, [ready, seekStart, seekKey]);

  // One segment for the whole note makes the time range useless, so word matches win when there are any.
  const inEvidence = (span: Span, index: number) => matched.size ? matched.has(index) : start != null && span.start != null && span.end != null &&
    (end == null ? span.start <= start && start < span.end : span.start < end && span.end > start);
  const active = (span: Span) => span.start != null && span.end != null && playing && span.start <= time && time < span.end;
  const seekTo = (span: Span) => {
    if (span.start != null && wave.current) {
      wave.current.setTime(Math.max(0, Math.min(span.start, wave.current.getDuration())));
      setTime(span.start);
    }
  };
  const langAttr = lang === "mixed" ? undefined : lang ?? stored?.lang ?? undefined;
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
        {timed.length ? (
          <p lang={langAttr} className={cn("text-sm leading-7", langAttr === "hi" && "deva")}>
            {timed.map((span, i) => {
              const seekable = span.start != null;
              const cls = cn(
                "inline px-0.5 text-left",
                seekable && "cursor-pointer hover:underline",
                inEvidence(span, i) && "bg-[var(--evidence-fill)] shadow-[inset_0_-2px_0_var(--evidence-stroke)]",
                active(span) && "bg-signal text-white",
              );
              return seekable
                ? <button key={i} type="button" className={cls} aria-label={t("seekWord", { word: span.text })} onClick={() => seekTo(span)}>{span.text}{" "}</button>
                : <span key={i} className={cls}>{span.text}{" "}</span>;
            })}
          </p>
        ) : stored?.text ? (
          <p lang={langAttr} className="whitespace-pre-wrap text-sm">{stored.text}</p>
        ) : transcript?.segments?.length ? (
          <p lang={langAttr} className="whitespace-pre-wrap text-sm">
            {transcript.segments.map((segment, i) => <span key={i}>{segment.text} </span>)}
          </p>
        ) : transcript?.text ? (
          <p lang={langAttr} className="whitespace-pre-wrap text-sm">{transcript.text}</p>
        ) : error ? <DataProblem message={t("noTranscript")} retry={retry} />
          : done || !runId ? <p className="text-sm text-muted-foreground">{t("noTranscript")}</p> : <DataSkeleton rows={1} />}
      </div>
    </div>
  );
}
