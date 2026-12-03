import type { NextRequest } from "next/server";
import { SESSION_COOKIE, clientIp, cookieOptions, isSecure, sameOrigin, serverApiUrl } from "@/lib/session";

// Same-origin proxy to the API. The browser never sees the token: it is read from the HttpOnly
// session cookie here and sent as a Bearer header. Web-standard APIs only (runs on Workers).
export const dynamic = "force-dynamic";

const FORWARD_REQUEST = ["content-type", "accept", "range", "if-none-match", "if-modified-since", "if-range", "accept-language"];
const DROP_RESPONSE = ["content-encoding", "content-length", "transfer-encoding", "connection", "keep-alive", "set-cookie"];

async function proxy(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const target = path.map(decodeURIComponent).join("/");
  // Only API routes; the login call goes through /auth/login so the token never reaches JavaScript.
  if (path[0] !== "api" || target.split("/").includes("..") || target === "api/auth/login") {
    return Response.json({ detail: "Not found" }, { status: 404 });
  }
  const unsafe = !["GET", "HEAD", "OPTIONS"].includes(request.method);
  if (unsafe && !sameOrigin(request)) {
    return Response.json({ detail: "Cross-origin request blocked" }, { status: 403 });
  }

  const headers = new Headers();
  for (const name of FORWARD_REQUEST) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (token) headers.set("authorization", `Bearer ${token}`);
  const ip = clientIp(request);
  if (ip) headers.set("x-forwarded-for", ip);

  const hasBody = request.method !== "GET" && request.method !== "HEAD" && request.body !== null;
  let upstream: Response;
  try {
    upstream = await fetch(`${serverApiUrl()}/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`, {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      // @ts-expect-error `duplex` is required for streamed bodies but missing from the DOM typings.
      duplex: hasBody ? "half" : undefined,
      redirect: "manual",
      cache: "no-store",
      signal: request.signal,
    });
  } catch {
    return Response.json({ detail: "API unreachable" }, { status: 502 });
  }

  const out = new Headers();
  upstream.headers.forEach((value, name) => {
    if (!DROP_RESPONSE.includes(name.toLowerCase())) out.set(name, value);
  });
  // Length is only safe to keep when the body was not re-encoded.
  const length = upstream.headers.get("content-length");
  if (length && !upstream.headers.get("content-encoding")) out.set("content-length", length);
  const response = new Response(upstream.status === 204 || upstream.status === 304 ? null : upstream.body, {
    status: upstream.status, statusText: upstream.statusText, headers: out,
  });
  if (upstream.status === 401 && token) {
    // Expired or revoked session: drop the cookie so the next navigation lands on /login.
    response.headers.append("set-cookie", clearCookie(isSecure(request)));
  }
  return response;
}

function clearCookie(secure: boolean) {
  const o = cookieOptions(secure);
  return `${SESSION_COOKIE}=; Path=${o.path}; Max-Age=0; HttpOnly; SameSite=Lax${secure ? "; Secure" : ""}`;
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE, proxy as HEAD };
