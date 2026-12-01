import Image from "next/image";
import { getLocale, getTranslations } from "next-intl/server";
import { setLocale } from "@/app/actions";
import proof from "@/lib/eval-proof.json";

const market = [
  { value: 0.0797, key: "logistics", source: "DPIIT / PIB", href: "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2168995" },
  { value: "5–6%", key: "invoiceErrors", source: "SupplyChain247", href: "https://www.supplychain247.com/article/what_is_a_freight_bill_audit_and_why_do_you_need_one/smc3" },
  { value: "2–4%", key: "rateLeakage", source: "Fretron", href: "https://www.fretron.com/initiatives/reduce-freight-costs/" },
] as const;
const steps = ["ingest", "classify", "extract", "match", "rules", "decide", "reply", "approve"] as const;
const chat = "Qwen/Qwen3.8-27B-FP8";
const models = [
  ["classify", "knowledgator/gliclass-instruct-large-v1.0"],
  ["documents", "docling"],
  ["ocr", "zai-org/GLM-OCR"],
  ["speech", "openai/whisper-large-v3-turbo"],
  ["extract", "fastino/gliner2-large-v1"],
  ["extractFallback", chat],
  ["embed", "BAAI/bge-m3"],
  ["rerank", "Qwen/Qwen3-Reranker-0.6B"],
  ["decide", chat],
  ["draft", chat],
  ["translate", chat],
  ["guard", "Qwen/Qwen3Guard-Gen-4B"],
  ["pii", "superlinked/pii-redact"],
] as const;

export default async function Landing() {
  const [t, brand, nav, locale] = await Promise.all([
    getTranslations("landing"), getTranslations("brand"), getTranslations("nav"), getLocale(),
  ]);
  const percent = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 2 });
  const evaluation = [
    { label: t("baseline"), value: t("ratio", proof.baseline) },
    { label: t("subset"), value: t("ratio", proof.a7) },
    { label: t("payable", { cases: proof.a7Payable.total }), value: percent.format(proof.a7Payable.correct / proof.a7Payable.total) },
  ];

  return (
    <>
      <header className="landing-header">
        <div className="landing-wrap">
          <span className="font-display text-[26px]">{brand("name")}<span className="text-primary">/</span>{brand("suffix")}</span>
          <form aria-label={nav("language")} className="flex border">
            <button lang="en" aria-pressed={locale === "en"} formAction={setLocale.bind(null, "en")}>EN</button>
            <button lang="hi" aria-pressed={locale === "hi"} formAction={setLocale.bind(null, "hi")}>हिंदी</button>
          </form>
        </div>
      </header>

      <main>
        <section className="landing-wrap landing-hero">
          <div>
            <p className="meta-label mb-4">{t("eyebrow")}</p>
            <h1 className="font-display">{t("headlineA")} <span>{t("headlineB")}</span></h1>
            <p className="landing-pitch">{t("pitch")}</p>
            <div className="landing-actions">
              <a className="landing-primary" href="/dashboard">{t("cta")} <span aria-hidden="true">↗</span></a>
              <a className="landing-secondary" href="/simulator">{t("ctaSimulator")} <span aria-hidden="true">↗</span></a>
            </div>
          </div>
          <figure className="landing-hero-photo">
            <Image src="/freight-yard.webp" alt={t("photoAlt")} fill sizes="(max-width: 800px) 100vw, 48vw" preload />
          </figure>
        </section>

        <section className="landing-proof">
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

        <section className="landing-wrap landing-section landing-pipeline">
          <h2 className="font-display">{t("workflowTitle")}</h2>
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

        <section className="landing-wrap landing-section landing-models">
          <h2 className="font-display">{t("modelsTitle")}</h2>
          <dl>
            {models.map(([capability, model]) => (
              <div key={capability}>
                <dt>{t(`models.${capability}`)}</dt>
                <dd lang="en">{model}</dd>
              </div>
            ))}
          </dl>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-wrap">
          <span className="font-display text-2xl">{brand("name")}<span className="text-primary">/</span>{brand("suffix")}</span>
          <span>{t("event")}</span>
        </div>
      </footer>
    </>
  );
}
