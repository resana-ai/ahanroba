"use client";

import { Globe2 } from "lucide-react";
import { useTranslations } from "next-intl";

import { PersonCell } from "@/components/talent/person-cell";
import { Link } from "@/i18n/navigation";
import type { Schemas } from "@/lib/api/client";

export type Member = Schemas["MemberOut"];

function NetworkMember({ member }: { member: Member }) {
  const t = useTranslations("pools");
  const net = (member.network ?? {}) as { headline?: string; city?: string };
  const profileId = member.talent_ref.replace(/^network:/, "");
  return (
    <div className="flex min-w-0 items-center gap-3">
      <span className="bg-flow rtl:bg-flow-rtl flex size-[38px] shrink-0 items-center justify-center rounded-full text-white">
        <Globe2 className="size-4" aria-hidden />
      </span>
      <div className="flex min-w-0 flex-col">
        <Link
          href={`/network/${profileId}`}
          className="hover:text-accent truncate font-bold hover:underline"
        >
          {net.headline ?? t("networkMember")}
        </Link>
        <span className="text-muted truncate text-xs">{net.city ?? t("networkMember")}</span>
      </div>
    </div>
  );
}

export function MemberCell({ member }: { member: Member }) {
  return member.talent ? <PersonCell person={member.talent} /> : <NetworkMember member={member} />;
}
