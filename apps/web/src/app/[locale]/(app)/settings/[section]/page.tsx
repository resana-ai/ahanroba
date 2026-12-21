import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { SettingsPage } from "@/features/settings/settings-page";
import { isSection } from "@/features/settings/sections";
import { env } from "@/lib/env";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; section: string }>;
}) {
  const { locale, section } = await params;
  const t = await getTranslations({ locale, namespace: "settings" });
  return { title: isSection(section) ? t(`sections.${section}`) : t("title") };
}

export default async function Page({
  params,
}: {
  params: Promise<{ locale: string; section: string }>;
}) {
  const { locale, section } = await params;
  setRequestLocale(locale);
  if (!isSection(section)) notFound();
  return <SettingsPage section={section} coreUrl={env.oidcIssuer} hireCoreUrl={env.hireCoreUrl} />;
}
