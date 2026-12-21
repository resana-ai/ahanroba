import { getTranslations, setRequestLocale } from "next-intl/server";

import { NewMission } from "@/features/missions/new-mission";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "missions" });
  return { title: t("newTitle") };
}

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <NewMission />;
}
