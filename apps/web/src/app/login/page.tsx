import Link from "next/link";
import { redirect } from "next/navigation";
import { NextIntlClientProvider } from "next-intl";
import { getTranslations } from "next-intl/server";
import { KantaLogo } from "@/components/brand/KantaMark";
import { LocaleToggle } from "@/components/locale-toggle";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { safeNext, sessionToken } from "@/lib/session";

export const metadata = { title: "Kanta · Sign in" };

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ next?: string; error?: string }> }) {
  const { next, error } = await searchParams;
  const target = safeNext(next);
  // A stale cookie is cleared by /auth/expired when the console rejects it, so this cannot loop.
  if ((await sessionToken()) && !error) redirect(target);
  const t = await getTranslations("login");
  const known = error && ["invalid", "rate", "unreachable"].includes(error) ? error : undefined;

  return (
    <NextIntlClientProvider>
      <div className="flex min-h-dvh flex-col bg-sidebar text-sidebar-foreground md:flex-row">
        <div className="flex flex-1 flex-col justify-between p-6 md:p-12">
          <Link href="/" aria-label="Kanta"><KantaLogo tone="dark" /></Link>
          <p className="font-display mt-12 hidden max-w-[14ch] text-6xl text-white md:block">
            {t("meta")}
            <span className="text-primary">.</span>
          </p>
          <LocaleToggle dark className="mt-8 self-start" />
        </div>
        <main className="flex flex-1 items-center bg-background p-6 text-foreground md:p-12">
          <form method="post" action="/auth/login" className="mx-auto grid w-full max-w-sm gap-5">
            <div>
              <p className="meta-label">{t("meta")}</p>
              <h1 className="font-display mt-2 text-4xl">{t("title")}</h1>
              <p className="mt-2 text-sm text-muted-foreground">{t("lede")}</p>
            </div>
            <input type="hidden" name="next" value={target} />
            {known && (
              <p role="alert" className="border-l-[3px] border-dispute bg-card p-3 text-sm">{t(`errors.${known}`)}</p>
            )}
            <label className="grid gap-1 text-sm">
              {t("username")}
              <Input name="username" autoComplete="username" required autoFocus maxLength={100} autoCapitalize="none" spellCheck={false} />
            </label>
            <label className="grid gap-1 text-sm">
              {t("password")}
              <Input name="password" type="password" autoComplete="current-password" required maxLength={200} />
            </label>
            <Button arrow type="submit" size="lg">{t("submit")}</Button>
            <p className="text-xs text-muted-foreground">{t("noSignup")}</p>
            <Link href="/" className="text-xs underline underline-offset-4">{t("back")}</Link>
          </form>
        </main>
      </div>
    </NextIntlClientProvider>
  );
}
