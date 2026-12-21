import { getTranslations, setRequestLocale } from "next-intl/server";

import { workflowsUrl } from "@/lib/copilot";
import { PoolsPage } from "@/features/pools/pools-page";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "pools" });
  return { title: t("title") };
}

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <PoolsPage copilot={workflowsUrl()} />;
}
