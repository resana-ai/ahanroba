import { buttonVariants } from "@resana/ui/button";
import { EmptyState } from "@resana/ui/feedback";
import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";

export default async function NotFound() {
  const t = await getTranslations("errors");
  return (
    <div className="py-16">
      <EmptyState
        heading="h1"
        art="search"
        title={t("notFoundTitle")}
        description={t("notFoundBody")}
        action={
          <Link href="/" className={buttonVariants({ variant: "primary" })}>
            {t("home")}
          </Link>
        }
      />
    </div>
  );
}
