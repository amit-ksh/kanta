import { use } from "react";
import { TraceView } from "@/components/console/TraceView";

export default function TracePage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = use(params);
  return <TraceView runId={runId} />;
}
