import { cn } from "@/lib/utils";

export function KpiTile({ value, label, signal = false }: { value: React.ReactNode; label: string; signal?: boolean }) {
  return (
    <div className={cn("px-5 py-7 text-center", signal ? "bg-primary text-primary-foreground" : "bg-card")}>
      <b className="font-display block text-[length:var(--text-kpi)] leading-none">{value}</b>
      <span className={cn("meta-label mt-2 block", signal && "text-[#ffe1d6]")}>{label}</span>
    </div>
  );
}
