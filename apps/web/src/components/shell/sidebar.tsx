"use client";

import { cn } from "@resana/ui/cn";
import { IconTile } from "@resana/ui/icon-tile";
import { ProductIcon } from "@resana/ui/product-icon";
import { Search, Sparkles } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { type CSSProperties, useState } from "react";

import { Link, usePathname } from "@/i18n/navigation";

import { isActive, NAV } from "./nav";
import { useSession } from "./session-context";

export function Brand({ org = "" }: { org?: string }) {
  const t = useTranslations("meta");
  return (
    <Link href="/" className="rounded-control flex items-center gap-3 px-2 py-1.5 outline-offset-4">
      <ProductIcon size={34} />
      <span className="flex min-w-0 flex-col leading-tight">
        <span className="text-[1.0625rem] font-bold tracking-tight">{t("short")}</span>
        <span className="truncate text-xs opacity-70">{org || "resana.ai"}</span>
      </span>
    </Link>
  );
}

export function SidebarNav({
  onNavigate,
  copilotUrl = null,
}: {
  onNavigate?: () => void;
  copilotUrl?: string | null;
}) {
  const t = useTranslations("nav");
  const shell = useTranslations("shell");
  const lang = useLocale() === "fa" ? "fa" : "en";
  const pathname = usePathname();
  const { atLeast } = useSession();
  const [query, setQuery] = useState("");
  const term = query.trim().toLocaleLowerCase(lang);
  const search = lang === "fa" ? "جست‌وجو در منو" : "Filter navigation";
  const groups = NAV.map((group) => ({
    ...group,
    items: group.items.filter(
      (item) =>
        (!item.minRole || atLeast(item.minRole)) &&
        (!term || t(item.key).toLocaleLowerCase(lang).includes(term)),
    ),
  })).filter((group) => group.items.length);
  return (
    <nav aria-label={t("home")} className="flex flex-col gap-5">
      <label className="border-chrome-line flex min-h-11 items-center gap-2 rounded-xl border px-3 focus-within:outline-2">
        <Search size={16} aria-hidden />
        <input
          type="search"
          autoComplete="off"
          className="min-w-0 flex-1 bg-transparent text-sm outline-none"
          aria-label={search}
          placeholder={search}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Escape" && query) {
              event.preventDefault();
              setQuery("");
            }
          }}
        />
      </label>
      {term && !groups.length && (
        <p role="status" className="px-3 text-sm">
          {lang === "fa" ? "بخشی پیدا نشد." : "No matching pages."}
        </p>
      )}
      {copilotUrl ? (
        <a
          href={copilotUrl}
          target="_blank"
          rel="noopener noreferrer"
          onClick={onNavigate}
          className="ai-ring text-chrome focus-visible:outline-chrome-accent -mb-1 flex h-11 items-center gap-2.5 rounded-[0.75rem] px-2 text-sm font-semibold transition-[translate] duration-150 hover:-translate-y-px"
          style={
            { "--ai-ring-fill": "color-mix(in oklab, var(--frame) 88%, white)" } as CSSProperties
          }
        >
          <IconTile tone="ai" size="sm">
            <Sparkles className="ai-spark" aria-hidden />
          </IconTile>
          <span className="flex-1 truncate">{shell("copilotName")}</span>
          <span className="rounded-md bg-white/10 px-1.5 py-0.5 text-[0.625rem] font-bold tracking-wider">
            AI
          </span>
        </a>
      ) : null}
      {groups.map((group) => (
        <div key={group.key} className="flex flex-col">
          <p className="eyebrow text-chrome-faint px-3 pb-2">{t(`groups.${group.key}`)}</p>
          <div className="flex flex-col gap-0.5">
            {group.items.map((item) => {
              const active = isActive(pathname, item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "group focus-visible:outline-chrome-accent relative flex h-9 items-center gap-3 rounded-[0.5625rem] px-3 text-sm font-medium transition-colors duration-150 max-lg:h-11",
                    active
                      ? "bg-chrome-active text-chrome"
                      : "text-chrome-muted hover:bg-chrome-hover hover:text-chrome",
                  )}
                >
                  <Icon
                    className="size-[1.125rem] shrink-0 transition-transform duration-200 group-hover:scale-110"
                    strokeWidth={1.75}
                    aria-hidden
                  />

                  <span className="flex-1 truncate">{t(item.key)}</span>
                </Link>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );
}

export function RouteTile({ className }: { className?: string }) {
  const pathname = usePathname();
  const item = NAV.flatMap((group) => group.items)
    .filter((entry) => isActive(pathname, entry.href))
    .sort((a, b) => b.href.length - a.href.length)[0];
  if (!item) return null;
  const Icon = item.icon;
  return (
    <IconTile size="lg" className={className}>
      <Icon aria-hidden />
    </IconTile>
  );
}
