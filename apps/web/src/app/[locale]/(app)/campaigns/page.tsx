import { getTranslations, setRequestLocale } from "next-intl/server";

import { CampaignsPage } from "@/features/campaigns/campaigns-page";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "campaigns" });
  return { title: t("title") };
}

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <CampaignsPage />;
}
