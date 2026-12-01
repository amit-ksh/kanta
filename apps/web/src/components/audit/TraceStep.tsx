"use client";

import { motion, useReducedMotion } from "framer-motion";
import { cn } from "@/lib/utils";
import type { Engine } from "@/lib/mock";

const TAG: Record<Engine, string> = {
  sie: "bg-signal text-white",
  llm: "bg-secondary text-secondary-foreground",
  code: "bg-accent text-accent-foreground",
};

export function EngineTag({ engine, children }: { engine: Engine; children: React.ReactNode }) {
  return (
    <span className={cn("mr-1 inline-block px-1.5 py-0.5 text-[10px] font-bold tracking-[0.06em] uppercase", TAG[engine])}>
      {children}
    </span>
  );
}

export function TraceStep({
  n,
  title,
  detail,
  engine,
  engineLabel,
  latency,
  done = true,
  model,
  children,
}: {
  n: string;
  title: string;
  detail?: string;
  engine: Engine;
  engineLabel: string;
  latency: string;
  done?: boolean;
  model?: string | null;
  children?: React.ReactNode;
}) {
  const reduce = useReducedMotion();
  return (
    <motion.li
      initial={reduce ? false : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: reduce ? 0 : 0.25, ease: [0.2, 0.8, 0.2, 1] }}
      className="grid grid-cols-[44px_1fr] items-start gap-4 border-b border-ink-700 py-4 sm:grid-cols-[64px_1fr_auto]"
    >
      <span className={cn("font-display text-[28px] leading-none", done ? "text-signal" : "text-muted-foreground")}>{n}</span>
      <div className="min-w-0">
        <h4 className="font-display text-xl tracking-[0.01em]">{title}</h4>
        {detail && <p className="mt-1 break-all text-[13px] text-muted-foreground">{detail}</p>}
        {children}
      </div>
      <span className="col-start-2 max-w-60 break-words font-mono text-xs text-muted-foreground sm:col-start-auto">
        <EngineTag engine={engine}>{engineLabel}</EngineTag> {latency}
        {model && <span className="mt-1 block">{model}</span>}
      </span>
    </motion.li>
  );
}
