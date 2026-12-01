import type { BillListItem } from "@/lib/api";

/** Fields added in A9. Optional so the UI still renders against an API that does not send them yet. */
export type HeldFields = { held?: string | null; awaiting_info?: string | null };
export type BillMoney = BillListItem & { savings?: string | null; held?: string | null };
