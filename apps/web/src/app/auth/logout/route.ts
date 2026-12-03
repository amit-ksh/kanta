import type { NextRequest } from "next/server";
import { SESSION_COOKIE, cookieOptions, isSecure, see } from "@/lib/session";

export const dynamic = "force-dynamic";

export async function POST(request: NextRequest) {
  const response = see("/login");
  response.cookies.set(SESSION_COOKIE, "", cookieOptions(isSecure(request), 0));
  return response;
}
