"use client";

import { Avatar } from "@resana/ui/feedback";
import { MapPin } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";

type Person = {
  id: string;
  display_name?: string | null;
  name_en?: string | null;
  headline?: string | null;
  city_label?: string | null;
  city?: string | null;
  remote_ok?: boolean | null;
};

export function PersonCell({ person, href }: { person: Person; href?: string }) {
  const t = useTranslations("talent");
  const locale = useLocale();
  const name =
    (locale === "en" ? person.name_en : null) || person.display_name || person.name_en || "—";
  return (
    <div className="flex min-w-0 items-center gap-3">
      <Avatar name={name} size={38} />
      <div className="flex min-w-0 flex-col">
        <Link
          href={href ?? `/talent/${person.id}`}
          className="hover:text-accent truncate font-bold hover:underline"
        >
          {name}
        </Link>
        <span className="text-muted truncate text-xs">
          {person.headline ?? "—"}
          {person.city_label || person.city ? (
            <span className="ms-2 inline-flex items-center gap-0.5">
              <MapPin className="size-3" aria-hidden />
              {person.city_label ?? person.city}
            </span>
          ) : null}
          {person.remote_ok ? <span className="text-accent ms-2">{t("remote")}</span> : null}
        </span>
      </div>
    </div>
  );
}
