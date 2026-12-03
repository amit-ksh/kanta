import Image from "next/image";
import { getLocale, getTranslations } from "next-intl/server";
import { setLocale } from "@/app/actions";
import { KantaLogo, KantaMark } from "@/components/brand/KantaMark";
import proof from "@/lib/eval-proof.json";
import { getModels } from "@/lib/models";
import { sessionToken } from "@/lib/session";
import { DEMO_HREF } from "@/lib/site";
import "./landing.css";

const market = [
  { value: 0.0797, key: "logistics", source: "DPIIT / PIB", href: "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2168995" },
  { value: "5–6%", key: "invoiceErrors", source: "SupplyChain247", href: "https://www.supplychain247.com/article/what_is_a_freight_bill_audit_and_why_do_you_need_one/smc3" },
  { value: "2–4%", key: "rateLeakage", source: "Fretron", href: "https://www.fretron.com/initiatives/reduce-freight-costs/" },
] as const;
const steps = ["ingest", "classify", "extract", "match", "rules", "decide", "reply", "approve"] as const;
const features = ["reads", "match", "asks", "replies", "approval", "export"] as const;
const plans = ["pilot", "growth", "enterprise"] as const;
const faqs = ["data", "number", "languages", "erp", "accuracy", "approval"] as const;
const links = ["product", "how", "proof", "pricing", "faq"] as const;
const anchors = { product: "#product", how: "#how", proof: "#proof", pricing: "#pricing", faq: "#faq" } as const;

export default async function Landing() {
  const [t, brand, locale, { models }] = await Promise.all([
    getTranslations("landing"), getTranslations("brand"), getLocale(), getModels(),
  ]);
  const nav = await getTranslations("nav");
  const consoleHref = (await sessionToken()) ? "/dashboard" : "/login?next=/dashboard";
  const percent = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 2 });
  const evaluation = [
    { label: t("baseline"), value: t("ratio", proof.baseline) },
    { label: t("subset"), value: t("ratio", proof.a7) },
    { label: t("payable", { cases: proof.a7Payable.total }), value: percent.format(proof.a7Payable.correct / proof.a7Payable.total) },
  ];
  const demo = <>{t("nav.demo")} <span aria-hidden="true">↗</span></>;

  return (
    <>
      <header className="landing-header">
        <div className="landing-wrap">
          <a href="#top" aria-label={`${brand("name")} · ${brand("tagline")}`}><KantaLogo tone="light" markClassName="size-7 sm:size-8" className="gap-2 max-sm:[&>span:last-child]:text-[22px]" /></a>
          <nav aria-label={t("nav.label")} className="landing-links">
            {links.map((key) => <a key={key} href={anchors[key]}>{t(`nav.${key}`)}</a>)}
          </nav>
          <div className="landing-header-end">
            <form aria-label={nav("language")} className="flex border">
              <button lang="en" aria-pressed={locale === "en"} formAction={setLocale.bind(null, "en")}>EN</button>
              <button lang="hi" aria-pressed={locale === "hi"} formAction={setLocale.bind(null, "hi")}>हिंदी</button>
            </form>
            <a className="landing-btn landing-secondary landing-console" href={consoleHref}>{t("nav.console")} <span aria-hidden="true">↗</span></a>
            <a className="landing-btn landing-primary" href={DEMO_HREF}>{demo}</a>
          </div>
        </div>
      </header>

      <main id="top">
        <section className="landing-wrap landing-hero">
          <div>
            <p className="meta-label mb-4">{t("eyebrow")}</p>
            <h1 className="font-display">{t("headlineA")} <span>{t("headlineB")}</span></h1>
            <p className="landing-pitch">{t("pitch")}</p>
            <div className="landing-actions">
              <a className="landing-btn landing-primary" href={DEMO_HREF}>{demo}</a>
              <a className="landing-btn landing-secondary" href={consoleHref}>{t("nav.console")} <span aria-hidden="true">↗</span></a>
            </div>
            <p className="landing-audience">{t("audience")}</p>
          </div>
          <div className="landing-visual">
            <figure className="landing-browser">
              <div className="landing-browser-bar" aria-hidden="true"><i /><i /><i /></div>
              <Image src="/shots/audit.png" alt={t("heroAlt")} width={1440} height={900} sizes="(max-width: 900px) 100vw, 52vw" preload />
            </figure>
            <figure className="landing-phone">
              <Image src="/shots/phone.png" alt={t("phoneAlt")} width={390} height={844} sizes="160px" />
            </figure>
          </div>
        </section>

        <section id="proof" className="landing-proof">
          <div className="landing-wrap">
            <h2 className="font-display">{t("proofTitle")}</h2>
            <p>{t("proofDescription")}</p>
            <dl className="landing-metrics">
              {evaluation.map(({ label, value }) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
            <ul className="landing-tags">
              <li>{t("tagModels")}</li>
              <li>{t("tagLanguages")}</li>
            </ul>
          </div>
        </section>

        <section className="landing-wrap landing-section">
          <h2 className="font-display">{t("problemTitle")}</h2>
          <p>{t("problemDescription")}</p>
          <div className="landing-market">
            {market.map(({ value, key, source, href }) => (
              <article key={key}>
                <p className="landing-stat">{typeof value === "number" ? percent.format(value) : value}</p>
                <h3>{t(key)}</h3>
                <a href={href}>{source} <span aria-hidden="true">↗</span></a>
              </article>
            ))}
          </div>
        </section>

        <section id="how" className="landing-wrap landing-section landing-pipeline">
          <h2 className="font-display">{t("workflowTitle")}</h2>
          <p>{t("workflowDescription")}</p>
          <ol>
            {steps.map((step, i) => (
              <li key={step}>
                <span aria-hidden="true">{String(i + 1).padStart(2, "0")}/</span>
                <h3>{t(`steps.${step}.title`)}</h3>
                <p>{t(`steps.${step}.description`)}</p>
              </li>
            ))}
          </ol>
        </section>

        <section id="product" className="landing-wrap landing-section landing-features">
          <h2 className="font-display">{t("featuresTitle")}</h2>
          <ul>
            {features.map((key, i) => (
              <li key={key}>
                <span aria-hidden="true">{String(i + 1).padStart(2, "0")}/</span>
                <h3>{t(`features.${key}.title`)}</h3>
                <p>{t(`features.${key}.description`)}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="landing-screens">
          <div className="landing-wrap landing-section">
            <h2 className="font-display">{t("screensTitle")}</h2>
            <div>
              <div className="landing-shots-left">
                <div className="landing-shots-pair">
                  {(["dashboard", "audit"] as const).map((key) => (
                    <figure key={key} className={`landing-shot landing-shot-${key}`}>
                      <div className="landing-shot-frame">
                        <Image src={`/shots/${key}.png`} alt={t(`screens.${key}.alt`)} width={1440} height={900}
                          sizes="(max-width: 900px) 100vw, 40vw" loading="lazy" />
                      </div>
                      <figcaption>{t(`screens.${key}.caption`)}</figcaption>
                    </figure>
                  ))}
                </div>
                <div className="landing-flow">
                  <p className="meta-label">{t("flowTitle")}</p>
                  <ol>
                    <li>
                      <svg viewBox="0 0 48 48" aria-hidden="true"><path d="M6 8h36v24H24l-10 8v-8H6z" /><path d="M14 17h20M14 24h12" /></svg>
                      <span>{t("flowReceive")}</span>
                    </li>
                    <li aria-hidden="true" className="landing-flow-arrow"><svg viewBox="0 0 48 12"><path d="M0 6h44M38 1l6 5-6 5" /></svg></li>
                    <li>
                      <KantaMark tone="light" className="landing-flow-mark" />
                      <span>{t("flowAudit")}</span>
                    </li>
                    <li aria-hidden="true" className="landing-flow-arrow"><svg viewBox="0 0 48 12"><path d="M0 6h44M38 1l6 5-6 5" /></svg></li>
                    <li>
                      <svg viewBox="0 0 48 48" aria-hidden="true" className="landing-flow-ok"><path d="M10 4h22l8 8v32H10z" /><path d="M32 4v8h8M17 28l5 5 10-11" /></svg>
                      <span>{t("flowApprove")}</span>
                    </li>
                  </ol>
                  <dl>
                    {evaluation.map(({ label, value }) => (
                      <div key={label}><dd>{value}</dd><dt>{label}</dt></div>
                    ))}
                  </dl>
                </div>
              </div>
              <figure className="landing-shot landing-shot-phone">
                <div className="landing-shot-frame">
                  <Image src="/shots/phone.png" alt={t("screens.phone.alt")} width={390} height={844}
                    sizes="(max-width: 900px) 70vw, 20vw" loading="lazy" />
                </div>
                <figcaption>{t("screens.phone.caption")}</figcaption>
              </figure>
            </div>
          </div>
        </section>

        <section id="pricing" className="landing-wrap landing-section landing-pricing">
          <h2 className="font-display">{t("pricingTitle")}</h2>
          <p>{t("pricingDescription")}</p>
          <div>
            {plans.map((key) => (
              <article key={key} className={key === "growth" ? "landing-plan-main" : undefined}>
                <h3>{t(`plans.${key}.name`)}</h3>
                <p className="landing-price">{t(`plans.${key}.price`)}</p>
                <p>{t(`plans.${key}.description`)}</p>
                <ul>
                  {([0, 1, 2] as const).map((i) => <li key={i}>{t(`plans.${key}.points.${i}`)}</li>)}
                </ul>
                <a className={`landing-btn ${key === "growth" ? "landing-primary" : "landing-secondary"}`} href={DEMO_HREF}>{demo}</a>
              </article>
            ))}
          </div>
        </section>

        <section className="landing-wrap landing-section landing-models">
          <h2 className="font-display">{t("modelsTitle")}</h2>
          <p>{t("modelsDescription")}</p>
          <dl>
            {models.map(({ capability, model, role }) => (
              <div key={`${capability}:${model}`}>
                <dt>{t.has(`models.${capability}`) ? t(`models.${capability}`) : capability}
                  {role === "fallback" && capability !== "extractFallback" && <> · {t("roleFallback")}</>}</dt>
                <dd lang="en">{model}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section id="faq" className="landing-wrap landing-section landing-faq">
          <h2 className="font-display">{t("faqTitle")}</h2>
          <div>
            {faqs.map((key) => (
              <details key={key}>
                <summary>{t(`faq.${key}.q`)}</summary>
                <p>{t(`faq.${key}.a`)}</p>
              </details>
            ))}
          </div>
        </section>

        <section className="landing-cta">
          <div className="landing-wrap">
            <h2 className="font-display">{t("ctaTitle")}</h2>
            <p>{t("ctaDescription")}</p>
            <div className="landing-actions">
              <a className="landing-btn landing-primary" href={DEMO_HREF}>{demo}</a>
              <a className="landing-btn landing-secondary-dark" href={consoleHref}>{t("nav.console")} <span aria-hidden="true">↗</span></a>
            </div>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-wrap">
          <KantaLogo tone="dark" />
          <nav aria-label={t("footerLinks")}>
            {links.map((key) => <a key={key} href={anchors[key]}>{t(`nav.${key}`)}</a>)}
            <a href={consoleHref}>{t("nav.console")}</a>
          </nav>
          <p>{brand("tagline")}</p>
          <small>{t("copyright")}</small>
        </div>
      </footer>
    </>
  );
}
