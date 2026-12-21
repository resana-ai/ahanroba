"use client";

import { LockKeyhole } from "lucide-react";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { useSession } from "@/components/shell/session-context";

export default function CampaignAccess({ children }: { children: ReactNode }) {
  const { atLeast } = useSession();
  const t = useTranslations("campaigns");
  if (atLeast("recruiter")) return children;
  return (
    <section data-slot="restricted-action" className="border-line space-y-3 rounded-xl border p-5">
      <h1 className="flex items-center gap-2 text-xl font-semibold">
        <LockKeyhole aria-hidden className="size-5" />
        {t("title")}
      </h1>
      <p role="status" className="text-sm leading-7">
        {t("needAccess")}
      </p>
    </section>
  );
}
