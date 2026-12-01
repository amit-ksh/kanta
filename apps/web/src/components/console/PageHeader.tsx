import { MetaLabel } from "@/components/audit/MetaLabel";

export function PageHeader({
  eyebrow,
  title,
  actions,
}: {
  eyebrow?: React.ReactNode;
  title: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b px-5 py-4">
      <div className="min-w-0">
        {eyebrow && <MetaLabel as="p">{eyebrow}</MetaLabel>}
        <h1 className="font-display text-[length:var(--text-d3)]">{title}</h1>
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}
