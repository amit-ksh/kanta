import { cn } from "@/lib/utils";

/** "01/" marker used for numbered sections and pipeline steps. */
export function SectionNumber({ n, className }: { n: number | string; className?: string }) {
  const label = typeof n === "number" ? String(n).padStart(2, "0") : n;
  return <span className={cn("font-display mr-1.5 text-[1.1rem] text-primary", className)}>{label}/</span>;
}
