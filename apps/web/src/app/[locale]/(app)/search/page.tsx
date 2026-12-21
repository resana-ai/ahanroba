import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

import { SearchPage } from "@/features/search/search-page";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "search" });
  return { title: t("title") };
}

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <Suspense>
      <SearchPage />
    </Suspense>
  );
}
