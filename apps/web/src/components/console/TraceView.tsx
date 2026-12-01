"use client";

import { useTranslations } from "next-intl";
import { MetaLabel, SectionNumber, TraceStep } from "@/components/audit";
import { DataProblem, DataSkeleton } from "@/components/console/QueryState";
import { useRunEvents } from "@/hooks/use-run-events";

export function TraceView({ runId }: { runId: string }) {
  const t = useTranslations();
  const { steps, source, done, failed, error, retry } = useRunEvents(runId);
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
      <ol aria-live="polite" className="max-w-4xl">
        {steps.map((step) => {
          const json = step.output === undefined ? undefined : JSON.stringify(step.output, null, 2);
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
