import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

import { InboxPage } from "@/features/inbox/inbox-page";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "inbox" });
  return { title: t("title") };
}

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <Suspense>
      <InboxPage />
    </Suspense>
  );
}
