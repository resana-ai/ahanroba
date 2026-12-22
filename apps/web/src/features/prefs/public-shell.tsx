"use client";

import { ProductIcon } from "@resana/ui/product-icon";
import { Languages, ShieldCheck } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { Link, usePathname } from "@/i18n/navigation";

export function PublicShell({ children }: { children: ReactNode }) {
  const t = useTranslations("prefs");
  const ts = useTranslations("shell");
  const locale = useLocale();
  const pathname = usePathname();
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="mx-auto flex w-full max-w-2xl items-center justify-between gap-3 px-4 py-5">
        <span className="flex items-center gap-2.5">
          <ProductIcon size={34} />
          <span className="flex flex-col leading-tight">
            <span className="font-bold">{t("brand")}</span>
            <span className="text-muted text-[0.7rem]">{t("poweredBy")}</span>
          </span>
        </span>
        <Link
          href={pathname}
          locale={locale === "fa" ? "en" : "fa"}
          className="rounded-control text-muted hover:bg-accent-soft hover:text-fg inline-flex items-center gap-1.5 px-3 py-1.5 text-sm"
        >
          <Languages className="size-4" aria-hidden />
          <span className={locale === "fa" ? "latin" : undefined}>{ts("otherLanguage")}</span>
        </Link>
      </header>
      <main id="main" className="mx-auto w-full max-w-2xl flex-1 px-4 pb-12">
        {children}
      </main>
      <footer className="text-muted mx-auto flex w-full max-w-2xl items-center gap-2 px-4 pb-8 text-xs">
        <ShieldCheck className="text-accent size-4" aria-hidden />
        {t("footer")}
      </footer>
    </div>
  );
}
