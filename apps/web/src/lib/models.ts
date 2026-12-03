import { serverApiUrl } from "@/lib/session";

export type ModelUse = { capability: string; model: string; role: "primary" | "fallback"; used?: boolean };

const chat = "Qwen/Qwen3.8-27B-FP8";

/** Used when /api/meta/models cannot be reached. Mirrors the A7 call paths: LLM table extraction primary, GLiNER2 fallback, no separate translate call. */
export const fallbackModels: ModelUse[] = [
  { capability: "classify", model: "knowledgator/gliclass-instruct-large-v1.0", role: "primary" },
  { capability: "documents", model: "docling", role: "primary" },
  { capability: "ocr", model: "zai-org/GLM-OCR", role: "primary" },
  { capability: "speech", model: "openai/whisper-large-v3-turbo", role: "primary" },
  { capability: "extract", model: chat, role: "primary" },
  { capability: "extractFallback", model: "fastino/gliner2-large-v1", role: "fallback" },
  { capability: "embed", model: "BAAI/bge-m3", role: "primary" },
  { capability: "rerank", model: "Qwen/Qwen3-Reranker-0.6B", role: "primary" },
  { capability: "decide", model: chat, role: "primary" },
  { capability: "draft", model: chat, role: "primary" },
  { capability: "guard", model: "Qwen/Qwen3Guard-Gen-4B", role: "primary" },
  { capability: "pii", model: "superlinked/pii-redact", role: "primary" },
];

export async function getModels(): Promise<{ models: ModelUse[]; live: boolean }> {
  try {
    const res = await fetch(`${serverApiUrl()}/api/meta/models`, { cache: "no-store", signal: AbortSignal.timeout(1500) });
    if (!res.ok) throw new Error(String(res.status));
    const data: unknown = await res.json();
    const rows = (Array.isArray(data) ? data : []).filter((row): row is ModelUse =>
      typeof row?.capability === "string" && typeof row?.model === "string");
    if (rows.length) return { models: rows.filter((row) => row.used !== false), live: true };
  } catch {
    // The API is optional for the landing page.
  }
  return { models: fallbackModels, live: false };
}
