import { getTranslations, setRequestLocale } from "next-intl/server";

import { CampaignDetail } from "@/features/campaigns/campaign-detail";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "campaigns" });
  return { title: t("title") };
}

export default async function Page({
  params,
}: {
  params: Promise<{ locale: string; id: string }>;
}) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  return <CampaignDetail id={id} />;
}
