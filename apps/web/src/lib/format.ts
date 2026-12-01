const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});
const inrFull = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** Indian grouping: ₹1,24,500 (or ₹1,24,500.00 with decimals) */
export function formatINR(n: number | string, decimals = false): string {
  return (decimals ? inrFull : inr).format(n as number | `${number}`);
}

export type ConfBand = "high" | "mid" | "low" | "none";

/** Bands are shared with the backend: >=0.85 high, 0.60-0.85 mid, <0.60 low (no match) */
export function confBand(c: number | null): ConfBand {
  if (c === null || c < 0.6) return c === null ? "none" : "low";
  return c >= 0.85 ? "high" : "mid";
}
