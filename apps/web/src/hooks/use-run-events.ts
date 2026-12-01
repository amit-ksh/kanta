"use client";

import { useEffect, useState } from "react";
import { eventsUrl } from "@/lib/api";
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

    if (runId === "demo" && allowSample) {
      sample();
    } else {
      stream = new EventSource(eventsUrl(runId));
      timeout = setTimeout(sample, 5000);
      stream.onmessage = ({ data }) => {
        let event: RunEvent | undefined;
        try {
          event = readEvent(data);
        } catch {
          return;
        }
        if (!event) return;
        clearTimeout(timeout);
        if (event.type === "run") {
          update({ source: "live", done: true, failed: event.status === "failed" });
          stream?.close();
          return;
        }
        const step = traceSteps.find(({ key }) => key === event.step)!;
        const engineLabel = event.engine ?? "";
        const engine = engineLabel.startsWith("sie:") || engineLabel === "sie" ? "sie"
          : engineLabel.startsWith("llm:") || engineLabel === "llm" ? "llm" : "code";
        const result: RunStep = {
          n: step.n, key: step.key, engine, engineLabel, detail: event.error ?? "", latency: "",
          latencyMs: event.latency_ms, model: event.model, output: event.output, status: event.status,
          pending: event.status === "running",
        };
        update({
          source: "live",
          steps: [...snapshot.steps.filter(({ key }) => key !== result.key), result].sort((a, b) => a.n.localeCompare(b.n)),
        });
      };
      stream.onerror = () => {
        if (snapshot.source === "loading") sample();
        else {
          stream?.close();
          update({ error: true, done: true });
        }
      };
    }
    return () => {
      stream?.close();
      clearTimeout(timeout);
      clearInterval(replay);
    };
  }, [runId, attempt, allowSample]);

  return { ...value, retry: () => setAttempt((n) => n + 1) };
}
