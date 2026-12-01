type TitleFields = { title_en?: string | null; title_hi?: string | null; lr_no?: string | null; charge_type: string };

/** Clean line title: API-built title for the language, else localized charge label + LR. Never the raw OCR text. */
export function lineTitle(line: TitleFields, lang: "en" | "hi", label: (chargeType: string) => string): string {
  const own = lang === "hi" ? line.title_hi : line.title_en;
  if (own) return own;
  return line.lr_no ? `${label(line.charge_type)} · LR ${line.lr_no}` : label(line.charge_type);
}
