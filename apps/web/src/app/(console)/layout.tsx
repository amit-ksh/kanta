import { NextIntlClientProvider } from "next-intl";
import { SessionProvider } from "@/components/session";
import { Providers } from "@/components/providers";
import { ConsoleNav } from "@/components/console/ConsoleNav";
import { LoginRedirect } from "@/components/console/LoginRedirect";
import { currentUser } from "@/lib/session";

// Route protection lives here instead of a proxy.ts: Next 16's proxy runs on the Node runtime,
// which OpenNext on Cloudflare only supports experimentally. The API enforces auth regardless.
export default async function ConsoleLayout({ children }: { children: React.ReactNode }) {
  const session = await currentUser();
  if (session.state === "anonymous" || session.state === "expired") {
    return <LoginRedirect expired={session.state === "expired"} />;
  }
  return (
    <NextIntlClientProvider>
      <Providers>
        <SessionProvider user={session.state === "ok" ? session.user : undefined}>
        <div className="flex h-dvh flex-col overflow-hidden md:flex-row">
          <ConsoleNav user={session.state === "ok" ? session.user : undefined} />
          <main className="relative flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto">{children}</main>
        </div>
        </SessionProvider>
      </Providers>
    </NextIntlClientProvider>
  );
}
