"use client";

import { useEffect } from "react";

/** Rendered instead of the console when the server finds no valid session. Keeps the page the user wanted in ?next=. */
export function LoginRedirect({ expired = false }: { expired?: boolean }) {
  useEffect(() => {
    const next = encodeURIComponent(window.location.pathname + window.location.search);
    window.location.replace(expired ? `/auth/expired?next=${next}` : `/login?next=${next}`);
  }, [expired]);
  return <p className="p-6 text-sm text-muted-foreground" role="status">…</p>;
}
