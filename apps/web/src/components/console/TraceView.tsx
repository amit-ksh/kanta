"use client";

import { useTranslations } from "next-intl";
import { MetaLabel, SectionNumber, TraceStep } from "@/components/audit";
import { DataProblem, DataSkeleton } from "@/components/console/QueryState";
import { callsOf, useRunEvents } from "@/hooks/use-run-events";
import { EngineTag } from "@/components/audit/TraceStep";
import { cn } from "@/lib/utils";

export function TraceView({ runId }: { runId: string }) {
  const t = useTranslations();
  const { steps, source, done, failed, error, retry } = useRunEvents(runId);
  const all = steps.flatMap((step) => callsOf(step.output));
  const isSie = (engine?: string) => !!engine && (engine === "sie" || engine.startsWith("sie:"));
  const summary = {
    sie: all.filter((call) => isSie(call.engine)).length,
    llm: all.filter((call) => !isSie(call.engine)).length,
    latency: all.reduce((sum, call) => sum + (call.latency_ms ?? 0), 0),
  };
  return (
    <div className="dark flex-1 bg-background px-5 py-8 text-foreground md:px-10">
      <div className="mb-8 flex flex-wrap items-end justify-between gap-6">
        <div>
          <MetaLabel as="p">{t("trace.eyebrow")}</MetaLabel>
          <h1 className="font-display text-[length:var(--text-d2)]">
            <SectionNumber n={6} />
            {t("trace.title")}
          </h1>
        </div>
        <div className="min-w-0 text-right">
          <MetaLabel as="p">{t("trace.subtitle")}</MetaLabel>
          <p className="break-all font-mono text-xs text-muted-foreground">
            {t("trace.run")} {runId} · {t(`trace.${source === "mock" ? "replay" : source === "live" ? "live" : "pending"}`)}
          </p>
        </div>
      </div>
      {error && <DataProblem sample={source === "mock"} message={t("trace.interrupted")} retry={retry} />}
      {failed && <p className="py-2 text-sm text-destructive" role="status">{t("trace.failed")}</p>}
      {!done && steps.length === 0 && <DataSkeleton />}
      {all.length > 0 && (
        <dl className="mb-6 grid max-w-4xl grid-cols-3 gap-px bg-ink-700" aria-label={t("trace.summary")}>
          {([["sie", summary.sie], ["llm", summary.llm], ["latency", t("trace.latency", { ms: Math.round(summary.latency) })]] as const).map(([key, value]) => (
            <div key={key} className="bg-background p-3">
              <dt className="meta-label">{t(`trace.summaryLabel.${key}`)}</dt>
              <dd className="font-display text-[length:var(--text-d3)]">{value}</dd>
            </div>
          ))}
        </dl>
      )}
      <ol aria-live="polite" className="max-w-4xl">
        {steps.map((step) => {
          const calls = callsOf(step.output);
          const shown = step.output && typeof step.output === "object" && !Array.isArray(step.output)
            ? Object.fromEntries(Object.entries(step.output).filter(([key]) => key !== "calls" && key !== "model_calls"))
            : step.output;
          const json = shown === undefined ? undefined : JSON.stringify(shown, null, 2);
          const preview = json?.replace(/\s+/g, " ");
          return (
            <TraceStep
              key={step.n}
              n={step.n}
              title={t(`trace.steps.${step.key}`)}
              detail={step.detail || (preview && (preview.length > 180 ? `${preview.slice(0, 180)}…` : preview))}
              engine={step.engine}
              engineLabel={step.engineLabel || t(`trace.${step.engine}`)}
              model={step.model}
              latency={step.latencyMs != null ? t("trace.latency", { ms: step.latencyMs })
                : step.status ? t(`trace.stepStatus.${step.status}`) : step.pending ? t("trace.pending") : step.latency}
              done={!step.pending}
            >
              {calls.length > 0 && (
                <ul className="mt-2 divide-y divide-ink-700 border-l-2 border-ink-700" aria-label={t("trace.calls")}>
                  {calls.map((call, i) => (
                    <li key={i} className="py-2 pl-3 text-xs">
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <EngineTag engine={isSie(call.engine) ? "sie" : "llm"}>{isSie(call.engine) ? "SIE" : "LLM"}</EngineTag>
                        <span className="font-mono">{call.capability ?? call.engine}</span>
                        {call.model && <span className="font-mono text-muted-foreground">{call.model}</span>}
                        {call.latency_ms != null && <span className="font-mono text-muted-foreground">{t("trace.latency", { ms: Math.round(call.latency_ms) })}</span>}
                        <span className={cn("font-bold uppercase tracking-[0.06em]", call.ok === false ? "text-dispute" : "text-approve")}>
                          {t(call.ok === false ? "trace.callError" : "trace.callOk")}
                        </span>
                      </div>
                      {call.error && <p className="mt-1 break-all text-dispute">{call.error}</p>}
                      {call.input_preview && <p className="mt-1 break-all text-muted-foreground"><span className="meta-label mr-1">{t("trace.in")}</span>{call.input_preview}</p>}
                      {call.output_preview && <p className="mt-0.5 break-all text-muted-foreground"><span className="meta-label mr-1">{t("trace.out")}</span>{call.output_preview}</p>}
                    </li>
                  ))}
                </ul>
              )}
              {json && <details className="mt-2 text-xs">
                <summary className="w-fit cursor-pointer underline underline-offset-4">{t("trace.output")}</summary>
                <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-all bg-card p-3 font-mono">{json}</pre>
              </details>}
            </TraceStep>
          );
        })}
      </ol>
    </div>
  );
}
