import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

import { NewCampaign } from "@/features/campaigns/new-campaign";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "campaigns" });
  return { title: t("newTitle") };
}

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <Suspense>
      <NewCampaign />
    </Suspense>
  );
}
