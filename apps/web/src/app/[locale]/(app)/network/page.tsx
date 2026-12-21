import { getTranslations, setRequestLocale } from "next-intl/server";

import { RequestsPage } from "@/features/network/requests-page";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "network" });
  return { title: t("requestsTitle") };
}

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <RequestsPage />;
}
