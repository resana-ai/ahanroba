"use client";

import { cn } from "@resana/ui/cn";
import {
  Bell,
  CreditCard,
  FileText,
  Gauge,
  type LucideIcon,
  Mail,
  Puzzle,
  ShieldOff,
  Timer,
  Users,
  Webhook,
} from "lucide-react";
import { useTranslations } from "next-intl";

import { SettingsMenu } from "@/components/settings-menu";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { Link } from "@/i18n/navigation";

import { CompanionSection } from "./companion-section";

import { LimitsSection } from "./limits-section";
import { OffLimitsSection } from "./off-limits-section";
import { PersonalSection } from "./personal-section";
import { SECTIONS, type SettingsSection } from "./sections";
import { PlanSection } from "./plan-section";
import { RetentionSection } from "./retention-section";
import { SendersSection } from "./senders-section";
import { TeamSection } from "./team-section";
import { TemplatesSection } from "./templates-section";
import { WebhooksSection } from "./webhooks-section";

const ICONS: Record<SettingsSection, LucideIcon> = {
  team: Users,
  senders: Mail,
  limits: Gauge,
  retention: Timer,
  "off-limits": ShieldOff,
  templates: FileText,
  webhooks: Webhook,
  notifications: Bell,
  companion: Puzzle,
  billing: CreditCard,
};

export function SettingsPage({
  section,
  coreUrl,
  hireCoreUrl = null,
}: {
  section: SettingsSection;
  coreUrl: string;
  hireCoreUrl?: string | null;
}) {
  const t = useTranslations("settings");
  const { isAdmin, atLeast } = useSession();
  const visible = SECTIONS.filter((s) =>
    s === "limits" || s === "retention" || s === "webhooks"
      ? isAdmin
      : s === "senders" || s === "templates"
        ? atLeast("recruiter")
        : true,
  );
  const CurrentIcon = ICONS[section];
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[14rem_minmax(0,1fr)]">
        <div className="min-w-0 lg:sticky lg:top-20">
          <SettingsMenu
            label={t("title")}
            current={visible.includes(section) ? t(`sections.${section}`) : t("title")}
            icon={visible.includes(section) ? <CurrentIcon className="size-4" aria-hidden /> : null}
          >
            {visible.map((s) => {
              const Icon = ICONS[s];
              const active = s === section;
              return (
                <Link
                  key={s}
                  href={`/settings/${s}`}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "rounded-control text-muted hover:bg-accent-soft hover:text-fg flex min-h-11 shrink-0 items-center gap-2.5 px-3 py-2 text-sm font-medium transition",
                    active && "bg-surface text-fg shadow-soft",
                  )}
                >
                  <Icon className={cn("size-4", active && "text-accent")} aria-hidden />
                  {t(`sections.${s}`)}
                </Link>
              );
            })}
          </SettingsMenu>
        </div>
        <div className="min-w-0">
          {section === "team" ? <TeamSection coreUrl={coreUrl} /> : null}
          {section === "senders" ? <SendersSection coreUrl={coreUrl} /> : null}
          {section === "limits" ? <LimitsSection editable={isAdmin} /> : null}
          {section === "retention" ? <RetentionSection editable={isAdmin} /> : null}
          {section === "off-limits" ? <OffLimitsSection editable={isAdmin} /> : null}
          {section === "templates" ? <TemplatesSection editable={atLeast("recruiter")} /> : null}
          {section === "webhooks" && isAdmin ? <WebhooksSection /> : null}
          {section === "notifications" ? <PersonalSection coreUrl={coreUrl} /> : null}
          {section === "companion" ? <CompanionSection hireCoreUrl={hireCoreUrl} /> : null}
          {section === "billing" ? <PlanSection coreUrl={coreUrl} /> : null}
        </div>
      </div>
    </>
  );
}
