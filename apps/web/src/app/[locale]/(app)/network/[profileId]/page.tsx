import { getTranslations, setRequestLocale } from "next-intl/server";

import { NetworkProfilePage } from "@/features/network/network-profile";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "network" });
  return { title: t("badge") };
}

export default async function Page({
  params,
}: {
  params: Promise<{ locale: string; profileId: string }>;
}) {
  const { locale, profileId } = await params;
  setRequestLocale(locale);
  return <NetworkProfilePage profileId={profileId} />;
}
