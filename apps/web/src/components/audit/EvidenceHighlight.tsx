import { cn } from "@/lib/utils";

export interface Box {
  label: string;
  /** px or % values; placed absolutely inside a `position: relative` container */
  left: string | number;
  top: string | number;
  width: string | number;
  height: string | number;
}

/** Orange evidence box with label. Parent must be `relative`. */
export function EvidenceHighlight({ box, active = true, className, ref }: { box: Box; active?: boolean; className?: string; ref?: React.Ref<HTMLDivElement> }) {
  return (
    <div
      ref={ref}
      className={cn(
        "pointer-events-none absolute border-2 border-[var(--evidence-stroke)] bg-[var(--evidence-fill)] transition-opacity",
        !active && "opacity-30",
        className,
      )}
      style={{ left: box.left, top: box.top, width: box.width, height: box.height }}
    >
      <span className="absolute -top-[18px] -left-0.5 bg-signal px-[5px] py-px text-[10px] leading-4 font-semibold whitespace-nowrap text-white uppercase">
        {box.label}
      </span>
    </div>
  );
}
