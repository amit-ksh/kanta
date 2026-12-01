import { NextIntlClientProvider } from "next-intl";
import { Providers } from "@/components/providers";
import { ConsoleNav } from "@/components/console/ConsoleNav";

export default function ConsoleLayout({ children }: { children: React.ReactNode }) {
  return (
    <NextIntlClientProvider>
      <Providers>
        <div className="flex h-dvh flex-col overflow-hidden md:flex-row">
          <ConsoleNav />
          <main className="relative flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto">{children}</main>
        </div>
      </Providers>
    </NextIntlClientProvider>
  );
}
