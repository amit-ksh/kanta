import Link from "next/link";
import { useTranslations } from "next-intl";
import { LocaleToggle } from "@/components/locale-toggle";
import { Button } from "@/components/ui/button";

// Showcase density: mega display type, big blocks. Never mixed with console density.
export default function Landing() {
  const t = useTranslations("landing");
  const b = useTranslations("brand");
  return (
    <div className="flex min-h-screen flex-col">
      <div className="mx-auto w-full max-w-[1200px] px-6">
        <div className="flex items-center justify-between py-4">
          <span className="font-display text-[22px]">
            {b("name")}
            <span className="text-primary">/</span>
            {b("suffix")}
          </span>
          <LocaleToggle />
        </div>
        <section className="pt-12 pb-16">
          <span className="meta-label">{t("eyebrow")}</span>
          <h1 className="font-display text-[length:var(--text-mega)]">
            {t("headlineA")}
            <br />
            <span className="text-primary">{t("headlineB")}</span>
          </h1>
          <div className="mt-6 flex flex-wrap items-end justify-between gap-6">
            <p className="max-w-[420px] text-muted-foreground">{t("pitch")}</p>
            <div className="flex gap-2">
              <Button asChild arrow size="lg">
                <Link href="/inbox">{t("cta")}</Link>
              </Button>
              <Button asChild variant="outline" size="lg">
                <Link href="/trace/demo">{t("ctaTrace")}</Link>
              </Button>
            </div>
          </div>
        </section>
      </div>
      <footer className="mt-auto overflow-hidden bg-ink px-6 pt-12 text-[#777]">
        <div className="mx-auto max-w-[1200px]">
          <div className="font-display text-[28px] text-white">{t("footer")}</div>
          <div className="font-display mt-8 text-[clamp(4rem,14vw,11rem)] leading-[0.8] whitespace-nowrap text-[#1d1d1d]">
            {b("name")}/{b("suffix")}
          </div>
        </div>
      </footer>
    </div>
  );
}
