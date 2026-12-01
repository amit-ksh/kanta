import { NextIntlClientProvider } from "next-intl";
import { Providers } from "@/components/providers";
import { ConsoleNav } from "@/components/console/ConsoleNav";

export default function ConsoleLayout({ children }: { children: React.ReactNode }) {
  return (
    <NextIntlClientProvider>
      <Providers>
        <div className="flex min-h-screen flex-col md:flex-row">
          <ConsoleNav />
          <main className="flex min-w-0 flex-1 flex-col">{children}</main>
        </div>
      </Providers>
    </NextIntlClientProvider>
  );
}
