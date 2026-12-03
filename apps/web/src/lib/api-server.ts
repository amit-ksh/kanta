/** Server-component API access: calls the API directly with the session cookie's token. Never import from client code. */
import { redirect } from "next/navigation";
import { ApiError } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { serverApiUrl, sessionToken } from "@/lib/session";

async function request<T>(path: string): Promise<T> {
  const token = await sessionToken();
  const res = await fetch(`${serverApiUrl()}${path}`, {
    cache: "no-store", headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  if (res.status === 401) redirect("/auth/expired");
  if (!res.ok) {
    const body: { detail?: unknown } | null = await res.json().catch(() => null);
    throw new ApiError(res.status, typeof body?.detail === "string" ? body.detail : "");
  }
  return res.json() as Promise<T>;
}

export const getDashboard = (days: number) => request<components["schemas"]["DashboardOut"]>(`/api/dashboard?days=${days}`);
export const getContracts = () => request<components["schemas"]["ContractOut"][]>("/api/contracts");
export const getTransporters = () => request<components["schemas"]["TransporterOut"][]>("/api/transporters");
export const getTransporter = (id: string) => request<components["schemas"]["TransporterDetail"]>(`/api/transporters/${encodeURIComponent(id)}`);
