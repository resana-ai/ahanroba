import { ArrowLeft, BriefcaseBusiness, CircleCheck, Globe, Link2, ScanSearch } from "lucide-react";
import GuideArt from "@/components/guide-art";
import { PublicNav } from "@/components/public-nav";
import { localizedNext, safeNext } from "@/lib/auth";
import { Workflow } from "@/components/workflow";
import { getTranslations, setRequestLocale } from "next-intl/server";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "login" });
  return { title: t("cta") };
}

export default async function LoginPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ next?: string; error?: string; signed_out?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { next, error, signed_out: signedOut } = await searchParams;
  const t = await getTranslations("login");
  const query = new URLSearchParams({ locale, ...(next ? { next: safeNext(next) } : {}) });
  const steps = (["step0", "step1", "step2"] as const).map((key) => ({
    label: t(`workflow.${key}.label`),
    description: t(`workflow.${key}.description`),
  }));
  return (
    <main id="main" className="landing">
      <PublicNav {...(next ? { next: localizedNext(next, locale === "fa" ? "en" : "fa") } : {})} />
      <Workflow title={t("workflow.topic")} steps={steps}>
        <small>{t("workflow.topic")}</small>
        <h1>
          {t("workflow.line")} <span>{t("workflow.accent")}</span>
        </h1>
        <p>{t("workflow.description")}</p>
        {error ? (
          <p
            role="alert"
            className="rounded-control border-red-copper/30 bg-red-copper/10 text-danger w-full border px-3 py-2 text-sm"
          >
            {t("error")}
          </p>
        ) : null}
        {signedOut ? (
          <p className="rounded-control bg-accent-soft text-accent w-full px-3 py-2 text-sm">
            {t("signedOut")}
          </p>
        ) : null}
        <a className="enter" href={`/bff/auth/login?${query.toString()}`}>
          {t("cta")}
          <ArrowLeft aria-hidden size={20} />
        </a>
      </Workflow>
      <section className="connections" id="connections" aria-labelledby="connections-title">
        <h2 id="connections-title">
          <Link2
            aria-hidden
            className="text-muted me-2 inline-block size-4 shrink-0 align-[-0.15em]"
          />
          <small>{t("workflow.connections")}</small>
          {t("workflow.heading")}
        </h2>
        <ol>
          <li>
            <span>
              <Globe size={22} aria-hidden />
            </span>
            <div>
              <h3>{t("workflow.name0")}</h3>
              <p>{t("workflow.text0")}</p>
            </div>
          </li>
          <li>
            <span>
              <ScanSearch size={22} aria-hidden />
            </span>
            <div>
              <h3>{t("workflow.name1")}</h3>
              <p>{t("workflow.text1")}</p>
            </div>
          </li>
          <li>
            <span>
              <BriefcaseBusiness size={22} aria-hidden />
            </span>
            <div>
              <h3>{t("workflow.name2")}</h3>
              <p>{t("workflow.text2")}</p>
            </div>
          </li>
        </ol>
      </section>
      <GuideArt locale={locale === "fa" ? "fa" : "en"} />
      <section className="finish">
        <h2>
          <CircleCheck
            aria-hidden
            className="text-muted me-2 inline-block size-4 shrink-0 align-[-0.15em]"
          />
          {t("workflow.finish")}
        </h2>
        <a className="enter" href={`/bff/auth/login?${query.toString()}`}>
          {t("workflow.open")}
          <ArrowLeft aria-hidden size={20} />
        </a>
      </section>
    </main>
  );
}
