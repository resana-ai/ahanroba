import { ProductIcon } from "@resana/ui/product-icon";
import { WifiOff } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "offline" });
  return { title: t("title") };
}

export default async function OfflinePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("offline");
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-4 px-4 text-center">
      <ProductIcon size={56} />
      <WifiOff className="text-muted size-8" aria-hidden />
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <p className="text-muted max-w-md text-sm">{t("body")}</p>
    </main>
  );
}
