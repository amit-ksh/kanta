import type { components, paths } from "@/lib/api-types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type BillDetail = components["schemas"]["BillDetail"];
export type BillListItem = components["schemas"]["BillListItem"];
export type AuditLine = components["schemas"]["AuditLine"];
export type EvidenceRef = components["schemas"]["EvidenceRef"];
export type DocumentLink = components["schemas"]["DocumentLink"];
export type BillMessage = components["schemas"]["BillMessage"];
export type OverrideOut = components["schemas"]["OverrideOut"];
export type TranscriptOut = components["schemas"]["TranscriptOut"];
export type TranscriptSpan = components["schemas"]["TranscriptSpan"];
export type ConversationMessage = components["schemas"]["ConversationMessage"];
export type PublicBill = components["schemas"]["PublicBill"];
export type PublicLine = components["schemas"]["PublicLine"];
export type VerdictCounts = components["schemas"]["VerdictCounts"];

type Bills = paths["/api/bills"]["get"]["responses"][200]["content"]["application/json"];
type Approval = paths["/api/bills/{bill_id}/approve"]["post"]["requestBody"]["content"]["application/json"];
type OverrideBody = paths["/api/bills/{bill_id}/lines/{line_no}"]["patch"]["requestBody"]["content"]["application/json"];
type Override = Omit<OverrideBody, "by"> & { by?: string };
type Conversation = paths["/api/simulator/conversations/{phone}"]["get"]["responses"][200]["content"]["application/json"];
type SimulatorPost = paths["/api/simulator/messages"]["post"];
type SimulatorBody = SimulatorPost["requestBody"]["content"]["multipart/form-data"];
type Accepted = SimulatorPost["responses"][200]["content"]["application/json"];

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export const isOffline = (error: unknown) => error instanceof TypeError || (error instanceof ApiError && error.status >= 500);
const billPath = (id: string) => `/api/bills/${encodeURIComponent(id)}`;

async function fetchResponse(path: string, init?: RequestInit) {
  const res = await fetch(`${API_URL}${path}`, init);
  if (!res.ok) {
    const body: { detail?: unknown } | null = await res.json().catch(() => null);
    throw new ApiError(res.status, typeof body?.detail === "string" ? body.detail : "");
  }
  return res;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  return (await fetchResponse(path, init)).json() as Promise<T>;
}

export function listBills(signal?: AbortSignal, statuses?: BillListItem["status"][]) {
  const params = new URLSearchParams();
  statuses?.forEach((status) => params.append("status", status));
  return request<Bills>(statuses?.length ? `/api/bills?${params}` : "/api/bills", { signal });
}

export async function exportApproved(approver: string) {
  const response = await fetchResponse("/api/bills/export", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approver }),
  });
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = response.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1] ?? "payments.csv";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export const getBill = (id: string, signal?: AbortSignal) => request<BillDetail>(billPath(id), { signal });
export const submitApproval = (id: string) => request<BillDetail>(`${billPath(id)}/submit-approval`, { method: "POST" });
export const approve = (id: string, body: Approval) => request<BillDetail>(`${billPath(id)}/approve`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});
export const overrideLine = (id: string, line: number, body: Override) =>
  request<BillDetail>(`${billPath(id)}/lines/${line}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });

export const getConversation = (phone: string, signal?: AbortSignal) =>
  request<Conversation>(`/api/simulator/conversations/${encodeURIComponent(phone)}`, { signal });

export function postMessage({ phone, text, file }: Omit<SimulatorBody, "file"> & { file?: File }) {
  const body = new FormData();
  body.set("phone", phone);
  if (text) body.set("text", text);
  if (file) body.set("file", file);
  return request<Accepted>("/api/simulator/messages", { method: "POST", body });
}

export const releaseMessage = (id: string, approver: string) => request<BillMessage>(
  `/api/messages/${encodeURIComponent(id)}/release`,
  { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approver }) },
);

export const getPublicBill = (token: string, signal?: AbortSignal) =>
  request<PublicBill>(`/api/public/bills/${encodeURIComponent(token)}`, { signal });

export function uploadPublicFile(token: string, file: File) {
  const body = new FormData();
  body.set("file", file);
  return request<{ status: "queued"; run_id: string | null }>(
    `/api/public/bills/${encodeURIComponent(token)}/files`, { method: "POST", body },
  );
}

/** Attachment urls from the API are relative (/api/files/<id>). */
export const absoluteUrl = (url: string) => (/^https?:/.test(url) ? url : `${API_URL}${url}`);

export type RunStepOut = { step: string; status: string; engine?: string | null; model?: string | null; latency_ms?: number | null; output?: Record<string, unknown> | null; error?: string | null };
export type RunOut = { run_id: string; bill_id?: string | null; bill_no?: string | null; status: "running" | "ok" | "failed"; started_at?: string | null; finished_at?: string | null; steps: RunStepOut[] };
export const getRun = (runId: string, signal?: AbortSignal) => request<RunOut>(`/api/runs/${encodeURIComponent(runId)}`, { cache: "no-store", signal });
export const eventsUrl = (runId: string) => `${API_URL}/api/runs/${encodeURIComponent(runId)}/events`;
export const evidenceUrl = (id: string) => `${API_URL}/api/files/${encodeURIComponent(id)}`;

export const getDashboard = (days: number) => request<components["schemas"]["DashboardOut"]>(`/api/dashboard?days=${days}`, { cache: "no-store" });
export const getContracts = () => request<components["schemas"]["ContractOut"][]>("/api/contracts", { cache: "no-store" });
export const getTransporters = (signal?: AbortSignal) => request<components["schemas"]["TransporterOut"][]>("/api/transporters", { cache: "no-store", signal });
export const getTransporter = (id: string) => request<components["schemas"]["TransporterDetail"]>(`/api/transporters/${encodeURIComponent(id)}`, { cache: "no-store" });
