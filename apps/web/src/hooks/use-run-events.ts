"use client";

import { useEffect, useState } from "react";
import { eventsUrl, getRun, isOffline, type RunOut } from "@/lib/api";
import { traceSteps, type TraceStepData } from "@/lib/mock";

type StepKey = TraceStepData["key"];
type StepEvent = {
  type: "step";
  step: StepKey;
  status: "running" | "skipped" | "ok" | "failed";
  engine?: string | null;
  model?: string | null;
  latency_ms?: number;
  output?: unknown;
  error?: string;
};
type RunEvent = StepEvent | { type: "run"; status: "ok" | "failed" };

/** One model call inside a step (A4 adds `calls` to each step's output). */
export type StepCall = {
  capability?: string;
  engine?: string;
  model?: string | null;
  latency_ms?: number | null;
  ok?: boolean;
  error?: string | null;
  input_preview?: string | null;
  output_preview?: string | null;
};

export const callsOf = (output: unknown): StepCall[] => {
  const calls = (output as { calls?: unknown } | null | undefined)?.calls;
  return Array.isArray(calls) ? calls.filter((call): call is StepCall => typeof call === "object" && call !== null) : [];
};

export type RunStep = TraceStepData & {
  status?: StepEvent["status"];
  model?: string | null;
  output?: unknown;
  latencyMs?: number;
};

const initial = { steps: [] as RunStep[], source: "loading" as "loading" | "live" | "mock", done: false, error: false, failed: false };

function readEvent(data: string): RunEvent | undefined {
  const event = JSON.parse(data) as Partial<RunEvent> | null;
  if (event?.type === "run" && (event.status === "ok" || event.status === "failed")) return event as RunEvent;
  if (event?.type === "step" && traceSteps.some(({ key }) => key === event.step) &&
    (event.status === "running" || event.status === "skipped" || event.status === "ok" || event.status === "failed")) {
    return event as StepEvent;
  }
}

export function useRunEvents(runId: string | undefined, { allowSample = true } = {}) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{ id?: string; attempt: number; value: typeof initial }>();
  const value = state?.id === runId && state?.attempt === attempt ? state.value : initial;

  useEffect(() => {
    if (!runId) return;
    let snapshot = initial;
    let stream: EventSource | undefined;
    let replay: ReturnType<typeof setInterval> | undefined;
    let timeout: ReturnType<typeof setTimeout> | undefined;
    const update = (next: Partial<typeof initial>) => {
      snapshot = { ...snapshot, ...next };
      setState({ id: runId, attempt, value: snapshot });
    };
    const sample = () => {
      stream?.close();
      clearTimeout(timeout);
      if (!allowSample) {
        update({ error: true, done: true });
        return;
      }
      const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
      update({ source: "mock", error: runId !== "demo", steps: reduce ? traceSteps : [], done: reduce });
      if (reduce) return;
      let count = 0;
      replay = setInterval(() => {
        count += 1;
        const done = count === traceSteps.length;
        update({ steps: traceSteps.slice(0, count), done });
        if (done) clearInterval(replay);
      }, 250);
    };

    const toStep = (event: StepEvent): RunStep => {
      const step = traceSteps.find(({ key }) => key === event.step)!;
      const engineLabel = event.engine ?? "";
      const engine = engineLabel.startsWith("sie:") || engineLabel === "sie" ? "sie"
        : engineLabel.startsWith("llm:") || engineLabel === "llm" ? "llm" : "code";
      return {
        n: step.n, key: step.key, engine, engineLabel, detail: event.error ?? "", latency: "",
        latencyMs: event.latency_ms, model: event.model, output: event.output, status: event.status,
        pending: event.status === "running",
      };
    };
    const merge = (result: RunStep) => [...snapshot.steps.filter(({ key }) => key !== result.key), result].sort((a, b) => a.n.localeCompare(b.n));
    const follow = () => {
      stream = new EventSource(eventsUrl(runId));
      stream.onmessage = ({ data }) => {
        let event: RunEvent | undefined;
        try {
          event = readEvent(data);
        } catch {
          return;
        }
        if (!event) return;
        if (event.type === "run") {
          update({ source: "live", done: true, failed: event.status === "failed" });
          stream?.close();
          return;
        }
        update({ source: "live", steps: merge(toStep(event)) });
      };
      stream.onerror = () => {
        stream?.close();
        update({ error: true, done: true });
      };
    };
    const abort = new AbortController();
    const load = (run: RunOut) => {
      const steps = run.steps
        .filter((s) => traceSteps.some(({ key }) => key === s.step))
        .map((s) => toStep({ type: "step", step: s.step as StepKey, status: s.status as StepEvent["status"], engine: s.engine, model: s.model, latency_ms: s.latency_ms ?? undefined, output: s.output ?? undefined, error: s.error ?? undefined }))
        .sort((a, b) => a.n.localeCompare(b.n));
      update({ source: "live", steps, done: run.status !== "running", failed: run.status === "failed" });
      if (run.status === "running") follow();
    };

    if (runId === "demo" && allowSample) {
      sample();
    } else {
      getRun(runId, abort.signal).then(load, (e: unknown) => {
        if (abort.signal.aborted) return;
        if (isOffline(e)) sample(); // API truly unreachable
        else update({ error: true, done: true, failed: false });
      });
    }
    return () => {
      abort.abort();
      stream?.close();
      clearTimeout(timeout);
      clearInterval(replay);
    };
  }, [runId, attempt, allowSample]);

  return { ...value, retry: () => setAttempt((n) => n + 1) };
}
