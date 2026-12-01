import { cn } from "@/lib/utils";

export function KpiTile({ value, label, signal = false, className }: { value: React.ReactNode; label: string; signal?: boolean; className?: string }) {
  return (
    <div className={cn("px-5 py-7 text-center", signal ? "bg-[var(--signal-700)] text-primary-foreground" : "bg-card", className)}>
      <b className="font-display block text-[length:var(--text-kpi)] leading-none">{value}</b>
      <span className={cn("meta-label mt-2 block", signal && "text-white!")}>{label}</span>
    </div>
  );
}
