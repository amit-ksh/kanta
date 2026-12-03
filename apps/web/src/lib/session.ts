/** Server-only helpers for the login session. The API token lives in an HttpOnly cookie. */
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export const SESSION_COOKIE = "kanta_session";

/** Real API origin, read per request so the Worker's runtime vars apply. Never sent to the browser. */
export const serverApiUrl = () =>
  (process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export async function sessionToken() {
  return (await cookies()).get(SESSION_COOKIE)?.value;
}

export type SessionUser = { username: string; display_name: string };

/** "ok": valid session. "anonymous": no cookie. "expired": the API rejected the token. "unknown": API unreachable. */
export async function currentUser(): Promise<
  | { state: "ok"; user: SessionUser }
  | { state: "anonymous" | "expired" | "unknown" }
> {
  const token = await sessionToken();
  if (!token) return { state: "anonymous" };
  try {
    const res = await fetch(`${serverApiUrl()}/api/auth/me`, {
      headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: AbortSignal.timeout(8000),
    });
    if (res.status === 401) return { state: "expired" };
    // Auth disabled on the API (local dev): the console stays open.
    if (res.status === 404) return { state: "unknown" };
    if (!res.ok) return { state: "unknown" };
    return { state: "ok", user: (await res.json()) as SessionUser };
  } catch {
    return { state: "unknown" };
  }
}

/** Only same-site paths are valid redirect targets. */
export function safeNext(value: string | null | undefined, fallback = "/dashboard") {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) return fallback;
  if (/^\/(login|auth|backend)(\/|\?|$)/.test(value)) return fallback;
  return value;
}

export const cookieOptions = (secure: boolean, maxAge?: number) => ({
  httpOnly: true, secure, sameSite: "lax" as const, path: "/", ...(maxAge === undefined ? {} : { maxAge }),
});

type Req = { headers: Headers; nextUrl: { protocol: string } };

/** True when the browser reached us over https (directly, or behind a proxy that says so). */
export const isSecure = (request: Req) =>
  (request.headers.get("x-forwarded-proto") ?? request.nextUrl.protocol).split(",")[0].replace(":", "") === "https";

/** Origin check for state-changing requests. Compares against the Host the browser used, which `request.nextUrl` may not reflect. */
export function sameOrigin(request: Req) {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  const host = (request.headers.get("x-forwarded-host") ?? request.headers.get("host") ?? "").split(",")[0].trim();
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

export const clientIp = (request: Req) =>
  request.headers.get("cf-connecting-ip") ?? request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();

/** 303 with a relative Location, so the browser stays on the host it used (nextUrl.origin can be a bind address). */
export const see = (path: string) => new NextResponse(null, { status: 303, headers: { location: path } });
