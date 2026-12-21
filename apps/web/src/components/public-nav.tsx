"use client";

import { navigateResources } from "./resource-keys";

import {
  BookMarked,
  BookOpen,
  CalendarCheck,
  ChevronDown,
  Cable,
  ClipboardCheck,
  CodeXml,
  Contact,
  FileUp,
  Inbox,
  Languages,
  ListChecks,
  Mail,
  Moon,
  Network,
  ScanSearch,
  Search,
  Send,
  Sparkles,
  Sun,
  Telescope,
  UsersRound,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { ProductIcon } from "@resana/ui/product-icon";
import { useTheme } from "@/components/providers/theme";
import { Link } from "@/i18n/navigation";

import { chapters } from "./feature-chapters";

const chapterIcons: Record<string, typeof BookOpen> = {
  "sourcing-review": Sparkles,
  "profile-capture": Contact,
  "resume-import": FileUp,
  "search-and-save": ScanSearch,
  "agent-mission": Telescope,
  "talent-pools": UsersRound,
  "campaign-draft": Mail,
  "campaign-approval": ClipboardCheck,
  "reply-triage": Inbox,
  "daily-follow-ups": CalendarCheck,
  "kadr-handoff": Send,
};

const firstGroup = new Set([
  "sourcing-review",
  "profile-capture",
  "resume-import",
  "search-and-save",
  "agent-mission",
  "talent-pools",
]);

export function PublicNav({ docs = false, next }: { docs?: boolean; next?: string }) {
  const t = useTranslations("login.workflow");
  const locale = useLocale();
  const home = "/login";
  const other = locale === "fa" ? "en" : "fa";
  const menu = useRef<HTMLDetailsElement>(null);
  const [query, setQuery] = useState("");
  const fa = locale === "fa";
  const reference = "/reference/index.html?lang=" + locale;
  const term = query.trim().toLocaleLowerCase();
  const matches = chapters.filter(({ en, fa }) =>
    (en + " " + fa).toLocaleLowerCase().includes(term),
  );
  const groups = [
    {
      name: fa ? "جست‌وجو و دسته‌بندی" : "Find and organize",
      items: matches.filter((c) => firstGroup.has(c.id)),
    },
    {
      name: fa ? "ارتباط و پیگیری" : "Contact and follow up",
      items: matches.filter((c) => !firstGroup.has(c.id)),
    },
  ];
  const title = fa ? "جذب نیرو" : "Sourcing";
  const sections = [
    { key: "workflows", title: fa ? "گردش کارهای هوش مصنوعی" : "AI workflows", Icon: Sparkles },
    { key: "events", title: fa ? "اتصال‌ها" : "Integrations", Icon: Cable },
    { key: "api", title: fa ? "مستندات توسعه‌دهندگان" : "Developer docs", Icon: CodeXml },
  ] as const;
  const resources = fa ? "راهنما و منابع" : "Guides and resources";
  const searchLabel = fa ? "جست‌وجوی قابلیت‌ها" : "Search features";
  useEffect(() => {
    function closeOutside(event: PointerEvent) {
      if (menu.current?.open && !menu.current.contains(event.target as Node))
        menu.current.open = false;
    }
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, []);
  const { resolved, setChoice } = useTheme();
  return (
    <nav className="public-nav" aria-label={t("family")}>
      <Link href={home} className="wordmark" aria-label={t("name")}>
        <ProductIcon size={38} />
        <strong>{t("name")}</strong>
      </Link>
      <details
        ref={menu}
        onToggle={(event) => {
          if (!event.currentTarget.open) setQuery("");
          else if (!event.currentTarget.querySelector("a:focus")) {
            event.currentTarget.querySelector(".nav-options")?.scrollTo?.(0, 0);
          }
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape" && query) {
            e.preventDefault();
            setQuery("");
            e.currentTarget.querySelector("input")?.focus();
            return;
          }
          navigateResources(e);
        }}
        onBlur={(e) => {
          if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget as Node))
            e.currentTarget.open = false;
        }}
      >
        <summary>
          {title} <ChevronDown size={16} aria-hidden />
        </summary>
        <div className="nav-options">
          <label className="chapter-search">
            <Search size={18} aria-hidden />
            <input
              type="search"
              autoComplete="off"
              aria-label={searchLabel}
              placeholder={searchLabel}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          {matches.length === 0 && (
            <p role="status" className="chapter-empty">
              {fa ? "قابلیتی پیدا نشد." : "No matching features."}
            </p>
          )}
          <div className="chapter-columns">
            {groups.map(
              ({ name, items }) =>
                items.length > 0 && (
                  <div role="group" aria-label={name} className="chapter-group" key={name}>
                    <span className="chapter-heading" aria-hidden>
                      {name}
                    </span>
                    {items.map((chapter) => {
                      const Icon = chapterIcons[chapter.id] ?? BookOpen;
                      return (
                        <a
                          key={chapter.id}
                          href={reference + "&section=handbook&item=" + chapter.id}
                        >
                          <Icon size={17} aria-hidden />
                          <span>{fa ? chapter.fa : chapter.en}</span>
                        </a>
                      );
                    })}
                  </div>
                ),
            )}
            <div role="group" aria-label={resources} className="chapter-group">
              <span className="chapter-heading" aria-hidden>
                {resources}
              </span>
              <Link
                href={home + "#workflow"}
                onClick={() => {
                  if (menu.current) menu.current.open = false;
                }}
              >
                <ListChecks size={17} aria-hidden />
                {t("guide")}
              </Link>
              <Link
                href={home + "#connections"}
                onClick={() => {
                  if (menu.current) menu.current.open = false;
                }}
              >
                <Network size={17} aria-hidden />
                {t("connections")}
              </Link>
              <Link
                href="/docs"
                onClick={() => {
                  if (menu.current) menu.current.open = false;
                }}
              >
                <BookOpen size={17} aria-hidden />
                {t("docs")}
              </Link>
              <a href={reference + "&section=handbook"}>
                <BookMarked size={17} aria-hidden />
                {fa ? "راهنمای قابلیت‌ها" : "Feature handbook"}
              </a>
              {sections.map(({ key, title: label, Icon }) => (
                <a key={key} href={reference + "&section=" + key}>
                  <Icon size={17} aria-hidden />
                  <span>{label}</span>
                </a>
              ))}
            </div>
          </div>
        </div>
      </details>
      {sections.map(({ key, title: label }) => (
        <a key={key} className="section-link" href={reference + "&section=" + key}>
          {label}
        </a>
      ))}
      <Link className="docs-link" href="/docs">
        {t("docs")}
      </Link>
      <div className="public-tools">
        <Link
          className="language"
          href={docs ? "/docs" : next ? { pathname: home, query: { next } } : home}
          locale={other}
          aria-label={locale === "fa" ? "English" : "فارسی"}
        >
          <Languages size={18} aria-hidden />
          <span dir="ltr">{locale === "fa" ? "EN" : "FA"}</span>
        </Link>
        <button
          type="button"
          aria-label={t("theme")}
          onClick={() => setChoice(resolved === "dark" ? "light" : "dark")}
        >
          <Moon size={18} className="dark:hidden" aria-hidden />
          <Sun size={18} className="hidden dark:block" aria-hidden />
        </button>
      </div>
    </nav>
  );
}
