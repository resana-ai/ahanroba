import { buttonVariants } from "@resana/ui/button";
import { ProductIcon } from "@resana/ui/product-icon";
import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";

export default async function NotFound() {
  const t = await getTranslations("errors");
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-5 px-4 text-center">
      <ProductIcon size={64} />
      <p className="num text-flow text-6xl font-bold">404</p>
      <h1 className="text-2xl font-bold">{t("notFoundTitle")}</h1>
      <p className="text-muted max-w-md text-sm">{t("notFoundBody")}</p>
      <Link href="/" className={buttonVariants({ variant: "primary" })}>
        {t("home")}
      </Link>
    </main>
  );
}
