import { getTranslations, setRequestLocale } from "next-intl/server";

import { TalentDetail } from "@/features/talent/talent-detail";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "talent" });
  return { title: t("profile") };
}

export default async function Page({
  params,
}: {
  params: Promise<{ locale: string; id: string }>;
}) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  return <TalentDetail id={id} />;
}
