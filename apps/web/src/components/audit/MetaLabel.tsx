import { cn } from "@/lib/utils";

export function MetaLabel({
  className,
  as: Tag = "span",
  ...props
}: React.HTMLAttributes<HTMLElement> & { as?: "span" | "div" | "p" }) {
  return <Tag className={cn("meta-label", className)} {...props} />;
}
