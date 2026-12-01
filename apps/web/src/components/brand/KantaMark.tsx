import { cn } from "@/lib/utils";

// K monogram: a thick letterform with an offset outline that interlocks with it (the outline passes in front of the lower leg).
const K = "M8 8H30V38L58 8H86L48 48L88 84H58L30 56V84H8Z";
const tones = {
  dark: { fg: "#FFFFFF", bg: "#0B0B0B" }, // white mark for ink backgrounds
  light: { fg: "#0B0B0B", bg: "#FFFFFF" }, // ink mark for white backgrounds
} as const;

export function KantaMark({ tone = "dark", className, title }: { tone?: keyof typeof tones; className?: string; title?: string }) {
  const { fg, bg } = tones[tone];
  const id = `kanta-over-${tone}`;
  return (
    <svg viewBox="0 0 112 104" className={cn("shrink-0", className)} role={title ? "img" : undefined}
      aria-label={title} aria-hidden={title ? undefined : true}>
      <defs>
        <clipPath id={id}><rect x="62" y="58" width="60" height="60" /></clipPath>
      </defs>
      <rect width="112" height="104" fill={bg} />
      <path d={K} transform="translate(12 10)" fill="none" stroke={fg} strokeWidth="3" />
      <path d={K} fill={fg} stroke={bg} strokeWidth="6" paintOrder="stroke" />
      <g clipPath={`url(#${id})`}>
        <path d={K} transform="translate(12 10)" fill="none" stroke={bg} strokeWidth="9" />
        <path d={K} transform="translate(12 10)" fill="none" stroke={fg} strokeWidth="3" />
      </g>
    </svg>
  );
}

/** Mark + KANTA wordmark. The wordmark is Latin on purpose: it is the logo, like the mark. */
export function KantaLogo({ tone = "dark", className, markClassName = "size-8" }: {
  tone?: keyof typeof tones; className?: string; markClassName?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", tone === "dark" ? "text-white" : "text-ink", className)}>
      <KantaMark tone={tone} className={markClassName} />
      <span className="font-display text-[26px] leading-none tracking-[0.02em]" lang="en">KANTA</span>
    </span>
  );
}
