import type { NextRequest } from "next/server";
import { SESSION_COOKIE, cookieOptions, isSecure, safeNext, see } from "@/lib/session";

export const dynamic = "force-dynamic";

/** The API rejected the session token: clear the cookie and send the user to /login. */
export async function GET(request: NextRequest) {
  const next = safeNext(request.nextUrl.searchParams.get("next"));
  const response = see(next === "/dashboard" ? "/login" : `/login?${new URLSearchParams({ next })}`);
  response.cookies.set(SESSION_COOKIE, "", cookieOptions(isSecure(request), 0));
  return response;
}
