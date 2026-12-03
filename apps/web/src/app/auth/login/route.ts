import { type NextRequest } from "next/server";
import { SESSION_COOKIE, clientIp, cookieOptions, isSecure, safeNext, sameOrigin, see, serverApiUrl } from "@/lib/session";

export const dynamic = "force-dynamic";

/** Form POST from /login. On success sets the HttpOnly session cookie and redirects. */
export async function POST(request: NextRequest) {
  const form = await request.formData();
  const username = String(form.get("username") ?? "");
  const password = String(form.get("password") ?? "");
  const next = safeNext(String(form.get("next") ?? ""));
  const back = (error: string) => {
    const params = new URLSearchParams({ error });
    if (next !== "/dashboard") params.set("next", next);
    return see(`/login?${params}`);
  };
  if (!sameOrigin(request)) return back("invalid");
  if (!username || !password) return back("invalid");

  const ip = clientIp(request);
  let res: Response;
  try {
    res = await fetch(`${serverApiUrl()}/api/auth/login`, {
      method: "POST",
      headers: { "content-type": "application/json", ...(ip ? { "x-forwarded-for": ip } : {}) },
      body: JSON.stringify({ username, password }),
      cache: "no-store",
      signal: AbortSignal.timeout(20000),
    });
  } catch {
    return back("unreachable");
  }
  if (res.status === 429) return back("rate");
  if (res.status === 404) return see(next); // auth disabled (dev)
  if (!res.ok) return back(res.status === 401 ? "invalid" : "unreachable");

  const { token, expires_at } = (await res.json()) as { token: string; expires_at: number };
  const response = see(next);
  const maxAge = Math.max(60, expires_at - Math.floor(Date.now() / 1000));
  response.cookies.set(SESSION_COOKIE, token, cookieOptions(isSecure(request), maxAge));
  return response;
}
